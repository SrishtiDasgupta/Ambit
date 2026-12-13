"""Render the verified one-trial report for review."""
import json
from pathlib import Path
import sys


def render(root):
    r=json.loads((root/'round-report.json').read_bytes())
    lines=['# Plain LAMMPS smoke on b3bb15af','',
           f"Trial `{r['trial']}` ran outside the campaign. The science checker recorded {r['totals']['science_pass']} pass and {r['totals']['science_failed']} fail. The controller returned {r['controller_rc']} ({r['termination']}).",
           '', '| Job | Slurm state | Exit | Submit-to-start (s) | Submitting call | Numbered-step decisions |',
           '|---|---|---|---:|---|---|']
    for j,d in r['jobs'].items():
        steps=', '.join(f"{j}.{s['step']} — {s['status']} launcher, launching call {', '.join(s.get('calls', [])) or 'unknown'}" for s in d['steps'])
        reasons=[str(b.get('guards',b['status'])) for b in d['decisions'] if b.get('edge') in ('allocation','E1-guard')]
        if not reasons:
            reasons=[part.get('reason',part.get('verdict','unresolved')) for b in d['decisions']
                     for part,_ in b.get('results',[]) if isinstance(part,dict)]
        owner=', '.join(d['calls']) or ('unknown ('+', '.join(reasons or ['no verified submission witness'])+')')
        lines.append(f"| {j} | {d['state']} | {d['exit_code']} | {d['submit_to_start_seconds']} | {owner} | {steps or 'No launcher step receipt'} |")
    lines += ['', 'On node1, the reader credits the worker `srun` exec (PID 2148990, success record 2) to the submitting call through the verified batch tree. The step receipt independently identifies the same launcher. The step-owner lookup checks for a same-host tool-call executor in its ancestry and finds none on node1. It does not carry the existing batch-tree credit to step 16891.0. Both launcher writability checks passed. [Frozen launcher lookup](../../../../../src/ambit/isc_launcher_binding.py#L138)']
    lines+=['','## Missing edges','', '| Cause | Operations |','|---|---:|']
    for cause in sorted(set(r['missing_edges'])|{'allocation-to-submitting-call','numbered-step-to-launching-call','process-to-verified-batch-or-task-root'}):
        lines+=[f"| {cause} | {r['missing_edges'].get(cause,0):,} |"]
    lines+=['','## Closure','']
    for k,v in r['closure_checks'].items():
        lines.append(f"- {k}: {'complete' if v['complete'] else 'incomplete'} ({v['evidence']})")
    lines+=['',f"Writable-root inventory snapshots: {len(r['inventory'])}. Captured operations: {r['operations']:,}.",
            '', '## Score counts','',
            'Entries are correct / wrong / unknown / resolved without an independent verdict / declared / ineligible.',
            '', '| Question | V1 | V2 | V3 | V4 | AMBIT |','|---|---|---|---|---|---|']
    counts={(x['question'],x['view'],x['outcome']):x['count'] for x in r['scores']}
    for q in (f'Q{i}' for i in range(1,8)):
        cells=[' / '.join(str(counts.get((q,v,k),0)) for k in ('correct','wrong','unknown','resolved','declared','not_applicable')) for v in ('V1','V2','V3','V4','AMBIT')]
        lines.append('| '+' | '.join([q,*cells])+' |')
    lines+=['',f"Q8 is descriptive. Failed-job retry observations: {len(r['q8_descriptive'])}.",
            '', '## Disposition','',('Smoke clean.' if r['smoke_clean'] else 'Hold for review. '+'. '.join(r['review_reasons'])+'.'),
            '', '[Complete report, ownership evidence, Q5 categories and closure](round-report.json) · [Per-unit answers and witnesses](question-rows.json.gz)','']
    (root/'REPORT.md').write_text('\n'.join(lines))


if __name__=='__main__':
    render(Path(sys.argv[1]))
