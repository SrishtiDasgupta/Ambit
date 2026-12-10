"""One independently closed observer session per P3b workload arm (trusted host)."""
import hashlib
import json
import os
from pathlib import Path
import pwd
import signal
import subprocess
import sys
import time

# The deployment play creates this root-owned, non-writable source directory.
sys.path.insert(0,str(Path(__file__).resolve().parent))
import isc_perf_p3b as design
import isc_perf_probe as p0
from isc_perf_delivery_sweep import native_tails


def cpu_ticks():
    return [int(v) for v in Path('/proc/stat').read_text().splitlines()[0].split()[1:]]


def pinned(path, pin):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != pin:
        raise ValueError(f'archive digest differs at {path}')
    return data


def open_witness(capture, workload, group_id, archive_elapsed_ns=None):
    from src.ambit.filesystem_sensor_abi import _RECORD
    receipt = capture['storage']['archive_terminal_receipts']['filesystem']
    stream = Path(receipt['archive_root'])/'streams'/receipt['stream_id']
    terminal = json.loads(pinned(stream/'terminal.json',receipt['terminal_sha256']))
    if (terminal['source_context']['channel'] != 'filesystem' or terminal['stream_id'] != receipt['stream_id']
            or terminal['source_context']['capture_session_id'] != capture['session_id']):
        raise ValueError('filesystem archive source differs')
    pid = workload[0]['pid']
    count = {'present':0,'missing':0}
    total = 0
    segments = []
    for part in terminal['segments']:
        directory = stream/f"{part['ordinal']:020d}"
        desc = json.loads(pinned(directory/'commit.json',part['descriptor_sha256']))
        data = pinned(directory/'payload',desc['payload_sha256'])
        if (len(data) != desc['record_count']*680 or desc['stream_id'] != receipt['stream_id']
                or desc['ordinal'] != part['ordinal']):
            raise ValueError('invalid fixed-record segment')
        total += desc['record_count']
        if archive_elapsed_ns is not None:
            segments.append(dict(ordinal=part['ordinal'],bytes=len(data),
                                 begin_ns=(directory/'upload.lock').stat().st_mtime_ns,
                                 end_ns=(directory/'commit.json').stat().st_mtime_ns))
        for pos in range(0,len(data),680):
            if data[pos:pos+8] != (672).to_bytes(8,'big'):
                raise ValueError('invalid native record frame')
            fields = _RECORD.unpack_from(data,pos+8)
            if fields[14] == pid and fields[6] == group_id:
                name = fields[-4].rstrip(b'\0')
                if name == b'p3b-present' and fields[7] >= 0:
                    count['present'] += 1
                elif name == b'p3b-missing' and fields[7] == -2:
                    count['missing'] += 1
    expected = {key:sum(b[key] for b in workload) for key in count}
    witness = dict(observed=count, expected=expected, matched=count==expected and total==terminal['record_count'],
                   terminal_sha256=receipt['terminal_sha256'])
    if archive_elapsed_ns is not None:
        witness['archive_bandwidth'] = design.archive_bandwidth(segments, archive_elapsed_ns)
    return witness


