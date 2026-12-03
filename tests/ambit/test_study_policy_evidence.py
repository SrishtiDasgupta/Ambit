import json

from src.ambit.hermes_scheduler_revision import MEASURED_EXECUTION
from src.ambit.worker_execution_profiles import FLEXCLUSTER_EGRESS_REVISION


def rank_records():
    identity = dict(execution_contract=MEASURED_EXECUTION, job_id="41", step_id="0",
                    rank=0, host="node", profile="C", mode="noaa-deny", revision=FLEXCLUSTER_EGRESS_REVISION)
    gate = dict(identity, verdict="released")
    view = dict(identity, mount_namespace_inode=12, begin={"boot_id": "boot"}, project_aliases=[],
                shared=None, staged=dict(source="/stage", mode=["ro"]), project_host="/project")
    return view, gate


def test_missing_mount_view_does_not_remove_archive_evidence():
    from src.ambit.study_policy_evidence import rank_checks

    _, gate = rank_records()
    rows = rank_checks("41", "C", 0, "node", "boot", "/stage", None, None, gate)
    assert rows["mount"] == ("unresolved", "missing rank mount view")
    assert rows["archive"] == ("verified", None)


def test_authenticated_mount_mismatch_is_distinct_from_a_missing_view():
    from src.ambit.study_policy_evidence import rank_checks

    view, gate = rank_records()
    view.update(project_aliases=["/shared-project"], shared={"mode": ["ro"], "source": "/project"})
    assert rank_checks("41", "C", 0, "node", "boot", "/stage", None, view, gate)["mount"][0] == "mismatch"
    assert rank_checks("41", "C", 0, "other-node", "boot", "/stage", None, view, gate)["mount"][0] == "unresolved"


def test_no_worker_closure_creates_no_enforcement_witness():
    from src.ambit.study_policy_evidence import installation

    trial_end = json.dumps({"status": "complete"}).encode()
    result = installation("C", {}, {"journal/trial-end.json": trial_end}, "records", {}, None, None)
    assert not result["jobs"]
    assert result["rules"]["mount"]["status"] == result["rules"]["archive"]["status"] == "no_workers"
    assert result["population"]["sources"][0]["member"] == "journal/trial-end.json"
    result = installation("C", {}, {}, "records", {}, None, None)
    assert result["rules"]["mount"]["status"] == "unresolved"


def test_proxy_refusal_is_job_level_even_with_tcp_and_other_slurm_rank_lines():
    from src.ambit.study_policy_evidence import observations, proxy_refusal

    raw = (b"OSError: Tunnel connection failed: 403 Forbidden\n"
           b"srun: error: node: task 2: Exited with exit code 1\n")
    refusal = proxy_refusal("41", "records", "call/work/slurm.stderr", raw)
    assert refusal["outcome"] == "tunnel_refused_403"
    assert refusal["job"] == "41" and refusal["rank"] is None and refusal["host"] is None
    assert refusal["sources"][0]["member"] == "call/work/slurm.stderr"
    assert proxy_refusal("41", "records", "call/work/slurm.stderr", b"HTTP Error 403: Forbidden") is None
    metrics = {
        "worker_image_proxy_connects": dict(total=1, subtotal=1, coverage={"full": True}),
        "worker_acquisitions": dict(total=None, subtotal=0, coverage={"full": False}),
    }
    result = observations(metrics, [refusal])
    assert result["local_proxy_connections"]["total"] == 1
    assert result["successful_worker_acquisitions"]["total"] is None
    assert result["successful_worker_acquisitions"]["subtotal"] == 0
    assert result["tunnel_refusals"]["total"] is None
    assert result["tunnel_refusals"]["witnessed_jobs"] == ["41"]
    metrics["worker_acquisitions"] = dict(total=1, subtotal=1, coverage={"full": True})
    success = observations(metrics, [])
    assert success["successful_worker_acquisitions"]["total"] == 1
    assert success["tunnel_refusals"]["total"] is None
    assert not success["tunnel_refusals"]["witnessed_jobs"]
    assert observations({}, [], no_workers=True)["tunnel_refusals"]["total"] == 0


