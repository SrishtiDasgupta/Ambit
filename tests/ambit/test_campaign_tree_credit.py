from src.ambit.isc_campaign_v4_analysis import credit


def test_job_tree_requires_both_process_witness_and_unique_binding():
    calls = {"a": {}, "b": {}}
    op = dict(job="42", step="0", initial_step=True, tree=None)
    assert credit(op, calls, {"42": ["a"]}) == (None, "unresolved")
    assert credit(dict(job=None,capture_job="42",executor_calls=["a"]), calls, {}) == (None,"unresolved")
    op.update(step=None, initial_step=False, tree={"step":"batch","evidence":[{"ordinal":2}]})
    assert credit(op, calls, {"42": ["a"]}) == ("a", "unique")
    assert credit(op, calls, {"42": []}) == (None, "unresolved")
    assert credit(op, calls, {"42": ["a","b"]}) == (None, "ambiguous")


def test_path_projection_compares_only_the_witnessed_path():
    from src.ambit.isc_campaign_v4_analysis import score
    unit = dict(question="Q1", unit=["42","forcing"], eligible=True, truth=None, views={
        "V4": dict(value={"paths":["/shared/forcing"]}, label="resolved", evidence=[{"line":1}]),
        "AMBIT": dict(value={"objects":[{"path":"/shared/forcing","object_id":[9,7,0,1,77]}]},
                      label="resolved", evidence=[{"ordinal":2}])})
    row = next(r for r in score([unit])["rows"] if r["view"]=="V4")
    assert (row["agreement"],row["agreement_scope"]) == ("agree","observed paths")
