"""Paired on-minus-off costs in microseconds per timed open."""
import json
from pathlib import Path
from statistics import median
from report import recorder_cost

ROOT = Path(__file__).resolve().parent/'results'


def estimate(values):
    seq = sorted(values)
    # Symmetric distribution-free interval, using ranks 2 and n-1 only for n=10.
    return dict(pairs=len(seq), median=median(seq) if seq else None,
                interval=[seq[1], seq[-2]] if len(seq)==10 else
                         [seq[0], seq[-1]] if len(seq)>=6 else None)


def comparison():
    out = {}
    for workload in ('opens','local_opens'):
        wall, cpu, missing, recorder = [], [], [], []
        for folder in sorted((ROOT/workload).glob('pair-*')):
            if not all((folder/(mode+'.json')).exists() for mode in ('on','off')):
                continue
            on, off = [json.loads((folder/(mode+'.json')).read_bytes()) for mode in ('on','off')]
            if any(r['workload']!=workload or r['timed_opens']!=1_000_000 for r in (on,off)) or on['host']!=off['host']:
                raise ValueError(f'incompatible pair {folder}')
            recorder.append(recorder_cost(on))
            wall.append((on['wall_ns']-off['wall_ns'])/1e9)
            try:
                a,b = [r['cpu']['cgroup_cpu_seconds'][r['cpu']['start']['workload_cgroup']] for r in (on,off)]
                cpu.append(a-b)
            except KeyError:
                missing.append(folder.name)
        out[workload] = dict(wall_us_per_open=estimate(wall), job_cpu_us_per_open=estimate(cpu),
                             missing_job_cpu=missing, recorder_cpu_per_event=recorder)
    return out


if __name__ == '__main__':
    print(json.dumps(comparison(),indent=2))
