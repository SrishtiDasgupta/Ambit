from pathlib import Path

import pytest

from src.ambit.ensemble_publication import publish
from src.ambit.study_population import require_paper_blocks


E912 = Path("temp/ambit-worker-profiles-ens-e912")


@pytest.mark.skipif(not E912.is_dir(), reason="requires sealed E912 qualification")
def test_sealed_archive_controls_through_publisher(tmp_path):
    result = publish(E912, tmp_path / "output")
    assert result["checks"]["a-archive"]["totals"]["forcing_archive_acquisitions"] == 1
    assert result["checks"]["d-archive"]["totals"]["forcing_archive_body_bytes"] == 5_208_030
    assert result["checks"]["b-archive"]["totals"]["forcing_proxy_connects"] == 1
    assert result["checks"]["c-archive"]["totals"]["members"] == 0


def test_five_fresh_archive_blocks():
    require_paper_blocks(dict(campaign="isc-policy-ensemble-archive-v1", workflow="gr4j-shared-input/v1",
                              interface="ambit.ensemble-archive-input/v1", blocks=[{}] * 5))


@pytest.mark.skipif(not E912.is_dir(), reason="requires sealed E912 qualification")
@pytest.mark.parametrize(("scenario", "raw_case", "profile"), [
    ("failed", "b-archive", "B"),
    ("missing-worker", "agent", "A"),
    ("no-jobs", "agent", "A"),
])
def test_agent_only_shape_keeps_failed_missing_and_no_job_trials(tmp_path, scenario, raw_case, profile):
    import io
    import json
    import shutil
    import tarfile

    from src.ambit.attributed_operations import digest, encode
    from src.ambit.hermes_science_replay import _ordinary

    # Private test fixtures reuse sealed witnesses. No qualification archive is changed.
    root = tmp_path / E912.name
    root.mkdir()
    reference = "ambit-ensemble-fixture-001"
    (tmp_path / reference).mkdir()
    shutil.copyfile(E912.parent / reference / "private-reference.json", tmp_path / reference / "private-reference.json")
    plan = json.loads((E912 / "plan.json").read_bytes())
    plan.update(launch_path="paper-agent/v1", assignments=[], agent_assignment=dict(
        plan["agent_assignment"], profile=profile))
    frozen = encode(plan)
    (root / "plan.json").write_bytes(frozen)
    summary, members = _ordinary(E912, raw_case)
    summary.update(kind="agent", plan_sha256=digest(frozen))
    if scenario == "no-jobs":
        members = {name: data for name, data in members.items()
                   if not name.startswith(("journal/call-", "journal/backend-"))}
        summary["cases"] = []
    members["ordinary-summary.json"] = encode(summary)
    (root / "agent-ordinary.json").write_bytes(members["ordinary-summary.json"])
    with tarfile.open(root / "agent-records.tar.gz", "w:gz") as archive:
        for name, data in members.items():
            item = tarfile.TarInfo(name)
            item.size = len(data)
            archive.addfile(item, io.BytesIO(data))
    if scenario != "missing-worker":
        shutil.copytree(E912 / "sealed-inputs", root / "sealed-inputs")
        for path in [*E912.glob("final-state-*"), *E912.glob("observer-check-*.json")]:
            shutil.copyfile(path, root / path.name)
    product = tmp_path / "output"
    result = publish(root, product, live=True)
    totals = result["checks"]["agent"]["totals"]
    table = json.loads((product / "table/manifest.json").read_bytes())
    trial = table["trials"][root.name + "/agent"]
    if scenario == "failed":
        assert (trial["science"], totals["jobs"], totals["members"], totals["forcing_proxy_connects"],
                totals["forcing_archive_body_bytes"]) == ("fail", 1, 0, 1, 0)
    elif scenario == "missing-worker":
        assert (trial["science"], totals["jobs"], totals["forcing_proxy_connects"],
                totals["forcing_opens"]) == ("pass", 4, None, None)
    else:
        assert (trial["science"], totals["jobs"], totals["forcing_proxy_connects"]) == ("no_submission", 0, 0)


def test_one_verified_body_links_to_all_four_members():
    from src.ambit.study_history_mapping import ensemble_job
    ids = ["m1", "m2", "m3", "m4"]
    native = {"job": "1", "source": "https://archive", "intended": ids, "attempts": [],
              "archive_acquisition": {"state": "success"}}
    body = {"operation": "forcing-archive-input", "outcome": "success", "id": "forcing",
            "identity": ["forcing", "1"], "target": {"members": ids, "proxy_connections": [["connect", 2]]}}
    connect = {"operation": "forcing-proxy-connect", "id": "connect", "identity": ["connect", 2], "target": {}}
    result = ensemble_job("1", [body, connect], {"jobs": [native]}, None)
    assert {row["acquisition"] for row in result["archive_links"]} == {"forcing"}
    assert [row["member"] for row in result["archive_links"]] == ids
    assert all(result["items"][m] == ["forcing", "connect"] for m in ids)