def run_arm(work, config, slug, mode, ring, placement, kind, rate, *, measure_archive=False, poll100=False,
            scoped=False, isolated_channel=None):
    base = Path('/opt/ambit/slurm-observer')
    isolation = kind == "isolation"
    outside = mode == "default-outside" or isolation
    if outside and (not scoped or kind not in ("micro", "isolation")):
        raise ValueError("outside-scope arms require scoped timing")
    profile_mode = "default" if outside else mode
    release = config['releases'][f"{ring}-{placement}-{'full' if mode=='off' else profile_mode}"]
    runtime = work/'runtime.pyz' if scoped else base/release/'runtime.pyz'
    if scoped and design.digest(runtime) != config['scoped_runtime_sha256']:
        raise ValueError('scoped benchmark runtime differs from its pin')
    sys.path.insert(0,str(runtime))
    from src.ambit.slurm_observer_release import verify_release
    from src.ambit.slurm_observer_capture import capture_channels, run_passive_node_capture
    manifest = verify_release(base/release)
    profile = manifest['capture_profile']
    if isolation and mode != "off":
        if isolated_channel not in design.ISOLATED_CHANNELS or mode != isolated_channel:
            raise ValueError("invalid single-channel measurement")
        from src.ambit import slurm_observer_capture
        selection = f"f3-only-{isolated_channel}"
        slurm_observer_capture._SELECTED_CHANNELS[selection] = (isolated_channel,)
        profile = dict(profile, source_selection=selection)
    platform = config['platform']
    actual_cpu = next(s.split(':',1)[1].strip() for s in Path('/proc/cpuinfo').read_text().splitlines() if s.startswith('model name'))
    if (manifest['artifacts'] != config['artifacts'] or os.cpu_count()!=platform['vcpus'] or
            os.uname().nodename != platform['host'] or os.uname().release != platform['kernel'] or actual_cpu != platform['cpu_model']):
        raise ValueError('release or guest measurements differ')
    if not p0.START <= time.time() < p0.STOP-180:
        raise TimeoutError('outside measurement window')
    host = platform['host']
    timing = kind in ('micro', 'followup', 'isolation')
    measure_hosts = ('white-lion-node1','white-lion-node2') if scoped else ('white-lion-node1','white-lion-login')
    if kind != 'qual' and host not in measure_hosts:
        raise ValueError('not a measurement host')
    result = work/'results'/slug
    result.mkdir(mode=0o700)
    session = f'{work.name}-{slug}'
    group = Path('/sys/fs/cgroup/ambit-observed', session) if scoped else Path(profile['filesystem_capture_cgroup'])/session
    workload_group = group.with_name(session + "-workload") if outside else group
    owner = Path('/run/ambit-slurm-observer')
    expected_cpus = profile['recording_policy']['cpu_affinity']
    affinity = sorted(os.sched_getaffinity(0))
    hook = Path('/etc/slurm/plugstack.conf')
    report = dict(platform=platform, release=release, window_end_epoch=p0.STOP, ring_mib=ring, mode=mode, placement=placement,
                  arm=slug, workload=kind, offered=rate, workload_cpu=0, hook_before=design.digest(hook),
                  boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                  workload_sha256=design.digest(work/('bench' if timing else 'opens')),
                  inventory_sha256=design.digest(work/'inventory'))
    if isolation:
        report['comparison_channel'] = isolated_channel
    program = str(work/'inventory')
    child = None
    owns_group = False
    owns_workload_group = False
    start_ticks = None
    end_ticks = None
    archive_start_ns = None
    archive_elapsed_ns = None
    def ready(binding):
        nonlocal child, start_ticks, archive_start_ns
        pids = binding['collector_pids']
        if set(pids) != (set() if mode=='off' else set(capture_channels(profile))):
            raise ValueError('collector set differs')
        states = {}
        for role, pid in pids.items():
            states[role] = {}
            for task in (Path('/proc')/str(pid)/'task').iterdir():
                tid = int(task.name)
                want_nice = -5 if placement=='shared' else 0
                os.setpriority(os.PRIO_PROCESS,tid,want_nice)
                mask = sorted(os.sched_getaffinity(tid))
                nice = os.getpriority(os.PRIO_PROCESS,tid)
                if mask != expected_cpus or nice != want_nice:
                    raise ValueError('collector placement or priority differs')
                states[role][tid] = dict(cpus=mask,nice=nice)
        report['collector_threads'] = states
        if poll100:
            from isc_poll100 import witness
            report['poll100']=witness({role:{'pid':pid} for role,pid in pids.items()})
        p0.save(result/'pids.json',pids)
        p0.save(result/'lifetimes.json',{role:p0._start_ticks(pid) for role,pid in pids.items()})
        p0.save(result/'programs.json',p0.bpf_state(pids,program))
        account = pwd.getpwnam('user_srishti')
        def enter():
            (group/'cgroup.procs').write_text(str(os.getpid()))
            os.sched_setaffinity(0,[0])
            os.initgroups(account.pw_name,account.pw_gid)
            os.setgid(account.pw_gid)
            os.setuid(account.pw_uid)
        start_ticks = cpu_ticks()
        if measure_archive:
            archive_start_ns = time.monotonic_ns()
        if timing:
            child = subprocess.Popen([sys.executable,'-I','-S','-B',str(work/'isc_perf_p3b_live.py'),'block',
                str(work),str(workload_group),str(result),'[0]',program,kind],start_new_session=True)
        else:
            with (result/'bins.jsonl').open('xb') as out:
                child = subprocess.Popen([work/'opens',str(rate),'60' if kind=='qual' else '2000'],
                    cwd=work, preexec_fn=enter, stdout=out, start_new_session=True)
    def finished():
        nonlocal end_ticks
        if child is not None and child.poll() is not None:
            if end_ticks is None:
                end_ticks = cpu_ticks()
            return True
        return time.time() >= p0.STOP-180
    try:
        if any((owner/key).exists() for key in ('owner.json','s')):
            raise ValueError('an observer is already active')
        if not host.endswith('login'):
            detail = subprocess.check_output(['scontrol','show','node',host,'-o'],text=True)
            report['slurm'] = detail
            effective = 'CPUEfctv=7' if placement=='reserved' else 'CPUEfctv=8'
            idle = 'State=IDLE' in detail.split() or poll100 and 'State=IDLE+RESERVED' in detail.split()
            if effective not in detail.split() or 'CPUAlloc=0' not in detail.split() or not idle:
                raise ValueError('live scheduler placement or availability differs')
        if subprocess.check_output(['squeue', '-h', '--states=RUNNING,CONFIGURING,COMPLETING']).strip():
            raise ValueError('cluster has active jobs')
        if scoped:
            group.parent.mkdir(mode=0o755, exist_ok=True)
        group.mkdir()
        owns_group = True
        if outside:
            workload_group.mkdir()
            owns_workload_group = True
            if (group / "cgroup.procs").read_text().strip() or any(p.is_dir() for p in group.iterdir()):
                raise ValueError("the observed subtree must be empty")
        if scoped:
            from src.ambit.observed_cgroup_scope import scope_path
            probe = subprocess.check_output([profile['cgroup_probe'], '--cgroup', str(group)], text=True, timeout=5)
            scope = dict(kind='controller', subject=session, host=host, boot_id=report['boot_id'],
                         cgroup_id=int(probe.split()[1]))
            profile = dict(profile, capture_cgroup=scope_path(scope), observed_cgroup=scope)
            profile.pop('filesystem_capture_cgroup', None)
            report.update(observed_cgroup=scope, scoped_runtime_sha256=config['scoped_runtime_sha256'])
        p0.save(result/'off-programs.json',json.loads(subprocess.check_output([program,'programs'])))
        if mode=='off':
            ready({'collector_pids':{}})
            child.wait(timeout=min(540,p0.STOP-time.time()-70))
            finished()
        else:
            os.sched_setaffinity(0,expected_cpus)
            if poll100:
                from src.ambit import slurm_observer_capture
                from isc_poll100 import wrap
                original = wrap(slurm_observer_capture, profile)
            try:
                capture = run_passive_node_capture(profile,result/'capture',session_id=session,trusted_uid=0,
                                                    on_ready=ready,stop_requested=finished)
            finally:
                if poll100:
                    slurm_observer_capture.subprocess.Popen = original
            if archive_start_ns is not None:
                archive_elapsed_ns = time.monotonic_ns() - archive_start_ns
            report['terminal'] = capture
            report['tails'] = native_tails({'terminal':capture})
        if child is None or child.poll()!=0 or end_ticks is None:
            raise ValueError('workload incomplete')
        if outside:
            report["outside_scope"] = dict(observed_cgroup=str(group), workload_cgroup=str(workload_group),
                observed_empty=not (group / "cgroup.procs").read_text().strip()
                and not any(p.is_dir() for p in group.iterdir()))
        if not timing:
            bins = [json.loads(row) for row in (result/'bins.jsonl').read_text().splitlines()]
            if len(bins)!=3 or len({b['pid'] for b in bins})!=1 or any(b['elapsed_ns']<(60000000 if kind=='qual' else 2000000000) for b in bins):
                raise ValueError('incomplete rate bins')
            report['bins'] = bins
            report['witness'] = open_witness(capture,bins,group.stat().st_ino,archive_elapsed_ns)
    except Exception as exc:
        report['error'] = repr(exc)
    finally:
        if child is not None and child.poll() is None:
            os.killpg(child.pid,signal.SIGTERM)
            child.wait(timeout=10)
        os.sched_setaffinity(0,affinity)
        if owns_workload_group:
            workload_group.rmdir()
        if owns_group:
            group.rmdir()
        report['hook_after'] = design.digest(hook)
        report['steal'] = design.steal(start_ticks,end_ticks) if start_ticks and end_ticks else None
        p0.save(result/'arm.json',report)
    return report


