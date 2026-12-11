"""Run as the workload UID in each real shell/step namespace after review."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project',type=Path)
    parser.add_argument('--deny',action='append',required=True)
    parser.add_argument('--login',action='store_true')
    args=parser.parse_args()
    if os.getuid()!=39200065:
        raise PermissionError('Expected workload credentials')
    for name in args.deny:
        if os.access(name, os.R_OK):
            raise PermissionError(f'Workload can read {name}')
    import numpy, xarray, netCDF4, gr4j
    if args.login:
        cg = next(line.removeprefix('0::') for line in Path('/proc/self/cgroup').read_text().splitlines() if line.startswith('0::'))
        group=Path('/sys/fs/cgroup')/cg.lstrip('/')
        ancestors=(group,*group.parents)
        caps=[]
        for ancestor in ancestors:
            if ancestor.name!='user-39200065.slice':
                continue
            quota,period=(ancestor/'cpu.max').read_text().split()
            caps.append(quota!='max' and int(quota)==2*int(period) and
                        (ancestor/'memory.max').read_text().strip()==str(4*1024**3))
        if not any(caps):
            raise ValueError('Actual login executor is outside the capped user slice or its cgroup is unverifiable')
    with tempfile.TemporaryDirectory(dir=args.project) as d:
        subprocess.run([sys.executable,'-Im','venv',d],check=True)
        py=str(Path(d)/'bin/python')
        subprocess.run([py,'-Im','ensurepip','--upgrade'],check=True)
        subprocess.run([py,'-Im','pip','install','--no-index','pip'],check=True)
    print(json.dumps(dict(uid=os.getuid(),modules=[numpy.__version__,xarray.__version__,netCDF4.__version__,gr4j.__file__],
                          namespace=os.readlink('/proc/self/ns/mnt'),blocked=args.deny,venv=True)))


if __name__=='__main__':
    main()
