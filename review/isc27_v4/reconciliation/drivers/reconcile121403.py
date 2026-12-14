"""Qualify the normal campaign release builder with a worker Slurm cgroup."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

# Production imports the capture implementation from this operator-pinned zip.
if (Path(__file__).parent/'runtime.pyz').exists():
    sys.path.insert(0,str(Path(__file__).parent/'runtime.pyz'))

# Only the independent reader comes from the immutable, operator-owned analysis release.
import src.ambit
src.ambit.__path__.append('/nfshome/ambit-final-releases/e4e03ef5afa04c6ba58a1185ae9c09d9a9b4d4e7/src/ambit')
from src.ambit.isc_campaign_capture_release import stage_campaign_capture
from src.ambit.isc_scope_replay_source import ScopedReplay
from src.ambit.nfs_open_identity import open_identities, POLICY, SIDECAR, DOMAIN
from src.ambit.observer_capture_replay import materialize_capture
from src.ambit.observer_segment_storage import FilesystemArchive
from src.ambit.slurm_observer_release import verify_release
from src.ambit.slurm_observer_capture import run_passive_node_capture, capture_channels
from src.ambit.study_history_noaa import file_records


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(work, shared, case):
    host=os.uname().nodename
    root=work/case
    root.mkdir(mode=0o755)
    candidate=json.loads((work/'candidate.json').read_bytes())
    pins=dict(candidate['native_artifacts_by_host'][host])
    pins['runtime.pyz']=candidate['runtime_sha256']
    base=Path('/opt/ambit/slurm-observer')
    for file in sorted(base.glob('*/capture-profile.json')):
        cfg=json.loads(file.read_bytes())
        if cfg.get('filesystem_ring_capacity_bytes')!=134217728 or cfg.get('source_selection')!='benchmark-minus-transfer-v1':continue
        release=verify_release(file.parent)
        if release['artifacts']==pins:break
    else: raise ValueError('Frozen campaign release not present')
    incoming=root/'incoming'
    incoming.mkdir()
    for name in pins:shutil.copyfile(file.parent/name,incoming/name)
    extension=None
    if case!='baseline':
        overlay=json.loads((work/'capture-overlay.json').read_bytes())
        extension=overlay[POLICY][host]
        assert sha(work/'runtime.pyz')==overlay['runtime_sha256']
        shutil.copyfile(work/'runtime.pyz',incoming/'runtime.pyz')
        pins['runtime.pyz']=overlay['runtime_sha256']
    storage=dict(cfg['storage'],spool=str(root/'spool'),archive=str(shared/(host+'-'+case+'-archive')))
    staged=stage_campaign_capture(incoming,base,pins,cfg,storage,extension)
    profile=staged['capture_profile'].copy()
    assert len(capture_channels(profile))>=5
    target=shared/'data'/('alias' if case=='reader' else 'replacement' if case=='different' else 'checkpoint')
    ready=root/'ready'
    command=f'for i in $(seq 1 120); do if test -f {ready}; then exec /usr/bin/python3 {work}/opens.py {target}; fi; sleep 1; done; exit 81'
    identifier=subprocess.check_output(['runuser','-u','user_srishti','--','sbatch','--parsable','--time=4','--partition=ambit','-w',host,'--nodes=1','--chdir='+str(shared/'data'),'--output='+str(shared/'data/%j.out'),'--wrap='+command],text=True).strip()
    assert identifier.isdecimal()
    group=Path('/sys/fs/cgroup/system.slice/slurmstepd.scope')/('job_'+identifier)
    for _ in range(120):
        if group.is_dir():break
        time.sleep(1)
    assert group.is_dir()
    profile.update(observed_cgroup=dict(kind='slurm-job',subject=identifier,host=host,cgroup_id=int(subprocess.check_output([profile['cgroup_probe'],'--cgroup',str(group)]).split()[1]),boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip()),capture_cgroup=str(group))
    os.sched_setaffinity(0,profile['recording_policy']['cpu_affinity'])
    capture=root/'capture'
    terminal=run_passive_node_capture(profile,capture,session_id='rc-'+identifier,on_ready=lambda _:ready.touch(),stop_requested=lambda:not group.exists())
    assert terminal['capture_lifecycle_complete'] and terminal['cgroup_retired_before_close'],terminal['errors']
    replay=root/'replay'
    materialize_capture(capture,FilesystemArchive(Path(storage['archive']),create=False),replay,expected_manifest_sha256=sha(capture/'SHA256SUMS'))
    checks={n:h for h,n in (line.split('  ',1) for line in (replay/'SHA256SUMS').read_text().splitlines())}
    members={n:(replay/n).read_bytes() for n in checks}
    assert all(hashlib.sha256(v).hexdigest()==checks[n] for n,v in members.items())
    scoped=ScopedReplay(replay,identifier,host,members,checks,{})
    rows=file_records(members)
    identity=open_identities(scoped,rows)
    found=[n for n,row in rows if row.input_path==os.fsencode(target) and row.result>=0]
    timings=json.loads((shared/'data'/(identifier+'.out')).read_bytes())
    assert len(found)==timings['opens'] and len(found)>0
    keys={json.dumps(identity[n][0],sort_keys=True) for n in found} if extension else set()
    assert len(keys)==int(bool(extension))
    accounting=subprocess.check_output(['sacct','-X','-j',identifier,'-no','State,ExitCode','-P'],text=True).strip()
    assert accounting=='COMPLETED|0:0',accounting
    out=dict(case=case,host=host,job=identifier,release=staged['release_id'],profile=checks['capture-profile.json'],channels=capture_channels(profile),identity=json.loads(keys.pop()) if keys else None,sidecar=checks.get(SIDECAR),domain=checks.get(DOMAIN),capture=sha(capture/'SHA256SUMS'),replay=sha(replay/'SHA256SUMS'),archive=storage['archive'],accounting=accounting,timings=timings)
    (root/'result.json').write_text(json.dumps(out,indent=2))


if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
