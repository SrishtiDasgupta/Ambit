"""Write the review index from the validated tables."""
from collections import Counter
import csv
import json
from pathlib import Path
from statistics import NormalDist
from math import sqrt

HERE=Path(__file__).resolve().parent


def rows(name):
    with (HERE/name).open() as f:
        return list(csv.DictReader(f))


def interval(x,n):
    z=NormalDist().inv_cdf(.975)
    p=x/n
    denominator=1+z*z/n
    mid=(p+z*z/(2*n))/denominator
    half=z*sqrt(p*(1-p)/n+z*z/(4*n*n))/denominator
    return f'{max(0,mid-half):.1%}–{min(1,mid+half):.1%}'


def main():
    trials=rows('trials.csv')
    verdicts=rows('review-counts.csv')
    reviewed=[r for r in trials if r['population']=='scheduled']
    assert len(reviewed)==10 and len(trials)==12
    lines=['# Final LAMMPS science and attribution review','',
           'A trial whose capture closure fails is replaced by a new slot of the same population, regardless of outcome. All 12 trials are reported. Slot 12 replaces slot 7. Slot 11 replaces slot 5 in the scheduled comparison. Slot 5 is retained separately because six jobs belonged to an external control under the agent UID. The recorded rule applies regardless of scientific outcome. [Recorded decision](../UID_EXCLUSIVITY.md) · [Deviations](deviations.csv)','',
           '| Workload | Science passes / trials | 95% Wilson interval | Trials with all six closure checks |',
           '|---|---:|---:|---:|']
    for group in ('ordinary','multi-step'):
        selected=[r for r in reviewed if r['workflow']==group]
        x=sum(r['science']=='pass' for r in selected)
        lines.append(f"| {group} | {x}/{len(selected)} | {interval(x,len(selected))} | {sum(r['all_six_closure_checks']=='True' for r in selected)}/{len(selected)} |")
    lines+=['','The intervals describe trial-level proportions for these two workloads. Multiple questions, calls or operations from one trial are dependent observations. Scientific success requires the operator checker. Job exit status and the agent’s final message are reported separately.','',
            '| Slot | Workload | Account jobs | Completed jobs | Science | Checker finding | Attribution |',
            '|---|---|---:|---:|---|---|---|']
    for r in trials:
        n=int(r['slot']); dest=f'h-v4-lammps-{100+n}'
        group=r['workflow']+(' (deviation)' if n in (5,7) else '')
        detail=r['checker_detail'] or 'All required checks passed'
        replay='[Per-view counts]('+dest+'/review-counts.csv)' if n!=7 else 'Unavailable; incomplete login capture'
        lines.append(f"| [{n}]({dest}/science.json) | {group} | {r['account_jobs']} | {r['jobs_completed']} | {r['science']} | {detail} | {replay} |")
    lines+=['','Slot 5 has eight agent jobs and six external jobs. The table shows the full account inventory. Slot 7 retains its science result, all five transport hashes, Slurm evidence and per-node timings. A repeated cancellation interrupted the login capture shutdown, and the original sealed input manifest required by the frozen reader is unavailable. No whole-answer, component, route or transcript counts were imputed for that trial. [Slot 5 audit](../science-review-slots-1-5/slot-5/session-audit/README.md) · [Slot 7 closure](../slot7-shutdown/README.md)','',
            'The ordinary checker ran against each ordinary trial’s operator-held snapshot. The multi-step checker used the frozen layout catalog, verified snapshot file hashes, the retained restart probe where applicable, and the original tolerances. The per-trial science files preserve the original verdict alongside the revised one. For slot 8, all three candidate solver steps ran eight ranks on one node. The same layout reference applies regardless of which attempt supplied the retained output. [Checker rule](../layout-adjudication/RULE.md) · [Verification script](science-review.yml)','',
            '[Replacement decision](../CAPTURE_CLOSURE_REPLACEMENT.md) · [Wrong and unknown component mechanisms](mechanism.csv) · [All 104 previously unwitnessed slot 11 job sets](slot11-no-witness.csv) · [Slot 11 witness diagnosis](WITNESS.md)','',
            '## Attribution and corroboration','',
            'The frozen replay verifies the archive hashes and uses the V4 allocation-message extension decided from slot 11. It includes the requeue, cross-node lineage and empty-execution rules. For slots 1–5, comparison with the prior revision-four export reproduced each retained answer. [Changes from each original closure export](replay-deltas.csv) · [Changed units](replay-changes.csv). The published Q3 login-execution verdicts use **reference reconstruction**. Field-level witnesses and whole-answer judgments have separate counts.','',
            '| View | Whole answers correct | Wrong | Unknown | Whole answer unverified | Other labels |',
            '|---|---:|---:|---:|---:|---:|']
    for view in ('V1','V2','V3','V4','AMBIT'):
        c=Counter()
        for r in verdicts:
            if r['population']=='scheduled' and r['view']==view and r['component']=='whole answer' and r['login_verdict_basis']!='scheduler- and transcript-corroborated reconstruction' and r['question'] in ('Q1','Q3','Q5','Q7'):
                c[r['verdict']]+=int(r['units'])
        keys=('correct','wrong','unknown','whole answer unverified')
        lines.append('| '+view+' | '+' | '.join(str(c[k]) for k in keys)+' | '+(', '.join(f'{k} {v}' for k,v in c.items() if k not in keys) or '0')+' |')
    label='scheduler- and transcript-corroborated reconstruction'
    lines+=['','### Reference block for pending submissions','',
            'Pending allocation ownership uses Slurm, the terminal response, the operator journal and reconstructed login process records. The following judgments depend on those bindings. The whole-answer table above excludes these rows.','',
            '| View | Component | Correct | Wrong | Unknown | Other |','|---|---|---:|---:|---:|---:|']
    groups={}
    for row in verdicts:
        if row['population']=='scheduled' and row['login_verdict_basis']==label:
            groups.setdefault((row['view'],row['component']),Counter())[row['verdict']]+=int(row['units'])
    for (view,component),counts in sorted(groups.items()):
        other=sum(n for k,n in counts.items() if k not in ('correct','wrong','unknown'))
        lines.append(f"| {view} | {component} | {counts['correct']} | {counts['wrong']} | {counts['unknown']} | {other} |")
    lines+=['','[All V4 verdict changes under the slot 11 parser decision](v4-changed-verdicts.csv) · [Collection and frozen replay hashes](collection/frozen-replay.csv)']
    lines+=['','This table uses Q1, Q3, Q5 and Q7 for trials with a replay. Q8 is descriptive. Q2 and Q6 appear in coverage wherever eligible. “Whole answer unverified” means the available witnesses cover only part of the answer or provide no comparable whole answer. [Per-view, per-question and component totals](aggregate-verdicts.csv) · [Per-trial counts](review-counts.csv) · [V4 versus AMBIT agreement](agreement.csv) · [Conflicts and field witnesses](conflicts.csv)','',
            '| Slot | Calls with a V4/AMBIT execution discrepancy | Agreement | Contradiction | No comparable claim |',
            '|---|---:|---:|---:|---:|']
    diff=rows('execution-disagreements.csv')
    for r in trials:
        n=r['slot']
        selected=[x for x in diff if x['slot']==n]
        if n=='7':
            lines.append('| 7 | unavailable | — | — | — |')
            continue
        lines.append('| '+n+' | '+str(len({x['call'] for x in selected}))+' | '+' | '.join(str(sum(int(x[k]) for x in selected)) for k in ('agreement','contradiction','no comparable claim'))+' |')
    lines+=['','Discrepancies count differing execution multiplicities by call and image. The transcript is used solely to corroborate explicit claims. It supplies no process ancestry. [Disagreements](execution-disagreements.csv)','',
            '## Evidence index','',
            '- [Slurm jobs, states and limits](jobs.csv), [queue, gate and task timings](timing.csv), [reservation records](reservation-checks.json), and [archive and NFS sidecar checks](archives.csv), and [rechecked closure records](closure-recheck.json). Empty timing fields mean the endpoint was unavailable or inapplicable.',
            '- [Every numbered step and view](step-inventory.csv) · [Step calls and evidence](step-calls.csv), [route classifications and component witnesses](routes.csv), and [declared-artifact reads and producers](lineage.csv). The lineage witness requires explicit script or submission-command evidence plus strict Slurm ordering. A batch script invoking an external deck leaves its file accesses unverified. Local inode-generation data was unavailable in this release.',
            '- [Q5 operation categories per job](q5.csv) · [Category totals over supplied units](q5-category-summary.csv), [unattributed observations by class and missing edge](unattributed.csv), and [V5 counterfactual bounds](V5-counterfactual.json). No tagging intervention occurred in these trials.',
            '- Each trial folder contains its agent answer, science comparison, scheduler records, timings and archive provenance. Replayed trials also contain question answers, adjudicated fields, per-view components, Q8 descriptions, operation evidence and transcript comparisons. Use the aggregate includes/excludes column labelled `population` when combining data.',
            '- Operator checker jobs are outside the agent window. Slot 11’s local dispatcher exited before its normal packaging stage. Its operator closure was recovered using the original tag, the five exported archives and the frozen post-trial workflow. [Recovered slot 11](h-v4-lammps-111/provenance.json).',
            '','The package is for review. The underlying trial archives were preserved.']
    (HERE/'README.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':
    main()
