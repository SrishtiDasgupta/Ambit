"""Coordinate one operator-owned Stage E observer on one allowed guest."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

BASE=Path('/opt/ambit/slurm-observer')
ROOT=Path('/var/lib/ambit/observer-sessions')
STACK=Path('/etc/slurm/plugstack.conf')
OWNER=Path('/run/ambit-slurm-observer')
TOOLS=Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open('rb') as f:
        h=hashlib.sha256()
        for block in iter(lambda:f.read(1048576),b''):
            h.update(block)
    return h.hexdigest()


def command(argv,limit=300):
    return subprocess.check_output(argv,text=True,timeout=limit).strip()


def ticks():
    return [int(s) for s in Path('/proc/stat').read_text().splitlines()[0].split()[1:]]


def anchor_state(current: bytes, candidate: bytes, original: bytes, saved: bytes | None) -> str:
    if saved is not None and saved != original:
        raise ValueError('saved rollback target differs from the original preflight')
    if current == candidate and saved == original:
        return 'selected'
    if current == original:
        return 'original' if saved is None else 'restored'
    raise ValueError('idle hook lacks a verified rollback target')


def processes(binding, change):
    result={}
    for role,ident in binding['collectors'].items():
        pid=ident['pid']
        proc=Path('/proc')/str(pid)
        def identity():
            return int((proc/'stat').read_text().rsplit(') ',1)[1].split()[19])
        if identity()!=ident['start_ticks']:
            raise ValueError('collector lifetime changed before sampling')
        threads={}
        for task in (proc/'task').iterdir():
            tid=int(task.name)
            if change:
                os.setpriority(os.PRIO_PROCESS,tid,-5)
            nice=os.getpriority(os.PRIO_PROCESS,tid)
            mask=sorted(os.sched_getaffinity(tid))
            if nice!=-5 or mask!=list(range(os.cpu_count())):
                raise ValueError('collector placement or priority differs')
            threads[tid]=dict(nice=nice,cpus=mask)
        if not threads or identity()!=ident['start_ticks']:
            raise ValueError('collector lifetime changed while sampling')
        result[role]=threads
    return result


def run(op,session,mode):
    if (os.geteuid()!=0 or not re.fullmatch(r'obs-live-e2-[a-z0-9-]{1,25}',session) or
            mode not in ('default','full','off')):
        raise ValueError('unexpected operator selection')
    site=read(TOOLS/'site.json')
    host=os.uname().nodename
    platform=site['staged']['platform']
    if (platform['host']!=host or platform['kernel']!=os.uname().release or
            platform['vcpus']!=os.cpu_count() or
            Path('/proc/sys/kernel/random/boot_id').read_text().strip()!=site['before']['boot']):
        raise ValueError('guest or boot differs from inventory')
    selected=site['staged']['releases']['128-shared-'+('default' if mode=='off' else mode)]
    pin=site['staged']['artifacts']['runtime.pyz']
    if digest(BASE/selected/'runtime.pyz')!=pin or digest(TOOLS/'session.py')!=site['driver_sha256']:
        raise ValueError('release or driver changed')
    sys.path.insert(0,str(BASE/selected/'runtime.pyz'))
    from src.ambit.slurm_observer_release import verify_release
    release=verify_release(BASE/selected)
    if release['artifacts']!=site['staged']['artifacts']:
        raise ValueError('installed observer artifacts differ')
    expected=release['plugstack'].encode()
    common=['--session-id',session,'--release-id',selected,'--runtime-sha256',pin]
    def driver(action,more=()):
        return json.loads(command(['/usr/bin/python3.10','-I','-S','-B',str(TOOLS/'session.py'),action,*common,*more],600))
    def empty():
        if command(['squeue','-h']):
            raise ValueError('occupied queue at hook change')
    def unowned():
        if any(os.path.lexists(OWNER/n) for n in ('s','owner.json')):
            raise ValueError('active observer before OFF or new session')
    if op=='anchor-state':
        from session import safe_read
        from src.ambit.slurm_observer_deployment import read_active_stack, require_optional_stack
        unowned()
        current=read_active_stack(STACK,service_directory_owner=(128,128))
        original=site['before']['stack'].encode()
        saved_path=ROOT/session/'original-plugstack.conf'
        saved=safe_read(saved_path) if saved_path.exists() else None
        state=anchor_state(current,expected,original,saved)
        if state=='selected':
            activation=read(ROOT/session/'activated.json')
            if activation['session_id']!=session or activation['verification']!='optional-hook-selected':
                raise ValueError('missing matching hook activation')
        plugin=release['artifacts']['observer.so']
        profiles={}
        for profile in ('default','full'):
            rid=site['staged']['releases']['128-shared-'+profile]
            verified=verify_release(BASE/rid)
            profiles[profile]=require_optional_stack(verified['plugstack'].encode(),BASE/rid/'observer.so')
            if verified['artifacts']['observer.so']!=plugin:
                raise ValueError('the observer hook differs by profile')
        return dict(host=host,session=session,state=state,original_sha256=hashlib.sha256(original).hexdigest(),
                    selected_sha256=hashlib.sha256(current).hexdigest(),saved_sha256=digest(saved_path) if saved is not None else None,
                    plugin_sha256=plugin,profile_stack_sha256=profiles)
    if op=='start':
        empty()
        unowned()
        before=STACK.read_bytes()
        args=[]
        initial=site['before']
        if before==initial['stack'].encode():
            previous=initial['previous_release']
            if previous:
                args=['--previous-release-id',previous,'--previous-runtime-sha256',initial['previous_runtime']]
        else:
            previous=site['staged']['releases']['128-shared-default']
            if before!=verify_release(BASE/previous)['plugstack'].encode():
                raise ValueError('unreviewed current stack')
            args=['--previous-release-id',previous,'--previous-runtime-sha256',pin]
        for directory in (ROOT,OWNER):
            directory.mkdir(mode=0o700,exist_ok=True)
            st=directory.lstat()
            if directory.is_symlink() or st.st_uid!=0 or st.st_mode&0o077:
                raise ValueError('untrusted session directory')
        result={}
        try:
            result['prepare']=driver('prepare',args)
            command(['systemctl','daemon-reload'])
            command(['systemctl','start',f'ambit-{session}-capture.service',f'ambit-{session}-notices.service'])
            ready=driver('ready')
            result['priority']=processes(ready,True)
            result['activation']=driver('activate')
            result['ready']=driver('check')
            return result
        except BaseException:
            if (ROOT/session/'plan.json').is_file():
                driver('rollback')
            raise
    if op in ('stop','rollback'):
        empty()
        return driver(op)
    if op=='baseline':
        unowned()
        if STACK.read_bytes()!=site['before']['stack'].encode():
            raise ValueError('original Slurm hook was not restored')
        return dict(host=host,restored=True)
    if op in ('before','after'):
        point=dict(host=host,platform=platform,boot=site['before']['boot'],mode=mode,release=selected,
                   stack_sha256=digest(STACK),ticks=ticks(),sample_ns=time.monotonic_ns(),
                   free={k:os.statvfs(k).f_bavail*os.statvfs(k).f_frsize for k in ('/var/lib','/nfshome')})
        try:
            if mode=='off':
                unowned()
                if STACK.read_bytes()!=expected:
                    raise ValueError('passive OFF hook differs from approved anchor')
                point['collector_threads']={}
                global_programs=json.loads(command([str(TOOLS/'inventory'),'programs']))
                tags=set(p['tag'] for p in global_programs)
                if tags.intersection(site['qualified_sensor_tags']):
                    raise ValueError('OFF has an active qualified sensor program')
                point['off_program_tags']=sorted(tags)
            else:
                binding=driver('check')
                point['collector_threads']=processes(binding,False)
                if session.startswith('obs-live-e2-p100-'):
                    from isc_poll100 import witness
                    point['poll100']=witness(binding['collectors'])
                if session.startswith(('obs-live-e2-d3-','obs-live-e2-p100-')):
                    point['collector_cpu']={}
                    for role, identity in binding['collectors'].items():
                        pid=identity['pid']
                        stat=(Path('/proc')/str(pid)/'stat').read_text().rsplit(') ',1)[1].split()
                        if int(stat[19])!=identity['start_ticks']:
                            raise ValueError('collector changed during CPU sample')
                        point['collector_cpu'][role]=dict(pid=pid,start_ticks=int(stat[19]),
                            ticks=int(stat[11])+int(stat[12]),hz=os.sysconf('SC_CLK_TCK'))
                from isc_perf_probe import bpf_state
                inventory=bpf_state({k:v['pid'] for k,v in binding['collectors'].items()},str(TOOLS/'inventory'))
                point['program_tags']={}
                for role,owned in inventory.items():
                    ids={p['id'] for p in owned['programs']}
                    attached={link['prog_id'] for link in owned['links']}
                    for fd in owned.get('tracepoint_fds',[]):
                        if role!='success' or fd['event']!='sys_exit_write' or fd['fd_type']!='tracepoint':
                            raise ValueError('unrecognized perf-event attachment')
                        attached.add(fd['prog_id'])
                    if not ids or ids!=attached:
                        raise ValueError('missing collector program attachment')
                    point['program_tags'][role]=sorted(p['tag'] for p in owned['programs'])
            for path,pinned in site['before']['prerequisites'].items():
                if path in ('/etc/slurm/flexcluster-ambit.plugstack.conf','/opt/flexcluster/ambit-egress/ambit-egress.so',
                            '/usr/local/bin/flexcluster-ambit-srun') and digest(Path(path))!=pinned:
                    raise ValueError('active worker access policy differs')
        except Exception as exc:
            if op=='before':
                raise
            point['profile_error']=str(exc)
        return point
    if op=='health':
        if mode=='off':
            return dict(mode='off',enabled=[],host=host)
        from isc_perf_delivery_sweep import native_tails
        capture=ROOT/session/'capture'
        result=read(capture/'terminal.json')
        if (result['session_id'],result['source_host'],result['boot_id'])!=(session,host,site['before']['boot']):
            raise ValueError('capture terminal identity differs')
        result_tails=native_tails({'terminal':result})
        channels={}
        for role in read(capture/'binding.json')['collector_pids']:
            native=None
            for name in ('collector-terminal.json','terminal.json'):
                if (capture/role/name).exists():
                    native=read(capture/role/name)
                    break
            if native is None and role in result_tails:
                native=result_tails[role]['record']['payload']
            err=capture/role/'collector.stderr'
            channels[role]=dict(native_terminal=native,diagnostics=err.read_text(errors='replace')[-3500:] if err.exists() else None)
        notices=ROOT/session/'notices'
        terminal=read(notices/'terminal.json') if (notices/'terminal.json').exists() else None
        return dict(host=host,mode=mode,release=selected,terminal=result,channels=channels,
                    native_tails=result_tails,notice_terminal=terminal,
                    notice_journal_sha256=digest(notices/'notices.jsonl') if (notices/'notices.jsonl').exists() else None)
    raise ValueError('unknown capture action')


if __name__=='__main__':
    sys.path.insert(0,str(TOOLS))
    print(json.dumps(run(*sys.argv[1:]),sort_keys=True))
