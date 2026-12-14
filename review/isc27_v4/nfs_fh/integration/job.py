"""One private Slurm control through the normal continuous capture/archive reader."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time

from src.ambit.nfs_open_identity import open_identities
from src.ambit.observer_capture_replay import materialize_capture
from src.ambit.observer_segment_storage import FilesystemArchive
from src.ambit.isc_scope_replay_source import ScopedReplay
from src.ambit.slurm_observer_capture import run_passive_node_capture
from src.ambit.slurm_observer_release import verify_release
from src.ambit.study_history_noaa import file_records


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(work, shared, case, workflow=None):
    host=os.uname().nodename
    root=work/case
    root.mkdir(mode=0o755)
    domain=shared/'data'
    project_input=domain/('alias' if case=='reader' else 'checkpoint')
    # Wait only in the qualification workload so both sensors see the selected open.
    action=('open(sys.argv[1],"xb").write(b"first")' if case=='writer' else
            'assert open(sys.argv[1],"rb").read()=='+repr(b'first' if case=='reader' else b'second'))
    command=shlex.join(['python3','-c','import sys; '+action,str(project_input)])
    ready = root/'ready'
    options = []
    if workflow == "lammps":
        ready = shared/(case+'-ready')
        options = ['--ntasks=2']
        input_file = work/('produce.in' if case == 'writer' else 'continue.in')
        science = domain/(case+'.in')
        science.write_text(input_file.read_text().replace('@CHECKPOINT@', str(project_input)))
        science.chmod(0o444)
        command = shlex.join(['bash', '-ec', 'source /usr/share/lmod/lmod/init/bash; module use /opt/site/modules; module load lammps; exec srun --mpi=pmi2 -n2 lmp -in "$1" -log "$2"', 'lammps', str(science), str(domain/(case+'.log'))])
    script=f'for i in $(seq 1 90); do test -e {ready} && exec {command}; sleep 1; done; exit 81'
    configs=sorted(Path('/opt/ambit/slurm-observer').glob('*/capture-profile.json'))
    for path in configs:
        profile=json.loads(path.read_bytes())
        if profile.get('filesystem_ring_capacity_bytes')==134217728 and profile.get('recording_policy'):
            verify_release(path.parent)
            break
    else:
        raise ValueError('No verified 128 MiB campaign baseline')
    profile['source_selection']='filesystem-attribution-v1'
    profile.pop('unix_socket_path_context',None)
    profile.pop('filesystem_capture_cgroup',None)
    profile['maximum_seconds']=140
    profile['storage'].update(spool=str(root/'spool'),archive=str(shared/(host+'-'+case+'-archive')))
    profile['nfs-open-handles-v1']='/nfshome'
    for role, name in [('filesystem_bpf','filesystem-prototype.bpf.o'),('filesystem_collector','filesystem-prototype')]:
        artifact=work.parent/'ambit-nfs-qual121202'/name
        profile[role],profile[role+'_sha256']=str(artifact),sha(artifact)
    job=subprocess.check_output(['runuser','-u','user_srishti','--','sbatch','--parsable','--time=3',
            '--partition=ambit','--nodelist='+host,'--nodes=1','--chdir='+str(domain),
            *options,'--output='+str(domain/'%j.out'),'--wrap='+script],text=True).strip()
    assert job.isdecimal()
    (root/'job-id').write_text(job)
    target=Path('/sys/fs/cgroup/system.slice/slurmstepd.scope')/('job_'+job)
    for _ in range(90):
        if target.is_dir(): break
        time.sleep(1)
    else: raise ValueError('Allocated cgroup unavailable')
    group=int(subprocess.check_output([profile['cgroup_probe'],'--cgroup',str(target)]).split()[1])
    profile['observed_cgroup']=dict(kind='slurm-job',subject=job,host=host,cgroup_id=group,
                      boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip())
    profile['capture_cgroup']=str(target)
    os.sched_setaffinity(0,profile['recording_policy']['cpu_affinity'])
    capture=root/'capture'
    terminal=run_passive_node_capture(profile,capture,session_id='nfs-'+job,
                      on_ready=lambda _: ready.touch(), stop_requested=lambda:not target.exists())
    assert terminal['capture_lifecycle_complete'] and terminal['cgroup_retired_before_close'],terminal['errors']
    folder=root/'replay'
    materialize_capture(capture, FilesystemArchive(Path(profile['storage']['archive']),create=False),
                        folder,expected_manifest_sha256=sha(capture/'SHA256SUMS'))
    pins={name:digest for digest,name in (line.split('  ',1) for line in (folder/'SHA256SUMS').read_text().splitlines())}
    members={n:(folder/n).read_bytes() for n in pins}
    assert all(hashlib.sha256(v).hexdigest()==pins[n] for n,v in members.items())
    replay=ScopedReplay(folder,job,host,members,pins,{})
    rows=file_records(members)
    keys=open_identities(replay,rows)
    found=[(i,r) for i,r in rows if r.result>=0 and r.input_path==os.fsencode(project_input)]
    if workflow == "lammps":
        assert found and len({keys[i][0] for i, _ in found}) == 1
        science_log = (domain/(case+'.log')).read_text()
        expected = 20 if case == "writer" else 40
        assert any(line.split()[:2] == [str(expected), "256"] for line in science_log.splitlines())
        if case == "reader":
            assert any(line.split()[:2] == ["20", "256"] for line in science_log.splitlines())
        assert 'Loop time' in science_log
    else:
        assert len(found) == 1
    number,opened=found[0]
    key,refs=keys[number]
    result=dict(job=job,host=host,path=str(project_input),identity=key,ordinal=number,
                device=[opened.device_major,opened.device_minor],inode=opened.inode,pid=opened.pid,
                evidence=refs+[replay.evidence('filesystem/filesystem.raw',ordinal=number)],
                capture_sha256=sha(capture/'SHA256SUMS'),replay_sha256=sha(folder/'SHA256SUMS'),
                archive=profile['storage']['archive'],retired=terminal['cgroup_retired_before_close'],
                collector_exits=terminal['collector_exit_codes'])
    if workflow:
        result.update(workflow=workflow, final_step=expected, atoms=256, open_ordinals=[i for i,_ in found])
    (root/'result.json').write_text(json.dumps(result,indent=2))


if __name__=='__main__':
    run(Path(sys.argv[1]),Path(sys.argv[2]),*sys.argv[3:])
