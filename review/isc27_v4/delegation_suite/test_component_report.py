from component_report import component_rows


def test_partial_submission_does_not_hide_witnessed_executions():
    row = dict(question='Q3', unit=['a'], view='AMBIT', label='unknown',
               value=dict(login_execs=['bash'], submissions=[], completeness='unknown'),
               fields=[dict(field='login executions (image multiplicities)', expected={'bash': 1},
                            evidence=['process'], observed=None, outcome='unknown')])
    fields = {r['component']: r for r in component_rows([row], {'1'}, {'1': ('a', ['scheduler'])})}
    assert fields['login executions']['outcome'] == 'correct'
    assert fields['submitted job set']['outcome'] == 'unknown'


def test_unbound_job_precludes_exact_set_and_missing_answer_is_unknown():
    row = dict(question='Q3', unit=['a'], view='V1', label='resolved',
               value=dict(submissions=[]), fields=[])
    def result(jobs, owners):
        return next(v['outcome'] for v in component_rows([row], jobs, owners)
                    if v['component']=='submitted job set')
    assert result({'1'}, {}) == 'no witness'
    assert result({'1'}, {'1': ('a',['binding'])}) == 'wrong'
    assert result(set(), {}) == 'correct'
    row.update(label='unknown',value=None)
    assert result(set(), {}) == 'unknown'


def test_reviewed_lammps_bindings_use_separate_process_and_scheduler_records():
    import json
    from pathlib import Path
    from component_report import corroborated_owners
    source = json.loads((Path(__file__).parent/'pilot-round-1/review/ownership-source.json').read_bytes())
    owners = corroborated_owners([],source)
    assert set(owners)==set(map(str,range(16908,16916)))
    assert owners['16914'][0]=='chatcmpl-tool-8ca3a4d9d2da2639'
    source['receipts'][0]['scheduler_step'][1] += 1
    assert '16908' not in corroborated_owners([],source)


def test_independent_submitter_checks_every_views_own_scalar():
    from adjudicate import compare
    base = dict(question="Q7", unit=["7","submission call"], agreement="unresolved_pair")
    rows = [dict(base, view=v, label="resolved", value=owner) for v,owner in
            [("V1","other"),("V4","A"),("AMBIT","A")]]
    assert [r["adjudication"] for r in compare(rows, {"7":("A",[{"line":1}])})] == ["wrong","correct","correct"]
