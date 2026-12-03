from copy import deepcopy
from pathlib import Path

import pytest

from src.ambit.attributed_operations import digest, encode
from src.ambit.campaign_observer_release import CANDIDATE_STAGE, PATHNAME_STAGE, require_common_stage, select, selection
from src.ambit.noaa_fixed_b_qualification import BUILD, CANDIDATE, HISTORICAL


HOST = "white-lion-node4"
OLD = "a" * 64
NEW = "b" * 64
SESSION = "obs-live-worker-profiles-traj-t270"


def fixture(root: Path):
    scope = "/sys/fs/cgroup/system.slice/slurmstepd.scope"
    prior = dict(release_id=OLD, plugstack=f"/{OLD}/observer.so",
                 artifacts=dict.fromkeys(CANDIDATE, "c" * 64),
                 capture_profile=dict(filesystem_capture_cgroup=scope, maximum_seconds=21600))
    for role in CANDIDATE.keys() - {"runtime.pyz"}:
        prior["capture_profile"][role] = f"/opt/ambit/slurm-observer/{OLD}/{role}"
        prior["capture_profile"][role + "_sha256"] = "c" * 64
    target = deepcopy(prior)
    target.update(release_id=NEW, plugstack=f"/{NEW}/observer.so", artifacts=CANDIDATE.copy())
    for role in CANDIDATE.keys() - {"runtime.pyz"}:
        target["capture_profile"][role] = f"/opt/ambit/slurm-observer/{NEW}/{role}"
        target["capture_profile"][role + "_sha256"] = CANDIDATE[role]
    for name, body in ((HISTORICAL, prior), (CANDIDATE_STAGE, target)):
        (root / f"{name}-{HOST}.json").write_bytes(encode(body))
    (root / f"{SESSION}-{HOST}.json").write_bytes(encode(dict(
        host=HOST, session_id=SESSION, release_id=OLD, all_hosts_activated=True, activation={"rc": 0})))
    plan = dict(stage=CANDIDATE_STAGE, qualification_predecessors={HOST: SESSION},
                hosts={HOST: dict(release=NEW, scope=scope, manifest_sha256=digest(encode(target)))})
    return plan, target


def test_resolves_candidate_and_separate_predecessor(tmp_path):
    plan, _ = fixture(tmp_path)
    plan["observer_release"] = selection(tmp_path, plan)
    result = select(tmp_path, plan)
    assert result["build"] == BUILD
    assert result["previous_stage"] == HISTORICAL
    assert result["hosts"][HOST]["previous_release"] == OLD
    assert result["artifacts"] == CANDIDATE


@pytest.mark.parametrize("changed", ["runtime.pyz", "network_lifecycle_transfer_bpf", "maximum_seconds"])
def test_refuses_mismatched_reader_object_or_capture_settings(tmp_path, changed):
    plan, target = fixture(tmp_path)
    plan["observer_release"] = selection(tmp_path, plan)
    if changed == "maximum_seconds":
        target["capture_profile"][changed] = 3600
    else:
        target["artifacts"][changed] = "d" * 64
    (tmp_path / f"{CANDIDATE_STAGE}-{HOST}.json").write_bytes(encode(target))
    with pytest.raises(ValueError):
        select(tmp_path, plan)


def test_legacy_plan_keeps_historical_stage(tmp_path):
    assert select(tmp_path, {"stage": HISTORICAL}) is None
    with pytest.raises(ValueError):
        select(tmp_path, {"stage": CANDIDATE_STAGE})


@pytest.mark.parametrize("candidate", [CANDIDATE_STAGE, PATHNAME_STAGE])
def test_candidate_comparison_rejects_mixed_stages(candidate):
    slots = [{"binding": {"stage": stage}} for stage in (candidate, candidate, HISTORICAL)]
    with pytest.raises(ValueError, match="one observer stage"):
        require_common_stage(slots)
    require_common_stage(slots[:2])


@pytest.mark.parametrize("host", [HOST, "white-lion-login"])
def test_pathname_stage_changes_only_the_filesystem_pair(tmp_path, host):
    import json
    from src.ambit.campaign_observer_release import PATHNAME_ARTIFACTS, PATHNAME_LOGIN_COLLECTOR

    fixture(tmp_path)
    prior = json.loads((tmp_path / f"{HISTORICAL}-{HOST}.json").read_bytes())
    replacements = PATHNAME_ARTIFACTS.copy()
    if host == "white-lion-login":
        replacements["filesystem_collector"] = PATHNAME_LOGIN_COLLECTOR
        prior["capture_profile"]["filesystem_capture_cgroup"] = "/sys/fs/cgroup/ambit-noaa-" + HISTORICAL
        prior["capture_profile"]["recording_policy"] = {"filesystem_output_mode": "native-async-v0.1"}
    for role in replacements:
        prior["artifacts"][role] = "c" * 64
        prior["capture_profile"][role] = f"/opt/ambit/slurm-observer/{OLD}/{role}"
        prior["capture_profile"][role + "_sha256"] = "c" * 64
    target = deepcopy(prior)
    target.update(release_id=NEW, plugstack=f"/{NEW}/observer.so")
    target["artifacts"].update(replacements)
    for role in target["artifacts"].keys() - {"runtime.pyz"}:
        target["capture_profile"][role] = f"/opt/ambit/slurm-observer/{NEW}/{role}"
        target["capture_profile"][role + "_sha256"] = target["artifacts"][role]
    for name, body in [(HISTORICAL, prior), (PATHNAME_STAGE, target)]:
        (tmp_path / f"{name}-{host}.json").write_bytes(encode(body))
    (tmp_path / f"{SESSION}-{host}.json").write_bytes(encode(dict(
        host=host, session_id=SESSION, release_id=OLD, all_hosts_activated=True, activation={"rc": 0})))
    plan = dict(stage=PATHNAME_STAGE, qualification_predecessors={host: SESSION}, hosts={host: dict(
        release=NEW, scope=prior["capture_profile"]["filesystem_capture_cgroup"], manifest_sha256=digest(encode(target)))})
    plan["observer_release"] = selection(tmp_path, plan)
    resolved = select(tmp_path, plan)
    assert resolved["artifacts"] == {"filesystem_bpf": replacements["filesystem_bpf"], "runtime.pyz": target["artifacts"]["runtime.pyz"]}
    assert resolved["hosts"][host]["filesystem_collector_sha256"] == replacements["filesystem_collector"]
    target["capture_profile"]["maximum_seconds"] += 1
    (tmp_path / f"{PATHNAME_STAGE}-{host}.json").write_bytes(encode(target))
    with pytest.raises(ValueError):
        select(tmp_path, plan)
