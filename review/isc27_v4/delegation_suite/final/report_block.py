"""Score operator truth and masked predictions; fail an incomplete window before publication."""
from suite import verdict
from qualification import check_cause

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
            capability = row['applicability'][view]
            if not capability['applicable']:
                if pred != {'not_applicable': capability['reason']}:
                    raise ValueError(f'{key} {view}: expected frozen not applicable export')
                results.append(dict(unit=key, view=view, verdict='not applicable', eligible=False,
                                    expected=fact['value'], reported=pred, unknown_cause=None,
                                    truth_refs=fact['refs']))
                continue
            if pred is not None and 'not_applicable' in pred:
                raise ValueError(f'{key} {view}: applicable unit cannot be excluded')
            if pred is None:
                raise ValueError('unknown without a stated cause for '+view+' '+key)
            if 'unknown_cause' in pred:
                if 'value' in pred:raise ValueError('prediction is both unknown and answered')
                check_cause(key,view,pred['unknown_cause'],pred.get('refs'))
                answer=None
            else:
                answer=pred
            if view=='AMBIT' and row['pattern'] in ('missing_receipt','pending_srun_cancelled') and answer is not None:
                raise ValueError('expected AMBIT receipt gap for '+key)
            if answer is not None and ('value' not in pred or not pred.get('refs')):
                raise ValueError('unsupported prediction for '+key)
            results.append(dict(unit=key,view=view,eligible=True,verdict=verdict(fact,answer),
                                expected=fact['value'],reported=pred,unknown_cause=pred.get('unknown_cause'),truth_refs=fact['refs']))
    return results


def totals(results: list[dict]) -> dict:
    by_view = {}
    for row in results:
        counts = by_view.setdefault(row['view'], dict.fromkeys(
            ('correct', 'wrong', 'unknown', 'not applicable', 'eligible'), 0))
        counts[row['verdict']] += 1
        counts['eligible'] += row['verdict'] != 'not applicable'
    return by_view
