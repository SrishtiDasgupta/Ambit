"""Score operator truth and masked predictions; fail an incomplete window before publication."""
from suite import verdict

def score_window(rows, truth, exports):
    results=[]
    for row in rows:
        key=row['pattern']+'/'+row['unit']
        fact=truth.get(key)
        if not fact or 'value' not in fact or not fact.get('refs'):
            raise ValueError('missing actor acknowledgement for '+key)
        for view in row['views']:
            if key not in exports.get(view,{}):
                raise ValueError('missing export for '+view+' '+key)
            pred=exports[view][key]
            if pred is not None and ('value' not in pred or not pred.get('refs')):
                raise ValueError('unsupported prediction for '+key)
            results.append(dict(unit=key,view=view,verdict=verdict(fact,pred),
                                expected=fact['value'],reported=pred,truth_refs=fact['refs']))
    return results
