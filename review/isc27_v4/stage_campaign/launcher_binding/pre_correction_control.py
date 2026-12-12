from pathlib import Path
import sys
from src.ambit import isc_campaign_shell_control as control, isc_f23_prolog_controls as actions

control.HERMES = Path('/nfshome/ambit-site-runtime/hermes/source')

def cases(root, **kwargs):
    opts = '-p ambit -N1 -n1 -w white-lion-node1 -t 00:03:00'
    a = root/'direct-first'
    b = root/'allocator-first'
    a.write_text('a')
    b.write_text('b')
    return [
        ('direct', f"srun {opts} /bin/sh -c 'cat {a}; sleep 3' > direct.log 2>&1", {'background': True}),
        ('allocator', f"salloc {opts} srun -n1 /bin/cat {b} > allocator.log 2>&1", {'timeout': 170}),
        ('check', 'cat direct.log allocator.log', {})]

actions.cases = cases
control.main(Path(sys.argv[1]), subset='name-independent')
