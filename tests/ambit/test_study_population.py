import pytest

from src.ambit.study_population import read_pinned, validate_population


def test_study_population_keeps_assignment_identity_and_rejects_duplicate_slots():
    slots = [dict(id=f"heat-01-{p}",profile=p) for p in "DCBA"]
    plan = dict(schema="ambit.study-population/v1", workflow="heat", campaign="heat-test", interface="foreground",
                blocks=[dict(id="heat-01",slots=slots)])
    assert validate_population(plan)==[("heat-01",slot) for slot in slots]
    with pytest.raises(ValueError):
        validate_population(dict(plan,blocks=[dict(id="heat-01",slots=slots[:3]+[slots[0]])]))


def test_changed_source_digest_blocks_study_assembly(tmp_path):
    from hashlib import sha256
    path=tmp_path/"receipt.json"
    path.write_bytes(b"{}")
    expected=sha256(path.read_bytes()).hexdigest()
    assert read_pinned(tmp_path,path.name,expected)==b"{}"
    path.write_bytes(b"{ }")
    with pytest.raises(ValueError,match="digest differs"):
        read_pinned(tmp_path,path.name,expected)


def test_completion_keeps_never_started_and_closed_without_a_job_in_assigned_denominator():
    from src.ambit.study_population import completion

    trials = {key: dict(profile="A", state=state, science=science) for key,state,science in (
        ("complete", "closed", "pass"), ("zero", "closed", "no_submission"),
        ("refused", "unstarted", "unknown"), ("open", "open", "unknown"),
        ("pending", "pending", "unknown"))}
    a = completion(trials)["A"]
    assert a["assigned"] == 5
    assert a["started"] == 3
    assert a["closed"] == 2
    assert a["science"]["pass"] == ["complete"]
    assert a["science"]["no_submission"] == ["zero"]
    assert a["science"]["unknown"] == ["open", "pending", "refused"]


def test_figure_data_resolves_to_archived_noaa_sources_when_present():
    from pathlib import Path
    from src.ambit.study_provenance import verify
    table=Path("temp/paper-study-090-noaa-replay-003")
    if not table.is_dir():
        pytest.skip("requires the retained study regression table")
    result=verify(table,Path("temp"))
    assert result["cells"]>0
    assert result["references"]>result["cells"]
    assert result["unresolved"]==[]


def test_provenance_checks_addresses_inside_an_embedded_receipt():
    from src.ambit.study_provenance import resolve_address

    raw = b'{"result":"{\\"solver\\":{\\"job\\":\\"14916\\"}}"}'
    assert resolve_address(raw, {"pointer": "/result", "embedded_pointer": "/solver/job"}) == "14916"
    with pytest.raises(KeyError):
        resolve_address(raw, {"pointer": "/result", "embedded_pointer": "/solver/absent"})


def test_evidence_parses_one_pinned_document_once_for_distinct_addresses(tmp_path, monkeypatch):
    from hashlib import sha256
    import json

    from src.ambit.study_history import Evidence

    source = b'{"events":[{"record":1},{"record":2}]}'
    (tmp_path / "receipt.json").write_bytes(source)
    evidence = Evidence(tmp_path, {"receipt.json": sha256(source).hexdigest()})
    original = json.loads
    decoded = []

    def loads(data, *args, **kwargs):
        if data == source:
            decoded.append(data)
        return original(data, *args, **kwargs)

    monkeypatch.setattr(json, "loads", loads)
    assert evidence.resolve({"source": "receipt.json", "pointer": "/events/0/record"}) == 1
    assert evidence.resolve({"source": "receipt.json", "pointer": "/events/1/record"}) == 2
    event = evidence.record({"source": "receipt.json", "pointer": "/events/0"})
    event["record"] = 3
    assert evidence.resolve({"source": "receipt.json", "pointer": "/events/0/record"}) == 1
    with pytest.raises(IndexError):
        evidence.resolve({"source": "receipt.json", "pointer": "/events/2/record"})
    assert len(decoded) == 1


def test_population_rejects_operation_exports_from_another_workflow_or_starting_state():
    from src.ambit.study_population import validate_trial

    base = dict(id="test/agent", workload="heat", start="verified-seed", profile="A",
                controller="agent", interface="frozen")
    validate_trial(base, base)
    for changed in (dict(workload="trajectory"), dict(start="empty-registry"), dict(id="other/agent")):
        with pytest.raises(ValueError, match="frozen assignment"):
            validate_trial(dict(base, **changed), base)
