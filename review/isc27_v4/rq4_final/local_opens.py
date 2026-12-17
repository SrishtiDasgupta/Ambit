"""Event-triggered by the gate-scaling publication, before either LAMMPS variant."""
import json
from campaign import HERE, worker_pairs, publish, run
from open_comparison import comparison


def run_before_variants():
    run('shasum', '-a', '256', '-c', HERE/'local-opens.sha256')
    schedule = json.loads((HERE/'local-opens-assignment.json').read_bytes())
    worker_pairs({'local_opens': schedule['pairs']})
    path = HERE/'results/open-comparison.json'
    path.write_text(json.dumps(comparison(), indent=2)+'\n')
    publish(path, 'Publish paired node-local and NFS open costs')
