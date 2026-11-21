# Reproduce the White Lion comparisons in Doc62 from the private evidence export.
# Usage: ruby tests/ambit/retained_attribution_replay.rb temp > fresh-report.json
require 'json'
require 'digest'
require 'fileutils'
require 'tmpdir'
require 'open3'
require 'rbconfig'

archive = File.realpath(ARGV.fetch(0))
hosts = (4..7).map { |number| "white-lion-node#{number}" }
core = 'worker-handover-replay-20261119-001.rb'
negative = 'worker-handover-replay-20261119-001-test.rb'
shared = 'wfdiag-20261120-apprec-shared-001'
cases = {
  'wfdiag-20261119-nominal-deterministic' => ['matched-evidence.json'],
  'wfdiag-20261119-nominal-agentic' => ['matched-evidence.json'],
  shared => %w[deterministic-evidence.json agentic-evidence.json]
}
readers = {
  core => '7d30f8ca23ac0fed40ad27cd439caae68497272b81cc93c69c8888c63ebc64b7',
  negative => '9cb7f0eaf4241687a143493baaa2c17391c50bf150ebca6058b36c055d18e358',
  'wfdiag-20261119-nominal-agentic-workers-roots.rb' => 'e3620450d08328c4742b0ca4c3e811920dee777b9297180724438c3a35801df8',
  'wfdiag-20261119-nominal-deterministic-workers-roots.rb' => 'a21bfce9dc6462563b26900e7a876398fbe1efb22caa2242374e278969186106',
  "#{shared}-workers-roots.rb" => '218a13bb060824fe63ec33d0525845158af137c794421d8cd008d3c9fae5a050'
}

def run_reader(path, *args)
  output, status = Open3.capture2e(RbConfig.ruby, path, *args)
  raise "#{File.basename(path)} failed: #{output}" unless status.success?
  output.strip
end

