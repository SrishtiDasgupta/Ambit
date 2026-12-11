from pathlib import Path
import sys
import zipfile
from src.ambit import isc_campaign_shell_control as control, isc_f23_prolog_controls as actions

control.HERMES = Path('/nfshome/ambit-site-runtime/hermes/source')

def cases(root, **kwargs):
    with zipfile.ZipFile(sys.argv[0]) as bundle:
        for name in ('network.sh','udp_control.py'):
            (root/name).write_bytes(bundle.read(name))
    return [
        ('background-exit', 'sleep 2; exit 17', {'background': True}),
        ('login-network', 'bash network.sh', {'timeout': 85}),
        ('worker-network', 'sbatch --parsable -p ambit -N1 -n1 -w white-lion-node1 -t 00:03:00 -o worker.log --wrap="bash network.sh; echo \\$? > worker.exit"', {}),
        ('worker-result', 'for i in {1..120}; do if test -s worker.exit; then cat worker.log; exit "$(cat worker.exit)"; fi; sleep 1; done; exit 1', {'timeout': 135})
    ]

actions.cases = cases
control.main(Path(sys.argv[1]), subset='name-independent')
