"""Generate the review table from the sealed worker and Slurm observations."""
from pathlib import Path
import json

root=Path(__file__).resolve().parent
data=json.loads((root/'qualification.json').read_bytes())['routes']
serial,pool=data['serial'],data['pool']
def duration(seconds):
    m,s=divmod(round(seconds),60)
    return f'{m}:{s:02d}'
rows=['# Frozen LAMMPS and GR4J workloads','',
      'The two workflows retain a 20-minute job limit and a 60-minute agent deadline. GR4J uses 500 midpoint values on each of two independent parameter axes, or 250,000 model trajectories per catchment. Its four catchments have one million trajectories in total.',
      '', '| Single-core catchment | Job | Worker computation (min:sec) |','|---|---:|---:|']
for name,t in serial['timings'].items():
    rows.append(f"| {name} | {t['job']} | {duration(t['seconds'])} |")
pt=pool['timings']['pool']
rows+=['',f"Serial execution on node1 took **{duration(serial['workload_seconds'])}** in the workload and **{duration(serial['elapsed_wall_seconds'])}** from first submission through final exit. Four consecutive single-core jobs allowed us to measure the full duration under the 20-minute ceiling.",
       '',f"Multiprocessing job **{pt['job']}** ran on node2 with all eight allocated cores. Eight pinned Python processes each evaluated half of a catchment grid. The workload and regional aggregation took **{duration(pt['seconds'])}**. Submission through final exit took **{duration(pool['elapsed_wall_seconds'])}**.",
       '', 'Both routes passed all five 366-day output comparisons against the private vectorized reference (absolute tolerance 1e-9 mm/day). The qualifications are excluded from measured trials.',
       '', 'LAMMPS retains its qualified 500,000-atom input, eight ranks, 6,000 equilibration and 6,000 production steps. The science phases took 11:00 each (jobs 16929 and 16931); native restart verification passed in job 16932.',
       '', '[Release lock](release.json) · [GR4J times, CPU affinities, Slurm accounting and hashes](qualification.json) · [Original LAMMPS qualification](../scaled/qualification/attestation.json)']
(root/'README.md').write_text('\n'.join(rows)+'\n')
