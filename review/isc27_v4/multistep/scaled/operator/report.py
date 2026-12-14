"""Publish the exclusion, per-unit timing and single-allocation evidence together."""
import json
from pathlib import Path

HERE=Path(__file__).resolve().parents[1]


def report(data):
    lines=['# Operator qualification of the scaled cohort','',
           '| Workflow | Science job(s) | Measured unit times | Submission through science exit |',
           '|---|---|---|---:|']
    summaries={}
    for row in data['qualification']:
        flow=row['workflow']
        elapsed=row['unit_wall_seconds']
        science={k:v for k,v in elapsed.items() if k!='replay'}
        units=', '.join(f'{name} {duration/60:.2f} min' for name,duration in science.items())
        lines.append(f"| {flow} | {', '.join(row['jobs'])} | {units} | {row['elapsed_seconds']/60:.2f} min |")
        summaries[flow]=dict(science_pass=row['passed'],science_jobs=row['jobs'],unit_wall_seconds=science,
                             sum_unit_seconds=sum(science.values()),actual_wall_seconds=row['elapsed_seconds'],
                             actual_single_allocation=len(row['jobs'])==1)
    replay=data['tasks']['replay']
    lines.extend(['',f"The LAMMPS native verifier ran as job {replay['job']} for {replay['elapsed_seconds']} seconds. "
        'It read the retained checkpoint from a deck passed by basename inside the working directory. The grader job is excluded from the science job count.',
        '', 'The GR4J and NOAA elapsed times are from submission to observed exit in a single allocation, including aggregation. Summed step times are estimates for serial execution of the same operator implementation. '
        'Different scientific implementations can have different runtimes. Agent planning and provider time are absent from these operator measurements.',
        '', 'All qualifications are excluded from the nine measured slots. [Accounting, file hashes and private grading evidence](attestation.json) · [Trial configuration](../operator/configuration.json)'])
    return summaries,'\n'.join(lines)+'\n'


if __name__=='__main__':
    dest=HERE/'qualification'
    summary,text=report(json.loads((dest/'attestation.json').read_bytes()))
    (dest/'timings.json').write_text(json.dumps(summary,indent=2)+'\n')
    (dest/'README.md').write_text(text)
