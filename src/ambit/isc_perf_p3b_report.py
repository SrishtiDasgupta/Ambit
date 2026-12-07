"""Recompute performance and loss from each P3b archive and its staged manifest."""
from __future__ import annotations

import json
from pathlib import Path
import statistics
import tarfile

from .isc_perf_delivery_report import closure, diagnostic, enabled, pin, tails
from .isc_perf_p3b import FOLLOWUP_FAMILIES, ISOLATION_FAMILIES, abba, isolation_blocks, steal
from .isc_perf_probe import MODES
from .isc_perf_report import check_programs, collector_delta


def check_timing_samples(family: str, samples: list[dict]) -> None:
    operations = {
        'local': {'file_read', 'file_write'}, 'pipe': {'pipe_read', 'pipe_write'},
        'tcp': {'tcp_send', 'tcp_recv'}, 'udp': {'udp_sendto', 'udp_recvfrom'},
        'unix': {'unix_read', 'unix_write'}, 'open': {'existing_open_close', 'missing_open'},
        'connect': {'tcp_connect'}, 'exec': {'fork_exec_wait'},
    }
    if len(samples) != len(operations[family]) or {r['operation'] for r in samples} != operations[family]:
        raise ValueError(f'{family} benchmark operation inventory differs')
    for row in samples:
        if (row['iterations'] != 100000 or row['warmup'] != 1000 or
                not 0 <= row['q25_ns'] <= row['median_ns'] <= row['q75_ns'] <= row['maximum_ns']):
            raise ValueError(f'{family} benchmark sample differs from the timing protocol')


def check_open_witness(phase: str, bins: list[dict], witness: dict, receipt: dict) -> None:
    duration = 60_000_000 if phase == 'qual' else 2_000_000_000
    if (len(bins) != 3 or len({b['pid'] for b in bins}) != 1 or
            any(b['elapsed_ns'] < duration or min(b['present'], b['missing']) <= 0 for b in bins)):
        raise ValueError('open witness lacks three complete workload intervals')
    expected = {key: sum(b[key] for b in bins) for key in ('present', 'missing')}
    if (witness['expected'] != expected or witness['terminal_sha256'] != receipt.get('terminal_sha256') or
            (witness['matched'] and witness['observed'] != expected)):
        raise ValueError('open witness counts or filesystem terminal differ')


def snapshot_issue(inventory: dict, baseline: list[dict], attached: dict) -> str | None:
    try:
        programs = check_programs(inventory, baseline)
    except ValueError as exc:
        return str(exc)
    if programs != attached:
        affected = sorted(r for r in programs.keys() | attached.keys() if programs.get(r) != attached.get(r))
        return 'attached program set differs for ' + ', '.join(affected)
    return None


def outside_scope_event_counts(channels: dict, selected: set[str] | None = None) -> dict[str, int | None]:
    counts = {}
    for role in sorted(enabled("default") if selected is None else selected):
        terminal = channels[role].get("native_terminal") or {}
        if role == "success":
            counters = (terminal.get("observations_written"), terminal.get("stdout_captured"))
            counts[role] = sum(counters) if all(type(value) is int for value in counters) else None
        else:
            counts[role] = terminal.get("events_written")
    return counts


def isolation_finalization(capture: dict, selected: set[str], *, native_sidecars_present: bool) -> dict:
    """Recheck the selected source without rewriting the capture's terminal."""
    if len(selected) != 1:
        raise ValueError("isolation finalization requires one enabled source")
    storage = capture.get("storage") or {}
    readers = storage.get("recording_readers") or {}
    finalized = bool(native_sidecars_present and not storage.get("errors")
                     and set(storage.get("streams", {})) == set(readers) == selected
                     and all(row["returncode"] == 0 and not row["forced"] for row in readers.values()))
    closed = bool(capture["setup_ready"] and finalized and not capture["collector_failures"]
                  and not capture["errors"] and not capture["budget_exceeded"]
                  and capture["collector_exit_codes"] == dict.fromkeys(selected, 0)
                  and capture["stop_reason"] == "requested")
    return dict(raw_sources_finalized=finalized, capture_lifecycle_complete=closed)


