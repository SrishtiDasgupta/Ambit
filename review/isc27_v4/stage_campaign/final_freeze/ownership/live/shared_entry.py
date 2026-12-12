"""Start two ordinary foreground Slurm clients in one witnessed executor session."""
import shlex
import fixed_guard_control

def cases(root, **kwargs):
    program = """
import os
import subprocess
env = dict(os.environ, SLURM_CONF='/opt/ambit/launcher-receipt-q1/slurm.conf')
children = []
try:
    for node in ('white-lion-node1', 'white-lion-node2'):
        children.append(subprocess.Popen(['/usr/bin/srun','-p','ambit','-N1','-n1','-t','00:03:00','--chdir=/tmp','-w',node,'/bin/sleep','3'],env=env))
finally:
    codes = [p.wait() for p in children]
print('exit codes',codes)
raise SystemExit(int(codes != [0,0]))
"""
    return [('shared-session', '/usr/bin/python3 -I -c '+shlex.quote(program), {'timeout': 180})]

def main(launch):
    fixed_guard_control.cases = cases
    fixed_guard_control.main(launch)
