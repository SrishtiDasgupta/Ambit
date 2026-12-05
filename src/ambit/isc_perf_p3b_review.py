"""Publish or independently replay the P3b sidecar archives."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil

from .isc_perf_p3b_report import micro_summary, rate_summary, read_block


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def encode(value):
    return (json.dumps(value,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()


def summarize(evidence, fleet):
    arms = []
    for path in sorted(evidence.glob('*/*.tar.gz')):
        host = path.name.removesuffix('.tar.gz')
        arms.extend(read_block(path,fleet[host]['staged'],fleet[host].get('clock_ticks_by_boot'),
                               fleet[host].get('qualification_stdout')))
    tags = {}
    for arm in arms:
        if arm['phase']=='qual' and arm['qualified']:
            host_tags = tags.setdefault(arm['host'],set())
            for owned in arm['program_tags'].values():
                host_tags.update(owned)
    for arm in arms:
        extra = sorted(tags.get(arm['host'],set()).intersection(arm['preexisting_program_tags']))
        arm['preexisting_sensor_tags'] = extra
        if extra:
            arm['qualified'] = False
            for sample in arm.get('operations',{}).values():
                sample['profile_present'] = False
    operating = [r for r in arms if r['phase'] in ('micro','rate','followup')]
    identifiers = [(r['host'],r['phase'],r['placement'],r['index']) for r in operating]
    if len(identifiers)!=len(set(identifiers)):
        raise ValueError('duplicate measurement slots require an explicit attempt policy')
    expected = {(h,phase,placement,i) for h in ('white-lion-node1','white-lion-login')
                for phase in ('rate','micro') for placement in ('shared','reserved') for i in range(24)}
    expected.update((h,'followup','reserved',i) for h in ('white-lion-node1','white-lion-login') for i in range(24))
    if set(identifiers)-expected:
        raise ValueError('measurement outside the fixed grid')
    for host in ('white-lion-node1','white-lion-login'):
        binaries = {r['workload_sha256'] for r in operating if r['host']==host and r['phase'] in ('micro','followup')}
        if len(binaries)>1:
            raise ValueError(f'{host} timing measurements used different workload executables')
    costs = micro_summary(arms)
    counts_below_five = [{k:r[k] for k in ('host','placement','profile','operation')} |
                         {'samples':(r['run_median_ns'] or {}).get('n',0)} for r in costs
                         if (r['run_median_ns'] or {}).get('n',0)<5]
    required_qual = {(h,n) for h in fleet for n in (64,128)}
    passed_qual = {(r['host'],r['ring_mib']) for r in arms if r['phase']=='qual' and r['qualified']}
    return dict(arms=arms, rates=rate_summary(arms), costs=costs, followup_costs=micro_summary(arms,phase='followup'),
                missing_fixed_slots=sorted(expected-set(identifiers)), qualified_operating_points=sorted(passed_qual),
                missing_minimal_qualifications=sorted(required_qual-passed_qual),
                timings_with_fewer_than_five_live_profile_runs=counts_below_five,
                attempted=dict(Counter(r['phase'] for r in arms)),
                steal_above_five_percent=[{k:r[k] for k in ('host','phase','placement','attempt','index','mode','steal')}
                    for r in arms if r['steal'] and r['steal']['above_five_percent']])



def scheduler_proof(placements):
    nodes = {f'white-lion-node{i}' for i in range(1,6)}
    reserves = {k:v for k,v in placements.items() if k.startswith('placement-reserve-')}
    result = {}
    for key, reserved in sorted(reserves.items()):
        restored = placements.get(key.replace('placement-reserve-','placement-restore-'))
        attempts = [('reserved',reserved,7)]
        if restored:
            attempts.append(('restored',restored,8))
        masks = {}
        for label,records,cpus in attempts:
            allocation = [json.loads(s) for s in records['white-lion-login']['fleet_allocation']]
            if ({r['host'] for r in allocation}!=nodes or len(allocation)!=5 or
                    any(r['cpu']!=list(range(cpus)) for r in allocation) or
                    len({r['job'] for r in allocation})!=1):
                raise ValueError(f'{label} fleet allocation differs')
            for n in nodes:
                tokens = records[n]['slurm'].split()
                if (f'CPUEfctv={cpus}' not in tokens or 'CPUTot=8' not in tokens or
                        (cpus==7)!=('CPUSpecList=7' in tokens)):
                    raise ValueError(f'{n} scheduler does not match the allocation')
            masks[label] = dict(job=allocation[0]['job'],cpus=allocation[0]['cpu'],nodes=sorted(nodes))
        if restored and (set(reserved)!=set(restored) or any(
                data['before']['sha256']!=restored[h]['after_sha256'] or
                data['after_sha256']!=restored[h]['before']['sha256'] for h,data in reserved.items())):
            raise ValueError('Slurm configuration does not match its saved pre-reservation hash')
        result[key] = dict(allocations=masks,exact_configuration_restored=bool(restored))
    return result

def render(result, fleet, placements):
    rows = result['arms']
    lines = ['# P3b delivery performance on the resized pool','',
             'DEFAULT includes the process, successful-exec, filesystem, network-connect and DNS collectors. FULL also includes network-transfer v0.3. All performance arms run on node1 and login. The six guests used the qualified E1 and transfer BPF objects.','',
             '## Platform and placement','',
             '| Host | Flavor | vCPUs | Kernel | Nova hostId |',
             '|---|---|---:|---|---|']
    highlights = []
    for placement in ('shared','reserved'):
        node = [r for r in result['rates'] if r['host']=='white-lion-node1' and r['placement']==placement
                and r['ring_mib']==128 and r['highest_tested_lossless']]
        bounds = {r['profile']:r['highest_tested_lossless']['achieved_opens_s'] for r in node}
        if 'default' in bounds and 'full' in bounds:
            highlights.append(f"On node1 with the 128 MiB filesystem ring and {placement} placement, "
                              f"DEFAULT verified {bounds['default']:,.0f} opens/s and FULL verified "
                              f"{bounds['full']:,.0f} opens/s across the three two-second intervals.")
    if highlights:
        lines[2:2] = [' '.join(highlights),'']
    for host,s in sorted(fleet.items()):
        p = s['staged']['platform']
        lines.append(f"| {host} | {p['flavor']} | {p['vcpus']} | {p['kernel']} | {p['hostId']} |")
    models = sorted({s['staged']['platform']['cpu_model'] for s in fleet.values()})
    lines += ['',f"The guest CPU model is {', '.join(models)}.",
              'The flavor and hostId come from Nova and are matched to the UUID returned by guest metadata. Each arm records its guest boot ID, CPU model, kernel, vCPU count and workload-interval steal fraction. The two benchmark hosts ran concurrently and use the shared archive. Timed applications ran under the workload UID on CPU 0 in a fresh observed cgroup. The Slurm allocations independently witnessed the usable CPU masks.','']
    for action,s in sorted(placements.items()):
        p = s.get('white-lion-login',{}).get('allocation')
        if p:
            witness = json.loads(p)
            lines.append(f"Slurm allocation {witness['job']} for {action} admitted OS CPUs {witness['cpu']} on {witness['host']}.")
    for witness in scheduler_proof(placements).values():
        for label,job in witness['allocations'].items():
            lines.append(f"The {label} five-node allocation {job['job']} verified CPUs {job['cpus']} on every resized node.")
        if witness['exact_configuration_restored']:
            lines.append('After restoration the Slurm configuration SHA-256 matched its original value on every participating host, including the controller.')
    lines += ['','Reserving one of eight vCPUs costs 12.5% of the schedulable CPU count on each compute node. Across nodes 1–5, application capacity falls from 40 to 35 vCPUs. The login control compares host affinity and priority. It has no Slurm allocation capacity. The recording owner, native collectors and delivery helpers inherit the selected affinity. The priority increase in the unreserved arm applies to native collector threads. Because CPU affinity and collector priority change together, the measurement estimates the combined placement effect.','',
              '## Open rate and loss onset','',
              'Values are achieved opens/s in the slowest of three consecutive bins. Each rate arm alternates successful opens and ENOENT. The pacing clock is checked every 32 attempts. A verified bound requires exact archived witness counts and clean delivery for every enabled source. The onset column gives the first tested offered rate with demonstrated loss. It can differ from the first inconclusive or failed arm.','',
              '| Host | Placement | Ring (MiB) | Profile | Highest verified opens/s | First offered opens/s with loss | Achieved opens/s in that failed arm | Affected sources at onset |',
              '|---|---|---:|---|---:|---:|---:|---|']
    for r in result['rates']:
        best = r['highest_tested_lossless']; onset = r['first_detected_loss']
        lines.append(f"| {r['host']} | {r['placement']} | {r['ring_mib']} | {r['profile'].upper()} | "
                     f"{format(best['achieved_opens_s'],',.0f') if best else 'unestablished'} | "
                     f"{onset['offered_opens_s'] if onset else 'none observed'} | "
                     f"{format(onset['achieved_opens_s'],',.0f') if onset and onset['achieved_opens_s'] is not None else '—'} | "
                     f"{', '.join(onset['failing_channels']) or 'witness' if onset else '—'} |")
    lines += ['','| Host | Placement | Ring (MiB) | Profile | First excluded offered opens/s | Filesystem ring failures | Writer overflow incidents | Arms missing delivery terminals |',
              '|---|---|---:|---|---:|---:|---:|---:|']
    for r in result['rates']:
        failure = r['first_failed_setting']
        fs = r['per_channel_ring_failures']['filesystem']
        lines.append(f"| {r['host']} | {r['placement']} | {r['ring_mib']} | {r['profile'].upper()} | "
                     f"{failure['offered_opens_s'] if failure else 'none'} | "
                     f"{fs['total'] if fs['total'] is not None else 'unavailable'} ({fs['arms_with_counters']}/6) | "
                     f"{r['writer_overflow_incidents'] if r['queue_reports'] else 'unavailable'} ({r['queue_reports']}/6) | "
                     f"{r['arms_with_missing_delivery_terminals']} |")
    lines += ['','The filesystem ring and writer queue have a combined configured capacity of 128 MiB at the smaller setting and 192 MiB at the larger setting. Counts in parentheses give the number of rate arms with a native counter. The writer records the first overflow and closes the stream as incomplete. The number of missing opens, when available, comes from the workload and archive counts in results.json.','',
              '## P0 microbenchmarks','',
              'Both placements used the 128 MiB ring for the P0 timings. The operation table reports median nanoseconds across run medians and the inclusive interquartile range. Each timed run used 100,000 iterations after 1,000 warm-up iterations. Each ON run is paired with the adjacent OFF at its end of the ABBA block. Times enter the main table when the scheduled collectors and attached programs were present at both boundaries of the operation. The JSON also reports the subset with clean closure, the subset at or below 5% steal, sample counts and paired differences.','',
              '| Host | Placement | Operation | OFF median [Q1, Q3] | DEFAULT median [Q1, Q3] | FULL median [Q1, Q3] |',
              '|---|---|---|---:|---:|---:|']
    lookup = {(r['host'],r['placement'],r['operation'],r['profile']):r for r in result['costs']}
    timing_examples = []
    for placement in ('shared','reserved'):
        values = [lookup.get(('white-lion-node1', placement, 'tcp_send', profile), {}).get('run_median_ns')
                  for profile in ('off','default','full')]
        if all(values):
            medians = ', '.join(f"{r['median']:,.0f}" for r in values)
            timing_examples.append(f"On node1 with {placement} placement, the median TCP send cost "
                                   f"was {medians} ns for OFF, DEFAULT and FULL, respectively.")
    if timing_examples:
        lines[-2:-2] = [' '.join(timing_examples), '']
    for key in sorted({k[:3] for k in lookup}):
        cells = []
        for mode in ('off','default','full'):
            val = lookup[(*key,mode)]['run_median_ns']
            if val and val['n']>1:
                cells.append(f"{val['median']:g} [{val['q25']:g}, {val['q75']:g}] (n={val['n']})")
            elif val:
                cells.append(f"{val['median']:g} (n=1)")
            else:
                cells.append('unavailable (n=0)')
        lines.append('| '+' | '.join((*key,*cells))+' |')
    if result['followup_costs']:
        lines += ['', '## Reserved-CPU timing follow-up', '',
                  'The supplemental ABBA blocks placed TCP connect and fork/exec before the open workload. Each group had six scheduled DEFAULT and FULL runs and twelve OFF runs. Values are median nanoseconds [Q1, Q3] across runs with all scheduled collectors and programs live before and after the operation. Counts show how many runs met that condition. The primary table above retains its original operation order and sample population.', '',
                  '| Host | Operation | OFF | DEFAULT | FULL |', '|---|---|---:|---:|---:|']
        cells = {(r['host'],r['operation'],r['profile']):r['run_median_ns'] for r in result['followup_costs']}
        for host,op in sorted({k[:2] for k in cells}):
            estimates = []
            for mode in ('off','default','full'):
                val = cells.get((host,op,mode))
                if val and val['n']>1:
                    estimates.append(f"{val['median']:g} [{val['q25']:g}, {val['q75']:g}] (n={val['n']})")
                elif val:
                    estimates.append(f"{val['median']:g} (n=1)")
                else:
                    estimates.append('unavailable (n=0)')
            lines.append('| '+' | '.join((host,op,*estimates))+' |')
        counts = {}
        for operation in ('tcp_connect','fork_exec_wait','existing_open_close'):
            counts[operation] = sum((val or {}).get('n',0) for (host,op,mode),val in cells.items()
                                    if mode!='off' and op==operation)
        scheduled = sum(r['phase']=='followup' and r['mode']!='off' for r in rows)
        lines += ['', f"Of {scheduled} observer-on follow-up arms, {counts['tcp_connect']} retained the full scheduled "
                  f"profile through TCP connect, {counts['fork_exec_wait']} through fork/exec and "
                  f"{counts['existing_open_close']} through the open workload. The last count limits the reserved-CPU open latency estimate."]
    flagged = len(result['steal_above_five_percent'])
    sampled = sum(r['steal'] is not None for r in rows)
    lines += ['','## Expectations and retained failures','',
              f"Steal time was available for {sampled} of {len(rows)} attempted arms. "
              f"Of the measured intervals, {flagged} exceeded 5% aggregate steal. Both /proc/stat samples are retained in results.json for each measured interval. A missing interval is recorded as unavailable."]
    lines.append('')
    for phase,label in (('qual','qualification controls'),('rate','open-rate arms'),('micro','P0 timing arms'),
                        ('followup','supplemental reserved-CPU timing arms')):
        subset = [r for r in rows if r['phase']==phase]
        clean = sum(r['qualified'] for r in subset)
        lines.append(f"- Of {len(subset)} {label}, {clean} met all closure and workload checks.")
    for r in rows:
        if r['phase']=='qual' and not r['qualified']:
            details = ', '.join(e['detail'] for e in r['capture_errors'] or []) or r['error']
            lines.append(f"- {r['host']} {r['ring_mib']} MiB qualification attempt {r['attempt']} "
                         f"ended with {details}. A later successful control is identified separately in results.json.")
    coverage_gaps = result['timings_with_fewer_than_five_live_profile_runs']
    if coverage_gaps:
        lines.append(f"- {len(coverage_gaps)} operation/profile/placement estimates have fewer than five verified "
                     "live-profile observations. Their sample counts are explicit in results.json.")
    if result['missing_fixed_slots']:
        lines.append(f"- {len(result['missing_fixed_slots'])} fixed measurement slots have no exported arm. "
                     "The exact host, placement, phase and index are listed in results.json.")
    worst = sorted((r for r in rows if r.get('queue')),key=lambda r:r['queue']['counters']['overflow_failures'],reverse=True)
    overflow = [r for r in worst if r['queue']['counters']['overflow_failures']>0]
    lines += ['',f"The native filesystem writer recorded queue overflow in {len(overflow)} arms. "
              "Each overflow remains visible in the per-arm counters and excludes the arm from a zero-loss bound."]
    for placement in ('shared','reserved'):
        rate_arms = [r for r in rows if r['phase']=='rate' and r['placement']==placement]
        if rate_arms:
            counters = [r['channels']['filesystem']['ring_reservation_failures'] for r in rate_arms
                        if r['channels']['filesystem']['ring_reservation_failures'] is not None]
            queue_incidents = sum(1 for r in rate_arms if r.get('queue') and r['queue']['counters']['overflow_failures'])
            gaps = sum(bool(r['missing_terminals']) for r in rate_arms)
            mismatch = [r['witness'] for r in rate_arms if r.get('witness') and not r['witness']['matched']]
            missing_opens = sum(sum(w['expected'].values()) - sum(w['observed'].values()) for w in mismatch)
            lines.append(f"Under {placement} placement, {len(counters)} of {len(rate_arms)} rate arms "
                         f"returned a filesystem ring counter. They recorded {sum(counters):,} failed "
                         f"ring reservations. The writer overflowed in {queue_incidents} arms and "
                         f"{gaps} arms lacked at least one enabled channel's archive terminal.")
            if mismatch:
                lines.append(f"The {len(mismatch)} {placement} rate arms with an open-count mismatch "
                             f"archived {missing_opens:,} fewer witnessed opens than the workload completed in total.")
    saturated = [r for r in result['rates'] if r['first_detected_loss']]
    lines.append(f"Open-rate qualification detected loss in {len(saturated)} of {len(result['rates'])} tested host, placement, ring and profile combinations.")
    paired = {(r['host'],r['placement'],r['ring_mib'],r['profile']):r['highest_tested_lossless'] for r in result['rates']}
    comparisons = []
    for key in sorted({k[:3] for k in paired}):
        default = paired.get((*key,'default'))
        full = paired.get((*key,'full'))
        if default and full:
            comparisons.append(full['achieved_opens_s']<default['achieved_opens_s'])
    reversals = sum(r['clean_at_higher_setting_after_failure'] for r in result['rates'])
    if reversals:
        lines.append(f"In {reversals} rate grids a higher offered setting passed after an earlier setting was excluded. "
                     "The three-bin minima and the offered settings identify the tested bounds.")
    if comparisons:
        lines.append(f"FULL's highest verified open rate was lower than DEFAULT's in {sum(comparisons)} of {len(comparisons)} matched comparisons with bounds for both profiles.")
    lines.extend(['', 'P3b measures individual operations and open-stream delivery. Whole-application measurements on the earlier Stage D release averaged 30.7% slowdown over five NOAA pairs and 24.4% over three LAMMPS pairs. Whole-application slowdown on the resized P3b DEFAULT release remains unmeasured. [Stage D paired application times](../../stage_d/overhead/summary.md)'])
    lines.extend(['','Recompute the results from the committed evidence with '
                  '`python3.11 -m src.ambit.isc_perf_p3b_review recheck` from the repository root.'])
    return '\n'.join(lines)+'\n'


def publish(root, out):
    evidence = out/'evidence'
    evidence.mkdir()
    fleet = {}
    for path in sorted((root/'staged').glob('*.json')):
        host = path.stem
        fleet[host] = dict(staged=json.loads(path.read_bytes()),guest=json.loads((root/'preflight'/path.name).read_bytes()),
                           nova=json.loads((root/'preflight'/f'{host}.nova.json').read_bytes()))
    for path in sorted((root/'qual-native').glob('*.json')):
        fleet[path.stem]['qualification_stdout'] = json.loads(path.read_bytes())
    storage_log = root/'storage-01.log'
    for line in storage_log.read_text().splitlines():
        key,sep,value = line.strip().partition(': ')
        if key=='"storage.stdout"' and sep:
            fact = json.loads(json.loads(value))
            fleet[fact['host']]['storage_provisioned'] = fact
    if sum('storage_provisioned' in v for v in fleet.values())!=3:
        raise ValueError('missing storage provisioning record')
    for path in sorted(root.glob('*-*/*.tar.gz')):
        if path.parent.name.split('-')[0] not in ('qual','rate','micro','followup'):
            continue
        dest = evidence/path.parent.name/path.name
        dest.parent.mkdir(exist_ok=True)
        shutil.copyfile(path,dest)
    placements = {}
    for path in sorted(root.glob('placement-*/*.json')):
        host = path.stem
        witness = json.loads(path.read_bytes())
        if host in fleet:
            witness['platform'] = fleet[host]['staged']['platform']
            before = witness['before']
            if 'clock_ticks_per_second' in before:
                clock = fleet[host].setdefault('clock_ticks_by_boot',{})
                if clock.setdefault(before['boot_id'],before['clock_ticks_per_second'])!=before['clock_ticks_per_second']:
                    raise ValueError('clock rate changed within a boot')
        placements.setdefault(path.parent.name, {})[host] = witness
    (out/'platform.json').write_bytes(encode(dict(fleet=fleet,placements=placements)))
    result = summarize(evidence,fleet)
    (out/'results.json').write_bytes(encode(result))
    (out/'summary.md').write_text(render(result,fleet,placements))
    return result


def recheck(out):
    manifest = json.loads((out/'platform.json').read_bytes())
    actual = summarize(out/'evidence',manifest['fleet'])
    if encode(actual)!=(out/'results.json').read_bytes():
        raise ValueError('recomputed results differ')
    if render(actual,manifest['fleet'],manifest['placements']).encode()!=(out/'summary.md').read_bytes():
        raise ValueError('recomputed summary differs')
    return dict(identical=True,scheduler=scheduler_proof(manifest['placements']),results_sha256=sha(out/'results.json'),summary_sha256=sha(out/'summary.md'),
                attempted=actual['attempted'],unattempted=len(actual['missing_fixed_slots']),
                missing_minimal_qualifications=actual['missing_minimal_qualifications'])


def check_final_state(checked: dict) -> None:
    if checked['unattempted'] or checked['missing_minimal_qualifications']:
        raise ValueError('incomplete fixed grid or missing host/ring qualification')
    scheduler = checked['scheduler']
    if not scheduler or not all(p['exact_configuration_restored'] for p in scheduler.values()):
        raise ValueError('scheduler restoration has not been witnessed')


def make_receipt(root: Path, out: Path) -> dict:
    platform = json.loads((out/'platform.json').read_bytes())
    fleet = {h:d['staged'] for h,d in platform['fleet'].items()}
    review = json.loads((out/'results.json').read_bytes())
    contract = Path('docs/ambit/isc_view_questions_v3.json')
    frozen = '8cae0af409436d5071481c5caf749a6f471ca20a25f5a3366b236c4635db30f4'
    if sha(contract)!=frozen:
        raise ValueError('revision 3 changed')
    sources = set(Path('src/ambit').glob('isc_perf_p3b*.py')) | set(Path('deploy/ansible').glob('isc_perf_p3b*.yml'))
    sources.update(Path(name) for name in (
        'src/ambit/isc_perf_open_rate.c','src/ambit/isc_perf_workload.c','src/ambit/isc_perf_bpf.c',
        'src/ambit/isc_perf_probe.py','src/ambit/isc_perf_delivery_report.py','src/ambit/isc_perf_delivery_sweep.py',
        'src/ambit/isc_perf_report.py','src/ambit/observer_capture_storage.py','src/ambit/filesystem_channel_runtime.py',
        'src/ambit/slurm_observer_capture.py','src/ambit/sensors/filesystem/filesystem_collector_v01.c',
        'src/ambit/sensors/collector_async_output_v01.h','scripts/prepare_isc_delivery_v01.sh',
        'tests/ambit/test_isc_perf_p3b.py','tests/ambit/test_observer_recording_policy.py',
        'tests/ambit/test_observer_filesystem_buffer.py','tests/ambit/test_observer_archived_native_calibration.py'))
    tests = {}
    for name in ('regression-01','method-tests-final','method-report-tests','archived-replay','window-tests','offline-review-tests','followup-tests','portable-full','portable-host','portable-host-final','portable-replay-final','portable-followup-final','portable-release-final','final-link-check'):
        log = root/(name+'.log')
        if log.exists():
            lines = log.read_text().splitlines()
            tests[name] = dict(result=lines[-1],failures=[line for line in lines if line.startswith('FAILED tests/')],
                               sha256=sha(log))
    runs = []
    for arm in review['arms']:
        runs.append({k:arm[k] for k in ('host','platform','phase','placement','mode','ring_mib','index','attempt',
                                        'release','boot_id','window_end_epoch','steal','qualified','error')})
    outputs = sorted(p for p in out.rglob('*') if p.is_file() and p.name!='receipt.json')
    inputs = sorted(set(root.glob('tools-*.tar.gz')) | set(root.glob('staged/*.json'))
                    | set(root.glob('preflight/*.json')) | set(root.glob('placement-*/*.json'))
                    | set(root.glob('qual-native/*.json')) | set(root.glob('white-lion-*.json'))
                    | set(root.glob('window-extension.json')) | set(root.glob('authorized-window.txt'))
                    | set(root.glob('*.log')) | set(root.glob('*-*/ansible.log'))
                    | {root/'runtime.pyz', Path('temp/isc-p3-build-c01/filesystem_async'),
                       Path('temp/isc-p3-build-c01/SHA256SUMS'),Path('temp/isc-p3-source-c01.tar.gz'),
                       Path('review/isc27_v4/stage_p/p3_delivery/receipt.json'),
                       Path('review/isc27_v4/stage_d/overhead/summary.md')})
    changed = {}
    for host,current in fleet.items():
        prior = json.loads((root/(host+'.json')).read_bytes())['base']
        changes = {role:{'p3':old,'p3b':current['artifacts'][role]} for role,old in prior['artifacts'].items()
                   if old!=current['artifacts'][role]}
        if set(changes)!={'filesystem_collector','runtime.pyz'}:
            raise ValueError(f'{host} artifact differences exceed the operating-point changes')
        changed[host] = changes
    return dict(schema_version='ambit.isc-p3b-performance-receipt/v1',release_differences_from_p3=changed,
                contract=dict(path=str(contract),frozen_sha256=frozen,sha256_at_finalization=sha(contract)),
                sources_sha256={str(p):sha(p) for p in sorted(sources)},
                preparation_sha256={str(p):sha(p) for p in inputs}, platforms_and_releases=fleet,
                window_extension=json.loads((root/'window-extension.json').read_bytes()) if (root/'window-extension.json').exists() else None,
                arm_receipts=runs, final_portable_test='portable-release-final', tests=tests,
                outputs_sha256={str(p.relative_to(out)):sha(p) for p in outputs})


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=['publish','recheck','seal'])
    parser.add_argument('--root',type=Path,default=Path('temp/isc-p3b'))
    parser.add_argument('--out',type=Path,default=Path('review/isc27_v4/stage_p/p3b'))
    args = parser.parse_args()
    if args.action=='publish':
        publish(args.root,args.out)
    checked = recheck(args.out)
    if args.action=='seal':
        check_final_state(checked)
        (args.out/'recheck.json').write_bytes(encode(checked))
        (args.out/'receipt.json').write_bytes(encode(make_receipt(args.root,args.out)))
    print(json.dumps(checked,sort_keys=True))
