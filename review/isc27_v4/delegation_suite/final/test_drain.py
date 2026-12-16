from collections import defaultdict
from pathlib import Path
import subprocess
from fixtures import cases, closing_action


def test_last_action_waits_for_account_queue_and_preserves_output():
    for window in 'ABCDE':
        script = cases(window,Path('/project'),defaultdict(lambda:'C'),Path('/etc/slurm/slurm.conf'))
        assert 'squeue' in script[-1][1]
    command = closing_action("printf '17201\\n'")
    completed = subprocess.run(['bash','-c','squeue() { return 0; }; '+command],stdout=subprocess.PIPE,text=True)
    assert completed.returncode == 0 and completed.stdout == '17201\n'


def test_failed_accounting_query_stops():
    command = closing_action('true')
    assert subprocess.run(['bash','-c','squeue() { return 1; }; '+command]).returncode != 0