Dir.mktmpdir('ambit-attribution-') do |work|
  readers.each do |name, pin|
    raw = File.binread(File.join(archive, name))
    raise "historical reader changed: #{name}" unless Digest::SHA256.hexdigest(raw) == pin
    File.binwrite(File.join(work, name), raw)
  end
  require File.join(work, core)
  report = {negative_controls: run_reader(File.join(work, negative)), cases: {}}
  cases.each do |label, records|
    pins = {}
    jobs = []
    expected = []
    records.each do |name|
      raw = File.binread(File.join(archive, label, name))
      pins["#{label}/#{name}"] = Digest::SHA256.hexdigest(raw)
      ordinary = JSON.parse(raw)
      ordinary.fetch('attempts').each do |attempt|
        job = attempt.fetch('job_id')
        receipt = ordinary.fetch('scheduler_operations').select do |op|
          op['operation_id'] == attempt['operation_id'] && op['operation'] == 'submit' &&
            op['claimed_job_id'] == job && op['outcome'] == 'succeeded'
        end
        raise "unverified receipt for #{job}" unless receipt.one? && attempt.fetch('scheduler_package_replayed')
        jobs << job
      end
      ordinary.fetch('accounting').each do |line|
        fields = line.split('|')
        match = /\A(\d+)\.(\d+)\z/.match(fields[0])
        next unless match
        job, step = match.captures.map { |v| Integer(v) }
        raise 'unbound accounting row' unless jobs.include?(job)
        Integer(fields.fetch(7)).times { |rank| expected << [job, step, rank] }
      end
    end
    raise 'duplicate job or rank in reference' unless jobs == jobs.uniq && expected == expected.uniq
    hosts.each do |host|
      %W[#{label}-workers-#{host}.json #{label}-observer-inventory-#{host}.json].each do |name|
        path = File.join(archive, name)
        pins[name] = Digest::SHA256.file(path).hexdigest
        FileUtils.ln_s(path, File.join(work, name))
      end
    end
    args = label == shared ? [hosts.join(','), *jobs.sort.map(&:to_s)] : []
    run_reader(File.join(work, "#{label}-workers-roots.rb"), *args)
    roots = JSON.parse(File.read(File.join(work, "#{label}-workers-audit.json"))).fetch('verified_rank_roots')
    raise 'rank reference differs from replay' unless roots.map { |r| r.values_at('job_id','step_id','rank') }.sort == expected.sort
    lineage_name = "#{label}-workers-handover-lineage.json"
    saved = File.binread(File.join(archive, lineage_name))
    pins[lineage_name] = Digest::SHA256.hexdigest(saved)
    saved_spans = JSON.parse(saved).fetch('spans').group_by { |span| span.fetch('host') }
    full, reduced = [], []
    bytes = Hash.new(0)
    withheld = 0
    candidate_links, verified_links = [], []
    ambiguous_candidates = 0
    hosts.each do |host|
      source = JSON.parse(File.read(File.join(work, "#{label}-workers-#{host}.json")))
      source.fetch('channels').each { |key, value| bytes[key] += value.fetch('size') }
      events = decode_stream(source, 'process').select { |r| r['record_kind'] == 'event' }.map { |r| r.fetch('payload') }
      native = decode_stream(source, 'success').select { |r| r['record_kind'] == 'observation' }.map { |r| r.fetch('payload') }
      local = roots.select { |r| r.fetch('host') == host }
      boot = source.fetch('binding').fetch('boot_id')
      raise 'host/boot mismatch' unless source.fetch('host') == host && local.all? { |r| r['boot_id'] == boot }
      observed = trace(events, native, local, host, boot)
      # The worker filesystem replay consumes these exact process lifetimes.
      raise 'resource attribution input changed' unless JSON.parse(JSON.generate(observed.fetch(:spans))) == saved_spans.fetch(host)
      full.concat(observed.fetch(:application_execs).map { |app| app.fetch(:rank) })
      observed.fetch(:application_execs).each do |app|
        verified_links << [host, app.fetch(:native_sequence), app.fetch(:rank)]
      end
      # Give the simpler method the same rank roots. Derive candidates from
      # all complete LAMMPS execs on the host, without reading lineage labels.
      native.each do |exec|
        next if exec.fetch('filename_truncated')
        next unless Base64.strict_decode64(exec.fetch('filename').fetch('data')) == '/opt/ambit/lammps/bin/lmp'
        candidates = local.select do |root|
          root.fetch('cgroup_id') == exec.fetch('cgroup_id') &&
            exec.fetch('boot_ns').between?(root.fetch('birth_boot_ns'), root.fetch('death_boot_ns'))
        end
        if candidates.one?
          candidate_links << [host, exec.fetch('sequence'), candidates.first.values_at('job_id','step_id','rank')]
        elsif candidates.size > 1
          ambiguous_candidates += 1
        end
      end
      # Withhold only the independent confirmations of the witnessed thread
      # handovers. Preserve every process event and application exec record.
      sequences = observed.fetch(:handovers).map { |h| h.fetch(:native_sequence) }
      subset = native.reject { |exec| sequences.include?(exec.fetch('sequence')) }
      raise 'missing or ambiguous handover' unless native.size - subset.size == sequences.size
      raise 'withheld an application exec' unless observed.fetch(:application_execs).none? { |a| sequences.include?(a.fetch(:native_sequence)) }
      withheld += sequences.size
      reduced.concat(trace(events, subset, local, host, boot).fetch(:application_execs).map { |app| app.fetch(:rank) })
    end
    raise 'application identity mismatch' unless full.sort == expected.sort
    raise 'unexpected application attribution' unless reduced.uniq == reduced && (reduced - full).empty?
    report[:cases][label] = {jobs: jobs.sort, numeric_steps: expected.map { |r| r.take(2) }.uniq.size,
      expected: expected.size, roots: roots.size, applications: full.size, withheld_confirmations: withheld,
      applications_with_evidence_withheld: reduced.size,
      cgroup_window_matching_links: (candidate_links & verified_links).size,
      cgroup_window_additional_links: (candidate_links - verified_links).size,
      cgroup_window_ambiguous_execs: ambiguous_candidates,
      host_window_stream_bytes: bytes, source_sha256: pins}
    next unless label == shared

    image = '/opt/ambit-workflow-script-qualification/qmpi-20261113-225448/workflow.sif'
    image_opens = {}
    hosts.each do |host|
      name = "#{label}-workers-resources-#{host}.json"
      raw = File.binread(File.join(archive, name))
      pins[name] = Digest::SHA256.hexdigest(raw)
      resources = JSON.parse(raw)
      process_export = JSON.parse(File.read(File.join(work, "#{label}-workers-#{host}.json")))
      raise 'resource capture differs from process capture' unless resources.fetch('host') == host &&
        resources.fetch('capture_manifest_sha256') == process_export.fetch('capture_manifest_sha256') &&
        resources.fetch('binding') == process_export.fetch('binding')
      fs = resources.fetch('channels').fetch('filesystem')
      raise 'unsupported file attribution' unless fs.fetch('status') == 'verified-segments-and-attributed-subset'
      %w[observed_paths application_paths].each do |scope|
        fs.fetch(scope).each do |step, rows|
          counts = (image_opens[step] ||= {})
          counts[scope] ||= 0
          rows.each do |kind, path, errno, count|
            counts[scope] += count if kind == 'resolved' && path == image && errno.zero?
          end
        end
      end
    end
    report[:cases][label][:image_opens_by_step] = image_opens
  end
  puts JSON.pretty_generate(report)
end