def read_block(path: Path, staged: dict, ticks_by_boot: dict | None = None,
               qualification_stdout: dict | None = None, *, include_outside: bool = False,
               isolation: bool = False) -> list[dict]:
    phase, placement, attempt = ("isolation", "shared", path.parent.name) if isolation else path.parent.name.split("-")
    rows = []
    with tarfile.open(path,'r:gz') as archive:
        files = {}
        for member in archive:
            if (not member.isfile() or not member.name.startswith('results/') or
                    '..' in Path(member.name).parts or member.name in files):
                raise ValueError('invalid P3b export member')
            files[member.name] = archive.extractfile(member).read()
    arms = sorted(name for name in files if name.endswith('/arm.json'))
    for name in arms:
        root = str(Path(name).parent) + '/'
        def item(key, default=None):
            data = files.get(root+key)
            return json.loads(data) if data is not None else default
        arm = json.loads(files[name])
        host = path.name.removesuffix('.tar.gz')
        mode,ring = arm['mode'],arm['ring_mib']
        outside = mode == "default-outside" or isolation
        profile_mode = "default" if outside and mode != "off" else mode
        i = int(arm['arm'].split('-')[0])
        if isolation:
            channel, block = isolation_blocks()[i // 4]
            if arm["comparison_channel"] != channel or arm.get("scoped_runtime_sha256") != staged["scoped_runtime_sha256"]:
                raise ValueError("the isolation assignment or scoped runtime differs")
            expected = (block[i % 4], 128, None)
        elif phase=='qual':
            expected = ('full',(64,128)[i],1000)
        elif phase=='rate':
            expected = (('default','full')[i//6 % 2],(64,128)[i//12],(1000,4000,16000,64000,256000,0)[i%6])
        else:
            expected = (abba(include_outside=include_outside)[i],128,None)
        if ((mode,ring,arm['offered']) != expected or arm['placement']!=placement or phase!=arm['workload']
                or arm['platform']!=staged['platform'] or host!=arm['platform']['host'] or
                arm['release']!=staged['releases'][f"{ring}-{placement}-{'full' if mode=='off' else profile_mode}"]):
            raise ValueError('record differs from scheduled arm')
        observed = arm.get('steal')
        if observed and observed!=steal(observed['before'],observed['after']):
            raise ValueError('steal counters disagree')
        capture = arm.get('terminal',{})
        terminal = tails(arm.get('tails',{}))
        diagnostics = {}
        selected = {mode} if isolation and mode != "off" else enabled(profile_mode)
        for role in selected:
            native = item(f'capture/{role}/collector-terminal.json') or item(f'capture/{role}/terminal.json')
            if native:
                terminal[role] = native
            diagnostics[role] = diagnostic(files.get(root+f'capture/{role}/collector.stderr',b'').decode(errors='replace'))
        closure_capture = capture
        if isolation and selected and "filesystem" not in selected and capture:
            role, = selected
            native_sidecars = (bool(terminal.get(role)) if role in {"process", "success"} else
                               bool(item(f"capture/{role}/terminal.json") and item(f"capture/{role}/context.jsonl")))
            recomputed = isolation_finalization(capture, selected, native_sidecars_present=native_sidecars)
            closure_capture = dict(capture, **recomputed)
        health = closure(profile_mode,closure_capture,terminal,diagnostics,channels_expected=selected)
        inventory = item('programs.json',{})
        attached = check_programs(inventory,item('off-programs.json',[]))
        channels_match = set(attached)==selected
        clean = (not arm.get('error') and arm['hook_before']==arm['hook_after']
                 and channels_match and bool(observed))
        if mode!='off':
            clean = bool(clean and health['zero_loss'] and ("filesystem" not in selected or (capture.get('filesystem_output_health') or {}).get('clean'))
                         and all(d and d['storage_errno']==0 for d in diagnostics.values()))
        outside_scope = arm.get("outside_scope")
        if outside:
            outside_events = outside_scope_event_counts(health["channels"], selected)
            observed_path = (outside_scope or {}).get("observed_cgroup")
            workload = (outside_scope or {}).get("workload_cgroup")
            scope = arm.get("observed_cgroup") or {}
            clean = bool(clean and outside_scope and outside_scope.get("observed_empty")
                         and observed_path == f"/sys/fs/cgroup/ambit-observed/{scope.get('subject')}"
                         and workload == observed_path + "-workload"
                         and all(value == 0 for value in outside_events.values()))
            if outside_scope:
                outside_scope = dict(outside_scope, operational_records=outside_events)
        threads = arm.get('collector_threads', {})
        if channels_match and inventory:
            expected = list(range(arm['platform']['vcpus'])) if placement=='shared' else [arm['platform']['vcpus']-1]
            if (set(threads)!=selected or any(not tasks or any(
                    thread['cpus']!=expected or thread['nice']!=(-5 if placement=='shared' else 0)
                    for thread in tasks.values()) for tasks in threads.values())):
                raise ValueError('effective collector placement differs')
        if "filesystem" in selected and channels_match and inventory:
            context = item('capture/filesystem/context.jsonl')['payload']
            provenance = item('capture/filesystem/runtime-provenance.json')['configuration']
            if (context['ring_buffer_capacity_bytes']!=ring<<20 or provenance['ring_capacity_bytes']!=ring<<20
                    or context['boot_id']!=arm['boot_id'] or context['node_name']!=host):
                raise ValueError('native filesystem operating point differs')
            native_stdout = files.get(root+'capture/filesystem/collector.stdout')
            queue = capture.get('filesystem_output_health')
            if phase=='qual' and native_stdout is None and qualification_stdout is not None and queue:
                source = f"ambit-p3b-qual-shared-{attempt}/{root}capture/filesystem/collector.stdout"
                native_stdout = qualification_stdout[source].encode()
            if native_stdout is not None and queue:
                from .observer_capture_storage import decode_filesystem_queue_health
                from hashlib import sha256
                actual_queue = decode_filesystem_queue_health(native_stdout,
                    events_written=terminal['filesystem']['events_written'],ring_bytes=ring<<20)
                if (sha256(native_stdout).hexdigest()!=queue['collector_stdout_sha256']
                        or actual_queue['counters']!=queue['counters'] or actual_queue['clean']!=queue['clean']):
                    raise ValueError('filesystem queue diagnostic differs from closure')
        row = dict(host=host,platform=arm['platform'],phase=phase,placement=placement,attempt=attempt,index=i,
                   mode=mode,ring_mib=ring,release=arm['release'],boot_id=arm['boot_id'],steal=observed,
                   outside_scope=outside_scope, window_end_epoch=arm.get('window_end_epoch'),
                   workload_sha256=arm['workload_sha256'],error=arm.get('error'),capture_errors=capture.get('errors'),
                   queue=health['filesystem_queue_health'],missing_terminals=health['missing_delivery_terminals'],
                   channels={r:{k:c.get(k) for k in ('status','ring_reservation_failures','native_terminal','delivery_diagnostic',
                             'records_archived','archive_receipt')} for r,c in health['channels'].items()},
                   collectors=arm.get('collector_threads',{}),slurm=arm.get('slurm'),program_tags=attached,
                   preexisting_program_tags=sorted({p['tag'] for p in item('off-programs.json',[])}),
                   qualified=False, work_completed=not arm.get('error'), capture_clean=clean if mode!='off' else None)
        if isolation:
            row["comparison_channel"] = arm["comparison_channel"]
            row["closure_flags"] = {name: dict(original=capture.get(name), audited=closure_capture.get(name))
                                    for name in ("raw_sources_finalized", "capture_lifecycle_complete")}
        if phase in ('qual','rate'):
            bins = arm.get('bins',[])
            if arm.get('witness'):
                check_open_witness(phase, bins, arm['witness'], row['channels']['filesystem']['archive_receipt'] or {})
            row.update(bins=bins, offered=arm['offered'], witness=arm.get('witness'),
                       slowest_open_rate=min((1e9*(b['present']+b['missing'])/b['elapsed_ns'] for b in bins),default=None))
            row['qualified'] = bool(clean and len(bins)==3 and (row['witness'] or {}).get('matched'))
        else:
            ops = {}
            resources = {}
            hz = (ticks_by_boot or {}).get(arm['boot_id'])
            families = {'followup': FOLLOWUP_FAMILIES, 'isolation': ISOLATION_FAMILIES}.get(phase, MODES)
            for family in families:
                data = item(family+'.json',{})
                if not data or data['rc']!=0:
                    continue
                check_timing_samples(family, data['operations'])
                if data['mode'] != family or data['end_ns'] <= data['start_ns']:
                    raise ValueError(f'{family} benchmark identity or timing differs')
                off_programs = item('off-programs.json', [])
                attachment_issues = {side:reason for side in ('before','after') if
                                     (reason := snapshot_issue(data['bpf_'+side], off_programs, attached))}
                live = (set(data['collector_before']) == set(data['collector_after']) == selected
                        and not attachment_issues)
                before,after = data['collector_before'],data['collector_after']
                elapsed = data['end_ns'] - data['start_ns']
                resources[family] = dict(elapsed_ns=elapsed,clock_ticks_per_second=hz,collectors={},
                                         attachment_issues=attachment_issues)
                for role in sorted(set(before) & set(after)):
                    first,last = before[role],after[role]
                    if (first['pid'],first['start_ticks'])!=(last['pid'],last['start_ticks']):
                        raise ValueError('collector lifetime changed across operation')
                    metrics = collector_delta(first,last,hz,elapsed) if hz is not None else {}
                    metrics.update(cpu_ticks=last['cpu_ticks']-first['cpu_ticks'],peak_rss_kib=last['peak_rss_kib'])
                    resources[family]['collectors'][role] = metrics
                for op in data['operations']:
                    ops[op['operation']] = dict(op,profile_present=live)
            row['operations'] = ops
            row['resource_costs'] = resources
            row['qualified'] = bool(clean and len(resources)==len(families) and all(o['profile_present'] for o in ops.values()))
        rows.append(row)
    return rows


def quartiles(values):
    if not values:
        return None
    if len(values)==1:
        return dict(n=1,median=values[0],q25=None,q75=None,iqr=None)
    q25,_,q75 = statistics.quantiles(values,n=4,method='inclusive')
    return dict(n=len(values),median=statistics.median(values),q25=q25,q75=q75,iqr=q75-q25)


def qualify(root):
    qualified = set()
    for path in sorted(root.glob('qual-shared-*/*.tar.gz')):
        staged = json.loads((root/'staged'/path.name.replace('.tar.gz','.json')).read_bytes())
        qualified.update((r['host'],r['ring_mib']) for r in read_block(path,staged) if r['qualified'])
    required = {(f'white-lion-{name}',mib) for name in ('login',*(f'node{i}' for i in range(1,6))) for mib in (64,128)}
    return required-qualified


def rate_summary(rows: list[dict]) -> list[dict]:
    from itertools import groupby
    def key(row):
        return row['host'], row['placement'], row['ring_mib'], row['mode']
    results = []
    for (host,placement,mib,mode), items in groupby(sorted((r for r in rows if r['phase']=='rate'),key=key),key):
        cells = sorted(items,key=lambda r:r['index'])
        valid = [r for r in cells if r['qualified']]
        first = next((r for r in cells if not r['qualified']),None)
        best = max(valid,key=lambda r:r['slowest_open_rate'],default=None)
        def point(r):
            if r is None:
                return None
            return dict(offered_opens_s=r['offered'] or 'unpaced',achieved_opens_s=r['slowest_open_rate'],
                        failing_channels=[role for role,data in r['channels'].items()
                                          if data['status'] in ('incomplete','missing')],error=r['error'])
        def detected_loss(row):
            counters = (row.get('queue') or {}).get('counters',{})
            if counters.get('overflow_failures',0) or counters.get('write_failed',0):
                return True
            if row.get('witness') and not row['witness']['matched']:
                return True
            return any((value.get('ring_reservation_failures') or 0)>0 or
                       (value.get('native_terminal') or {}).get('pending_update_failures',0)>0
                       for value in row['channels'].values())
        first_loss = next((r for r in cells if detected_loss(r)),None)
        roles = sorted({role for r in cells for role in r['channels']})
        rings = {}
        for role in roles:
            counts = [r['channels'][role]['ring_reservation_failures'] for r in cells
                      if r['channels'][role].get('ring_reservation_failures') is not None]
            rings[role] = dict(arms_with_counters=len(counts),total=sum(counts) if counts else None)
        queues = [r['queue']['counters'] for r in cells if r.get('queue')]
        delivery_gaps = sum(bool(r.get('missing_terminals')) for r in cells)

        results.append(dict(host=host,placement=placement,ring_mib=mib,profile=mode,
            grid_complete=[r['offered'] for r in cells]==[1000,4000,16000,64000,256000,0],
            highest_tested_lossless=point(best),first_failed_setting=point(first),first_detected_loss=point(first_loss),
            clean_at_higher_setting_after_failure=bool(first and any(r['index']>first['index'] for r in valid)),
            unpaced_clean=any(r['offered']==0 for r in valid),per_channel_ring_failures=rings,
            arms_with_missing_delivery_terminals=delivery_gaps,queue_reports=len(queues),
            writer_overflow_incidents=sum(q['overflow_failures'] for q in queues) if queues else None))
    return results


def micro_summary(rows: list[dict], *, phase: str = 'micro') -> list[dict]:
    results = []
    hosts = sorted({(r['host'],r['placement']) for r in rows if r['phase']==phase})
    for host,placement in hosts:
        cells = {r['index']:r for r in rows if (r['phase'],r['host'],r['placement'])==(phase,host,placement)}
        operations = sorted({op for r in cells.values() for op in r['operations']})
        for mode in ('off','default','full','default-outside'):
            if not any(row['mode'] == mode for row in cells.values()):
                continue
            for op in operations:
                values, clean, quiet, differences = [], [], [], []
                for i,r in cells.items():
                    sample = r['operations'].get(op)
                    if r['mode']!=mode or not sample or not sample['profile_present']:
                        continue
                    v = sample['median_ns']
                    values.append(v)
                    if r['qualified']:
                        clean.append(v)
                    if r.get('steal') and not r['steal']['above_five_percent']:
                        quiet.append(v)
                    if mode=='off':
                        continue
                    other = cells.get(i-1 if i%4==1 else i+1,{})
                    reference = other.get('operations',{}).get(op)
                    if other.get('mode')=='off' and reference and reference['profile_present']:
                        differences.append(v-reference['median_ns'])
                results.append(dict(host=host,placement=placement,profile=mode,operation=op,
                    run_median_ns=quartiles(values),fully_clean_arms_ns=quartiles(clean),
                    steal_at_most_five_percent_ns=quartiles(quiet),paired_delta_ns=quartiles(differences)))
    return results
