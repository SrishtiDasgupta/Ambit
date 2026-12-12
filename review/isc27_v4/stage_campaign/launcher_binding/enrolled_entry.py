"""Fixed qualification through the enrolled Hermes runtime and real terminal tool."""
from functools import partial
import os
from pathlib import Path
import socket
from src.ambit import isc_campaign_shell_control as control, isc_f23_prolog_controls as actions
from src.ambit.isc_campaign_call_witness import BoundarySender, FD_ENV
from src.ambit.isc_campaign_shell_receipts import ShellReceipts

def cases(root, **kwargs):
    shared = Path('/nfshome/user_srishti')/root.name
    for name in ('direct-first', 'allocator-first'):
        (shared/name).write_text(name)
    opts = '-p ambit -N1 -n1 -t 3'
    client = 'SLURM_CONF=/opt/ambit/launcher-receipt-q1/slurm.conf'
    if root.name.endswith(('uid05','uid06')):
        import textwrap
        helper=shared/'pair.py'
        helper.write_text(textwrap.dedent("""\
            import os, subprocess
            env=dict(os.environ, SLURM_CONF='/opt/ambit/launcher-receipt-q1/slurm.conf')
            tasks=[subprocess.Popen(['srun','-p','ambit','-N1','-n1','-t','3','--chdir=/tmp','-w',
                                     'white-lion-node'+str(n),'/bin/sleep','3'],env=env) for n in (2,3)]
            codes=[p.wait() for p in tasks]
            print(codes)
            raise SystemExit(any(codes))
            """))
        return [
            ('alloc-A', f"""{client} salloc {opts} -w white-lion-node1 /bin/sh -c 'echo "$SLURM_JOB_ID" > allocation.id; for i in $(seq 1 90); do test ! -f external.done || exit 0; sleep 1; done; exit 1' > alloc.log 2>&1""", {'background':True}),
            ('step-B', f'for i in {{1..100}}; do test ! -s allocation.id || break; sleep 1; done; {client} srun --jobid="$(cat allocation.id)" -n1 --chdir=/tmp /bin/hostname; rc=$?; touch external.done; exit "$rc"', {'timeout':160}),
            ('same-session', f'/usr/bin/python3 -I -B {helper}', {'timeout':170}),
            ('missing-receipt', f'srun {opts} -w white-lion-node4 /bin/true', {'timeout':160}),
        ]
    return [
        ('direct', f"{client} srun {opts} -w white-lion-node1 /bin/cat {shared}/direct-first > direct.log && touch direct-done", {'background':True}),
        ('allocator', f"{client} salloc {opts} -w white-lion-node2 srun -n1 /bin/cat {shared}/allocator-first > allocator.log", {'timeout':170}),
        ('collect', 'for i in {1..100}; do test ! -f direct-done || break; sleep 1; done; test -f direct-done && cat direct.log allocator.log', {'timeout':120}),
        ('batch', f'''sbatch --wait {opts} -w white-lion-node3 --wrap="sbatch --wait {opts} -w white-lion-node4 --wrap=/bin/true"''', {'timeout':220}),
    ]

def main(launch):
    control.HERMES = Path('/nfshome/ambit-site-runtime/hermes/source')
    actions.cases = cases
    sock=socket.socket(fileno=int(os.environ.pop(FD_ENV)))
    sender=BoundarySender(sock)
    control.ShellReceipts=partial(ShellReceipts, boundary_sender=sender)
    try:
        control.main(Path('/nfshome/user_srishti')/launch.name, subset='name-independent')
    finally:
        sender.finish()
