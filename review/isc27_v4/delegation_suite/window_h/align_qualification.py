"""Recompute both existing arms; publish derived products only under a new root."""
import json
from pathlib import Path
import sys
from replay_comments import inspect, read
from run import HERE, adjudicate, derive, parity_rows, predictions, write
from common_report import common_scores,shared_checks,marginal_exports


def align(dest):
    dest.mkdir()
    comparison={}
    for name in ('untagged','tagged'):
        sub=HERE/'results/qualification'/name
        raw,out,plan,pins,sched=inspect(sub)
        folder=dest/name
        folder.mkdir()
        marginal_exports(sub,raw,folder)
        sources=shared_checks(raw,out,sub,plan)
        answers=predictions(sub,raw,plan['workdir'])
        truth,refs,outcomes=derive(out,plan,read(raw/'operator-plan.json')['seed_a'])
        matrix=adjudicate(answers,truth,outcomes)
        exports,verdicts=common_scores(matrix,truth,refs)
        current=parity_rows(matrix,plan['calls'])
        previous=parity_rows(read(sub/'matrix.json'),plan['calls'])
        if previous!=current:raise ValueError(('changed H answers',name))
        comparison[name]=dict(rows=current,scheduling=sched)
        for file,value in [('source-index',sources),('exports',exports),('verdicts',verdicts)]:
            write(folder/(file+'.json'),value)
    if comparison['untagged']!=comparison['tagged']:
        raise ValueError('H parity mismatch')
    write(dest/'comparison.json',dict(arms=2,comparisons_per_arm=len(current),changed=0,parity=True))

if __name__=='__main__':align(Path(sys.argv[1]))