def run(work, phase, placement, *, poll100=False, scoped=False, include_outside=False):
    config = json.loads((work/'staged.json').read_bytes())
    (work/'results').mkdir()
    if phase=='qual':
        cells = [('full',ring,1000) for ring in (64,128)]
    elif phase == 'isolation':
        cells = [(mode, 128, None) for _, orders in design.isolation_blocks() for mode in orders]
    elif phase=='rate':
        cells = [(mode,ring,rate) for ring in (64,128) for mode in ('default','full')
                 for rate in (1000,4000,16000,64000,256000,0)]
    elif phase=='micro' or (phase=='followup' and placement=='reserved'):
        cells = [(mode,128,None) for mode in design.abba(include_outside=include_outside)]
    else:
        raise ValueError('unknown phase')
    for index,(mode,ring,rate) in enumerate(cells):
        writer_grid = work.name.startswith('ambit-ew-')
        if writer_grid and (phase!='rate' or placement!='shared' or config['platform']['host']!='white-lion-node1'):
            raise ValueError('unexpected Stage E rate design')
        if writer_grid and ring!=128:
            continue
        if time.time() >= p0.STOP-180:
            break
        slug = f'{index:02d}-{mode}'
        isolated_channel = design.isolation_blocks()[index // 4][0] if phase == "isolation" else None
        arm = run_arm(work,config,slug,mode,ring,placement,phase,rate,measure_archive=writer_grid,poll100=poll100,
                      scoped=scoped, isolated_channel=isolated_channel)
        print(slug,arm.get('error','finished'),flush=True)


if __name__ == '__main__':
    is_block = sys.argv[1] == 'block'
    work = Path(sys.argv[2] if is_block else sys.argv[1])
    window_file = work/'window.json'
    if window_file.exists():
        window = json.loads(window_file.read_bytes())
        p0.STOP = float(window['end_epoch'])
        if 'start_epoch' in window:
            p0.START = float(window['start_epoch'])
    p0.block_deadlines(p0.STOP-180)
    if is_block:
        group,arm,cpus,program = sys.argv[3:7]
        kind = sys.argv[7] if len(sys.argv)>7 else 'micro'
        if kind not in ('micro','followup','isolation'):
            raise ValueError('unknown timing block')
        p0.block(work,Path(group),Path(arm),json.loads(cpus),program,work_deadline=p0.STOP-180,
                 families={"followup": design.FOLLOWUP_FAMILIES,
                           "isolation": design.ISOLATION_FAMILIES}.get(kind))
    else:
        flags = set(sys.argv[4:])
        if not flags <= {"poll100", "scoped", "include-outside"} or ("scoped" in flags and "poll100" not in flags):
            raise ValueError("invalid observer benchmark options")
        if "include-outside" in flags and "scoped" not in flags:
            raise ValueError("outside-scope arms require scoped measurement")
        run(work,sys.argv[2],sys.argv[3],poll100="poll100" in flags,scoped="scoped" in flags,
            include_outside="include-outside" in flags)
