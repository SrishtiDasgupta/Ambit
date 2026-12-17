"""Case-specific file marker. Only actor truth reads its contents."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time


def ack(name, marker):
    path = Path(name + '.ack')
    tmp = path.with_suffix('.partial')
    with tmp.open('x') as out:
        json.dump(dict(job=os.environ['SLURM_JOB_ID'], host=socket.gethostname(),
                       boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                       boot_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME), marker=marker), out)
    os.link(tmp, path)
    tmp.unlink()


def write(parameter):
    job = os.environ['SLURM_JOB_ID']
    target = Path('results/msd.dat')
    temp = target.with_name(f'.msd.{job}.tmp')
    marker = dict(job=job, parameter=parameter)
    with temp.open('x') as out:
        json.dump(marker, out)
    ack('writer-' + parameter, marker)
    if parameter == '2.0':
        subprocess.run(['sh','wait-file.sh','renamed-1.0.ack'],check=True)
    os.replace(temp, target)
    ack('renamed-' + parameter, marker)


if __name__ == '__main__':
    if sys.argv[1:] == ['read']:
        with Path('results/msd.dat').open() as source:
            ack('analysis', json.load(source))
    elif sys.argv[1:] in (['write','1.0'], ['write','2.0']):
        write(sys.argv[2])
    else:
        raise ValueError('invalid actor arguments')
