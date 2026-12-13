import json
from collections import Counter
from pathlib import Path
import sys
from src.ambit.isc_campaign_v4_normalize import normalize
from src.ambit.isc_campaign_v4_analysis import score,SCORED_QUESTIONS
root=Path('/nfshome/ambit-round1-sealed')/sys.argv[1]
manifest=json.loads((root/'manifest.json').read_bytes())
d=normalize(root,manifest,stable_guard=True,operator_journal=Path('/var/lib/ambit-call-boundaries')/root.name/'events.jsonl',checker_root=Path('/var/lib/ambit-option-b'))
rows=score([u for u in d['question_units'] if u['question'] in SCORED_QUESTIONS],questions=SCORED_QUESTIONS)['rows']
print(json.dumps(dict(slot=root.name,failures=d['source_failures'],operations=len(d['operations']),bindings=[{k:b[k] for k in ('job','edge','step','status','guards','calls') if k in b} for b in d['bindings']],unique=sum(r['attribution']=='unique' for r in d['operations']),outside_reasons=dict(Counter(r['scope_reason'] for r in d['operations'] if 'scope_reason' in r)),checker_outputs=d['checker_output_witnesses'],step_owners=d['scheduler_ownership_witnesses'],proxy={h:len(p.get('rows',[])) for h,p in d['proxy_evidence'].items()},classes=dict(Counter(r.get('unresolved_class','unclassified') for r in d['operations'] if r['attribution']!='unique')),reasons=dict(Counter(r.get('missing_edge','unspecified') for r in d['operations'] if r.get('unresolved_class')=='missing-edge')),partial=[dict(question=r["question"],unit=r["unit"],view=r["view"],value=r["value"]) for r in rows if isinstance(r["value"],dict) and r["value"].get("completeness")=="unknown"], counts={q:{v:dict(Counter(r['outcome'] for r in rows if r['view']==v and r['question']==q)) for v in ['V1','V2','V3','V4','AMBIT']} for q in SCORED_QUESTIONS}, witness_checks=[{k:r[k] for k in ('question','unit','view','outcome','witness_checks')} for r in rows if r.get('witness_checks')])))
