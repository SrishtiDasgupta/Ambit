import json
from pathlib import Path
import pytest
from suite import scope
from report_block import score_window


def test_scope_is_frozen_for_every_scheduled_cell():
    rows = scope()
    assert rows == json.loads(Path(__file__).with_name('frozen-scope.json').read_bytes())
    for row in rows:
        assert set(row['applicability']) == set(row['views'])


def test_by_design_and_missing_evidence_are_distinct():
    rows = {r['pattern']: r for r in scope()}
    for pattern, view, expected in [('forged_receipt','V5-env','not applicable'),
                                    ('env_i','V5-env','unknown')]:
        row = dict(rows[pattern], views=[view])
        key = pattern+'/'+row['unit']
        app = row['applicability'][view]
        export = ({'not_applicable':app['reason']} if expected == 'not applicable' else
                  {'unknown_cause':'no eligible environment tag','refs':['env.jsonl']})
        scored, = score_window([row],{key:{'value':False,'refs':['ledger:2']}},{view:{key:export}})
        assert scored['verdict'] == expected
        assert scored['eligible'] == (expected == 'unknown')
        with pytest.raises(ValueError,match='missing export'):
            score_window([row],{key:{'value':False,'refs':['ledger:2']}},{})
        if expected == 'unknown':
            with pytest.raises(ValueError):
                score_window([row],{key:{'value':False,'refs':['ledger:2']}},
                             {view:{key:{'not_applicable':'no token'}}})


def test_totals_reconcile_scope_and_evidence():
    from report_block import totals
    rows = [dict(view='V4', verdict=v) for v in ('correct','wrong','unknown','not applicable')]
    result = totals(rows)['V4']
    assert result == {'correct':1,'wrong':1,'unknown':1,'not applicable':1,'eligible':3}


def test_comment_only_limitation_preserves_combined_step_answer():
    from view_adapter import combine_with_v4
    partial = {'not_applicable':'allocation comment has no step launcher identity'}
    for baseline in ({'value':'A','refs':['scontrol']},
                     {'unknown_cause':'no step-specific launcher-to-call link','refs':['V4']}):
        assert combine_with_v4(baseline,partial) == baseline
