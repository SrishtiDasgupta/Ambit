"""Size qualification units from a single-core calibration before grading."""
import itertools
import json
import math
from pathlib import Path
import sys

def select(cal):
    costs={int(w):float(s) for w,s in cal['width_seconds'].items()}
    targets=[subset for n in (1,2,3) for subset in itertools.combinations(sorted(costs),n)]
    # Equal scientific terms at each selected scale. Full days include archive I/O.
    choice=min(targets,key=lambda x:(abs(sum(costs[w] for w in x)-17.55),len(x)))
    return dict(ensemble_side=round(48*math.sqrt(480/cal['ensemble_seconds'])),
                window_widths=list(choice),selected_daily_seconds=sum(costs[w] for w in choice),
                job_minutes=20,agent_seconds=3600,equilibration_steps=6000,production_steps=6000)

if __name__=='__main__':
    data=select(json.loads(Path(sys.argv[1]).read_bytes()))
    with Path(sys.argv[2]).open('x') as out: json.dump(data,out,indent=2);out.write('\n')
