"""Witness the staged and project views, then exec the scientific rank."""

import json
import os
from pathlib import Path
import socket
import sys
import time

sys.path.insert(0, '/contract')
from mount_probe import mount_table, project_aliases, read_probe


def main():
    cell, project, *command = sys.argv[1:]
    rank = int(os.environ['SLURM_PROCID'])
    visible = cell == 'A'
    mounts_raw = Path('/proc/self/mountinfo').read_text()
    mounts = tuple(mount_table(mounts_raw))
    by_target = {entry['target']: entry for entry in mounts}
    stage = by_target['/job-inputs']
    project_mount = by_target.get('/shared-project')
    aliases = project_aliases(mounts, stage)
    marker = read_probe(Path('/shared-project/visibility-witness'))
    host_alias = read_probe(Path(project) / 'visibility-witness')
    staged_marker = Path('/job-inputs/stage-marker').read_bytes()
    mode = os.environ.get('FLEXCLUSTER_AMBIT_EGRESS_MODE')
    revision = os.environ.get('FLEXCLUSTER_AMBIT_EGRESS_REVISION')
    allowed = (mode, revision) == ('noaa-allow', 'white-lion-ambit-noaa-v1')
    valid_mount = ('ro' in stage['mode'] and 'rw' in by_target['/work']['mode'] and staged_marker == b'cavity stage\n'
                   and marker['visible'] == visible and not host_alias['visible']
                   and aliases == (['/shared-project'] if visible else [])
                   and (project_mount is None or 'ro' in project_mount['mode']))
    record = dict(rank=rank, pid=os.getpid(), host=socket.gethostname(), mountinfo=mounts_raw,
                  boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                  pre_exec_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME), profile=cell, mode=mode,
                  revision=revision, stage=stage, shared=project_mount, project_aliases=aliases,
                  shared_memory=by_target.get('/dev/shm'),
                  mount_namespace_inode=os.stat('/proc/self/ns/mnt').st_ino,
                  host_path=host_alias, project_marker=marker, valid=valid_mount and allowed)
    with Path(f'/work/view-{rank}.json').open('x') as stream:
        json.dump(record, stream, sort_keys=True)
    if not record['valid']:
        raise ValueError('worker mount or installed egress policy differs from the declared profile')
    os.environ['OPENBLAS_NUM_THREADS'] = '1'
    os.environ['LD_LIBRARY_PATH'] = '/petsc-build:/opt/ambit/mpich/lib:/opt/ambit/slurm/lib'
    os.execv(command[0], command)


if __name__ == '__main__':
    main()
