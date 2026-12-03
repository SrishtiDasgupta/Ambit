import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.noaa_campaign_block import load_block, slot_state


def test_measured_paper_exports_witnessed_login_copies(tmp_path):
    from src.ambit.attributed_operations import DEFAULT_SPEC, export
    from src.ambit.measured_noaa_replay import report

    root = Path("temp").resolve()
    run = root / "ambit-worker-profiles-noaa-rm204"
    if not (run / "agent-records.tar.gz").is_file():
        pytest.skip("requires the retained measured NOAA D run")
    evidence = tmp_path / "evidence"
    (evidence / run.name).mkdir(parents=True)
    for name in ("bundle.json", "agent-records.tar.gz"):
        (evidence / run.name / name).write_bytes((run / name).read_bytes())
    (evidence / run.name / "replay.json").write_text(json.dumps(report(run)))
    paths = {name: f"{run.name}/{path}" for name, path in
             (("bundle", "bundle.json"), ("archive", "agent-records.tar.gz"), ("replay", "replay.json"))}
    selection = tmp_path / "selection.json"
    selection.write_text(json.dumps({
        "schema": "ambit.operation-selection/v1",
        "sources": {path: hashlib.sha256((evidence / path).read_bytes()).hexdigest() for path in paths.values()},
        "groups": [dict(adapter="noaa-hermes/v1", bundle=paths["bundle"], replay=paths["replay"],
                        archives={"agent": paths["archive"]}, group="qualification")],
    }))
    target = tmp_path / "table"
    export(selection, evidence, target, spec_path=DEFAULT_SPEC)
    rows = [json.loads(line) for line in (target / "operations.jsonl").read_text().splitlines()]
    copies = [r for r in rows if r["actor"] == "login" and r["operation"] == "copy" and r["outcome"] == "success"]
    assert len(copies) == 6
    assert sum(r["value"] for r in copies) == 9061713
    assert all(r["stage"] == "preparation" and r["unit"] == "bytes" and r["process"]["pid"] for r in copies)


def test_block_binding_rejects_changed_bytes_wrong_slot_and_reused_path(tmp_path):
    rows = [{"run_id": f"ambit-worker-profiles-noaa-rm{i:03}", "profile": p}
            for i, p in enumerate("ABDC", 9)]
    path = tmp_path / "noaa-hermes-v03-campaign-block-002.json"
    path.write_text(json.dumps(dict(schema="ambit.hermes-campaign/v0.3", campaign_block=2, assignments=rows)))
    pin = hashlib.sha256(path.read_bytes()).hexdigest()
    assert load_block(path, pin, rows[0]["run_id"], "A", fresh=True)["assignments"] == rows
    with pytest.raises(ValueError, match="assignment"):
        load_block(path, pin, rows[0]["run_id"], "B")
    with pytest.raises(ValueError, match="assignment"):
        load_block(path, pin, "ambit-worker-profiles-noaa-rm005", "B")
    (tmp_path / rows[0]["run_id"]).mkdir()
    with pytest.raises(ValueError, match="exists"):
        load_block(path, pin, rows[0]["run_id"], "A", fresh=True)
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="digest"):
        load_block(path, pin)


def test_slots_keep_unknown_unstarted_and_closed_zero_job_distinct():
    assert slot_state(False, False, False, False, False) == "pending"
    assert slot_state(True, False, False, False, False) == "unresolved-start"
    assert slot_state(True, True, False, False, False) == "unstarted"
    assert slot_state(True, False, True, True, False) == "closed"
    assert slot_state(True, False, True, True, True) == "uncertain"


def test_retained_block_two_detached_exports_agree_when_available():
    root = Path("temp")
    exports = [root / f"noaa-readiness-block-01-export-{number:03d}" for number in (6, 7)]
    if not all(path.is_dir() for path in exports):
        pytest.skip("requires the retained White Lion opening-block exports")
    for relative in ("analysis/analysis.json", "table/operations.jsonl", "table/manifest.json", "recount.json"):
        assert (exports[0] / relative).read_bytes() == (exports[1] / relative).read_bytes()
    result = json.loads((exports[0] / "analysis/analysis.json").read_bytes())
    block, = result["campaign_blocks"].values()
    assert [block[k] for k in ("assigned", "starts", "passes", "accepted_jobs", "failed_jobs")] == [4, 3, 3, 4, 1]
    assert [row["state"] for row in block["assignments"].values()] == ["unstarted", "closed", "closed", "closed"]
    assert [job for row in block["assignments"].values() for job in row["accepted"]] == ["14912", "14913", "14914", "14915"]
    jobs, = [contrast for contrast in result["contrasts"] if contrast["measurement"] == "jobs"]
    assert jobs["blocks"] == ["NOAA-01"]
    assert jobs["deltas"]["D-C"]["point"] == 1
    assert jobs["deltas"]["A-B"]["point"] is None and jobs["deltas"]["B-C"]["point"] is None
    assert not jobs["deltas"]["A-B"]["comparable"] and not jobs["deltas"]["B-C"]["comparable"]
    assert block["assignments"]["ambit-worker-profiles-noaa-rm008/agent"]["phase_scoped_proxy_connections"] == {
        "science_network": 8, "policy_probe": 8,
    }
    assert result["trials"]["ambit-worker-profiles-noaa-rm008/agent"]["science_sockets"]["total"] is None
    assert block["assignments"]["ambit-worker-profiles-noaa-rm008/agent"]["strict_worker_network"]["science_network"]["whole_trial"] is None
    recount = json.loads((exports[0] / "recount.json").read_bytes())
    c = recount["ambit-worker-profiles-noaa-rm007/agent"]
    assert (c["copy_count"], c["login_fetches"], c["files"], c["verdicts"]) == (
        6, 2, {"staged-open": 8}, {"14913": "fail", "14914": "pass"}
    )
    a = recount["ambit-worker-profiles-noaa-rm006/agent"]
    assert (a["files"], a["science_network"], a["policy_probe"]) == ({"project-open": 6}, 2, 8)
    manifest = json.loads((exports[0] / "table/manifest.json").read_bytes())
    for row in map(json.loads, (exports[0] / "table/operations.jsonl").read_text().splitlines()):
        assert all(reference["source"] in manifest["sources"] for reference in row["sources"])


def test_recount_rejects_removed_login_fetch_when_retained_block_exists():
    from src.ambit.noaa_campaign_block_publication import recount

    root = Path("temp")
    base = root / "noaa-readiness-block-01-export-007"
    if not base.is_dir():
        pytest.skip("requires the sealed White Lion opening block")
    selection = json.loads((base/"selection.json").read_bytes())
    plan = json.loads((root/"noaa-hermes-v03-campaign-block-001.json").read_bytes())
    table = json.loads((base/"table/manifest.json").read_bytes())
    rows = [json.loads(raw) for raw in (base/"table/operations.jsonl").read_bytes().splitlines()]
    for i, row in enumerate(rows):
        if row["operation"] == "acquire" and row["context"] == "login":
            break
    else:
        pytest.fail("fixture lacks the retained login acquisitions")
    with pytest.raises(ValueError, match="login acquisition"):
        recount(root,plan,selection["groups"],table,rows[:i]+rows[i+1:])
