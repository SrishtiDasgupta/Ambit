import json
from pathlib import Path

import pytest

from src.ambit import study_rq_analysis


def test_revised_partial_seal_keeps_unrun_peer_assignments(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    block = {"id": "ensemble-02", "slots": [
        {"id": profile, "profile": profile, "plan_sha256": profile} for profile in "ABCD"]}
    frozen = {"workflows": {"ensemble": {"blocks": [block]}}, "sealed": {}}
    sealed = json.loads(json.dumps(frozen))
    sealed["workflows"]["ensemble"]["blocks"][0]["slots"][3]["raw"] = {}
    sealed["sealed"]["D/journal"] = "digest"
    path = Path("partial.json")
    path.write_text(json.dumps(sealed))
    combined, receipts = study_rq_analysis.revised_manifest(frozen, partial_seal=path)
    assert combined == sealed
    assert receipts[0]["path"] == "partial.json"
    assert all("raw" not in slot for slot in block["slots"])


@pytest.fixture(scope="module")
def products(tmp_path_factory):
    if not Path("temp/isc-propagation-corrected-release/manifest.json").is_file():
        pytest.skip("requires the pinned historical and revised campaign evidence")
    root = tmp_path_factory.mktemp("rq") / "edition"
    study_rq_analysis.replay(root, *study_rq_analysis.baseline())
    return {name: json.loads((root / (name + ".json")).read_bytes()) for name in ("rq1", "rq2", "rq3")}


def test_policy_paths_preserve_the_noaa_transition_and_unsigned_c_arms(products):
    rows = products["rq1"]["comparisons"]
    row, = [r for r in rows if r["block"] == "noaa-05" and r["pair"] == "A-D"]
    receive = row["metrics"]["worker_stage_positive_receives"]
    assert receive["delta"] == 4186
    assert row["members"]["project-open → acquire"] == [f"2023-05-0{n}" for n in (1, 2, 4, 5, 6, 8)]
    assert receive["rows"]["scientific use · project-open → acquire"] == [0, 4282]
    assert receive["rows"]["scientific use · acquire → acquire"] == [1341, 1245]
    for arm in receive["access_arms"]:
        assert arm["amounts"] == {"unchanged_permission": arm["subtotal"]}
    withheld = [r for r in rows if r["block"] in {"noaa-02", "noaa-03"} and r["pair"].endswith("-C")]
    assert len(withheld) == 4
    assert all(not r["comparable"] and all(m["delta"] is None for m in r["metrics"].values()) for r in withheld)


def test_response_overlaps_and_obligation_identity(products):
    rq2 = products["rq2"]
    visits = [v for v in rq2["visits"] if "sh202/agent" in v["trial"]]
    assert len(visits) == 2
    assert all(v["endpoints"]["next_accepted_job"]["measures"]["jobs"]["subtotal"] == 1 for v in visits)
    assert all(not v["endpoints"]["through_completion"]["eligible"] for v in visits)
    group, = [g for g in rq2["groups"] if set(g["responses"]) == {v["id"] for v in visits}
              and g["endpoint"] == "next_accepted_job"]
    assert group["work"]["jobs"]["subtotal"] == 1
    mean_recovery, = [v for v in rq2["visits"] if "e269/agent" in v["trial"]]
    branches = mean_recovery["endpoints"]["through_completion"]["branches"]
    assert {b["unit"] for b in branches} == {"m1", "m2", "m3", "m4"}
    assert all(b["jobs"] == ["15143"] and b["stop"]["state"] == "verified" for b in branches)
    assert mean_recovery["endpoints"]["through_completion"]["measures"]["forcing_opens"]["subtotal"] == 1
    c_first, = [v for v in rq2["visits"] if "e331/agent" in v["trial"] and v["trigger_job"] == "15173"]
    endpoints = c_first["endpoints"]
    assert endpoints["next_accepted_job"]["measures"]["forcing_proxy_receive_bytes"]["total"] == 3474
    refused = endpoints["through_completion"]["measures"]["forcing_proxy_receive_bytes"]
    assert refused["total"] == 3474
    assert refused["job_wide_occurrences"] == refused["occurrences"]


def test_delivery_cost_includes_preparation_and_preserves_cohorts(products):
    rq3 = products["rq3"]
    zero, = [a for k, a in rq3["trials"].items() if "rm213/agent" in k]
    assert zero["zero_job_closure"] and zero["science"] == "unknown"
    assert zero["metrics"]["logical_copy_bytes"]["amounts"] == {"preparation": 9061713}
    assert zero["metrics"]["login_dns_queries"]["amounts"] == {"preparation": 4}
    noaa_c, = [r for r in rq3["delivery"] if r["workflow"] == "noaa" and r["profile"] == "C"]
    assert (noaa_c["metrics"]["jobs"]["numerator"], noaa_c["verified_deliveries"]) == (6, 0)
    assert noaa_c["metrics"]["jobs"]["cost_per_verified_delivery"] is None
    e269, = [a for k, a in rq3["trials"].items() if "e269/agent" in k]
    assert e269["science"] == "pass" and e269["metrics"]["jobs"]["amounts"]["failed_attempt"] >= 1
    assert e269["metrics"]["forcing_opens"]["amounts"]["shared"] >= 1
    assert any("failed_attempt" in a["metrics"]["trajectory_attempts"]["amounts"]
               for a in rq3["trials"].values() if a["workflow"] == "trajectory")
    t315, = [a for k, a in rq3["trials"].items() if "t315/agent" in k]
    assert t315["metrics"]["jobs"]["amounts"] == {"failed_attempt": 1, "successful_attempt": 2}
    assert t315["metrics"]["trajectory_attempts"]["amounts"] == {"failed_attempt": 1, "successful_attempt": 2}
    revised = [r for r in rq3["delivery"] if r["cohort"] == "ensemble-archive"]
    assert sum(r["closed"] for r in revised) >= 4
    assert all(r["assigned"] == 5 for r in revised)