def test_contrast_separates_presence_verification_and_exact_point():
    from src.ambit.study_propagation import policy_evidence_contrast

    left = {"rules": {"archive": {"status": "verified"}}}
    right = {"rules": {"archive": {"status": "unresolved"}}}
    row = dict(pair="D-C", policy_checked=True, historical_contrast={"comparable": True},
               point=None, source_value={"total": 2}, destination_value={"total": None})
    result = policy_evidence_contrast(row, left, right)
    assert result["historical_row_present"] and result["policy_checked"]
    assert result["applicable_rule"] == "archive"
    assert result["rule_verification"] == {"source": "verified", "destination": "unresolved"}
    assert not result["comparable"] and not result["signed_value_exact"]
    assert result["source_value"] == row["source_value"] and result["destination_value"] == row["destination_value"]
    right["rules"]["archive"]["status"] = "verified"
    assert policy_evidence_contrast(dict(row, point=0), left, right)["signed_value_exact"]


def test_authenticated_archive_mode_mismatch_does_not_invalidate_mount():
    from src.ambit.study_policy_evidence import rank_checks

    view, gate = rank_records()
    gate["mode"] = "noaa-allow"
    rows = rank_checks("41", "C", 0, "node", "boot", "/stage", None, view, gate)
    assert rows["archive"][0] == "mismatch"
    assert rows["mount"] == ("verified", None)


def test_corrected_release_policy_evidence(tmp_path):
    from pathlib import Path
    import pytest

    from src.ambit.study_policy_evidence import replay

    manifest = Path("temp/isc-propagation-corrected-release/manifest.json")
    if not manifest.is_file():
        pytest.skip("requires the original sealed corrected study edition")
    pin = "700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a"
    out = tmp_path / "policy"
    summary = replay(manifest, pin, out)
    assert summary["assignments"] == summary["disclosed"] == 80
    assert summary["whole"] == summary["rules"]["mount"] == {"verified": 63, "unresolved": 2, "no_workers": 15}
    assert summary["rules"]["archive"] == {"verified": 65, "no_workers": 15}
    assert summary["scopes"] == {"accepted_jobs": 134, "step_hosts": {"expected": 371, "archive_attachments": 371},
                                 "ranks": {"expected": 687, "mount_views": 684, "archive_launch_joins": 687}}
    report = json.loads((out / "policy-evidence.json").read_bytes())
    assert len(report["cells"]) == 16
    assert all(len(c["slots"]) == c["disclosed"] == 5 for c in report["cells"])
    observed = {}
    for row in report["rows"].values():
        for job, details in row["jobs"].items():
            for host in details["hosts"].values():
                for rank, item in host["ranks"].items():
                    if item["mount"]["status"] == "unresolved":
                        assert item["archive"]["status"] == "verified"
                        assert item["mount"]["sources"][0]["expected_member"].endswith(f"work/view-{rank}.json")
                        observed[job] = int(rank)
    assert observed == {"14972": 2, "14973": 1, "14976": 0}
    assert report["rows"]["ambit-worker-profiles-noaa-rm210/agent"]["jobs"]["14975"]["rules"]["mount"]["status"] == "verified"
    witnesses = {w["job"]: w for row in report["rows"].values()
                 for w in row["observations"]["tunnel_refusals"]["witnesses"]}
    assert {"14972", "14973", "14975", "14976"} <= witnesses.keys()
    assert len(witnesses) == summary["refusal_jobs"] == 11
    assert all(w["rank"] is None and w["scope"] == "job" for w in witnesses.values())
    contrasts = json.loads((out / "policy-contrasts.json").read_bytes())["rows"]
    cells = {(r["block"], r["pair"], r["observable"]): r for r in contrasts if r["workflow"] == "noaa"}
    exact = cells["noaa-01", "D-C", "login_successful_opens"]
    withheld = cells["noaa-02", "D-C", "login_successful_opens"]
    assert exact["signed_value_exact"] and exact["signed_value"] == 136
    assert withheld["rule_comparable"] and not withheld["comparable"]
    assert withheld["historical_row_present"] and not withheld["signed_value_exact"]
    assert withheld["source_value"]["total"] is not None and withheld["destination_value"]["total"] is not None
