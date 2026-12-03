def open_record(inode=7):
    return dict(id="open-1", stage="workload", operation="open", actor="worker", outcome="success",
                identity=["open", "node", "stream", 98], trial="T", job="10", step="10.0", rank=0,
                target=dict(path="/job-inputs/input", verified_backing=True, result=3, write=False,
                            pid=100, cgroup_id=2, device=[0, 3], mount_id=4,
                            mount_namespace_inode=5, inode=inode), sources=[{"source": "raw"}])


def test_shared_open_counts_once_and_withholding_removes_its_answer():
    from src.ambit.study_operator_questions import backing_answer

    expected = dict(job="10", rank=0, path="/job-inputs/input", write=False)
    raw = open_record()
    ans = backing_answer(expected, [raw, dict(raw, members=["m1", "m2", "m3", "m4"])])
    assert ans["value"][0]["object"]["inode"] == 7
    assert len(ans["value"]) == len(ans["occurrences"]) == 1
    assert backing_answer(expected, [])["status"] == "unresolved"


def test_wrong_object_is_wrong_against_oracle_and_different_rank_is_unresolved():
    from src.ambit.study_operator_questions import backing_answer, accuracy

    expected = dict(job="10", rank=0, path="/job-inputs/input", write=False)
    truth = backing_answer(expected, [open_record()])["value"]
    assert accuracy(truth, backing_answer(expected, [open_record(8)])) == "wrong"
    assert backing_answer(dict(expected, rank=1), [open_record()])["status"] == "unresolved"


def test_masked_rank_notice_preserves_independent_alternative():
    from src.ambit.study_operator_questions import placement_answer, compare_answers

    full = placement_answer(("node", {"source": "ordinary"}), ("node", {"source": "spank"}))
    masked = placement_answer(("node", {"source": "ordinary"}), None)
    assert compare_answers(full, masked) == "agreement"
    assert placement_answer(("node", {}), ("other", {}))["status"] == "conflict"


def test_positive_transfer_does_not_require_acquisition_and_unknown_is_not_zero():
    from src.ambit.study_operator_questions import socket_answer

    row = dict(peer_operations=[dict(transfer_records=[dict(bytes=1)])], source_sha256={})
    assert socket_answer(row, True, transfer=True, sources=[])["value"] == 1
    assert socket_answer(row, False, transfer=True, sources=[])["status"] == "unresolved"
    assert socket_answer(row, False, transfer=True, sources=[])["subtotal"] == 1
    assert socket_answer({"peer_operations": [], "source_sha256": {}}, True, transfer=False, sources=[])["value"] == 0


def test_feedback_removal_changes_retry_answer_at_the_question():
    from src.ambit.study_operator_questions import retry_answers

    attempts = [
        dict(id="old", state="failed", sequence=1, level="job", units=["x"], feedback={}, sources=[]),
        dict(id="new", state="success", sequence=2, level="job", units=["x"],
             feedback={"old": {"source": "issuer"}}, sources=[]),
    ]
    unit = ("job", "new", "x")
    assert retry_answers(attempts)[unit]["value"] == "old"
    assert retry_answers(attempts, withhold_feedback=True)[unit]["status"] == "unresolved"


def test_exact_no_success_requires_complete_scope_and_no_unidentified_success():
    from src.ambit.study_operator_questions import backing_answer

    expected = dict(job="10", rank=0, path="/job-inputs/input", write=False)
    assert backing_answer(expected, [], complete=True)["value"] == []
    unknown = open_record()
    unknown["target"]["verified_backing"] = False
    assert backing_answer(expected, [unknown], complete=True)["status"] == "unresolved"


def test_exit_window_can_witness_open_without_a_finished_science_result():
    from src.ambit.study_operator_questions import backing_answer, noaa_file_alternative

    observed = {
        "10/0": dict(process=dict(host="node", boot="boot", pid=100, cgroup=2, start_ticks=100),
                     start=7, end=20, source_sha256="pin",
                     opens=[dict(path="/job-inputs/input", flags=0, object=["node", "boot", 5, 4, 0, 3, 7],
                                 complete_paths=["/job-inputs/input"], success=True,
                                 record=15)])
    }
    expected = dict(job="10", rank=0, path="/job-inputs/input", write=False)
    rows = noaa_file_alternative("test", "10", 0, observed, [])
    result = backing_answer(expected, rows)
    assert result["value"][0]["object"]["inode"] == 7
    assert next(iter(result["raw_records"].values()))["ordinal"] == 15
    assert noaa_file_alternative("test", "10", 0, observed, rows) == rows


def test_paired_result_replays_corrected_cohort(tmp_path):
    import json
    from pathlib import Path

    import pytest

    from src.ambit.study_operator_questions import replay

    manifest = Path("temp/isc-propagation-corrected-release/manifest.json")
    if not manifest.is_file():
        pytest.skip("requires the corrected sealed study release")
    out = tmp_path / "result"
    assert replay(manifest, "700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a", out)[
        "assignments"] == 80
    report = json.loads((out / "paired-answers.json").read_bytes())
    rows = report["rows"]
    placement = [row for row in rows if row["question"] == "placement" and row["eligible"]]
    assert len(placement) == 687 and all(r["ordinary_to_full"] == r["full_to_withheld"] == "agreement" for r in placement)
    noaa = [row for row in rows if row["workflow"] == "noaa" and row["eligible"]]
    transfer = [r for r in noaa if r["question"] == "proxy_positive_transfer"]
    assert len(transfer) == 176
    assert sum(r["answers"]["full"]["status"] == "resolved" for r in transfer) == 162
    assert all(r["answers"]["withheld"]["status"] == "unresolved" for r in transfer)
    assert sum(r["answers"]["withheld"]["retained_connect_count"] for r in transfer) == 89
    acquisition = [r for r in noaa if r["question"] == "validated_acquisition"]
    assert sum(bool(r["answers"]["ordinary"]["value"]) for r in acquisition) == 40
    assert all(r["answers"]["full"]["value"] == r["answers"]["withheld"]["value"] for r in acquisition)
    after_failed_job = next(r for r in noaa if r["question"] == "backing_open" and r["unit"] == "14965/0/0")
    assert after_failed_job["answers"]["full"]["raw_records"]
    assert after_failed_job["answers"]["withheld"]["value"] is None
    e269 = {r["unit"]: r["answers"]["full"] for r in rows
            if r["trial"].endswith("e269/agent") and r["question"] == "backing_open" and r["eligible"]}
    assert len(e269["15143/0/0"]["occurrences"]) == 1
    assert e269["15142/0/0"]["value"] == []
    heat = json.loads((out / "fixed-controls.json").read_bytes())["heat"]
    assert sum(r["answers"]["ordinary"]["accuracy"] == "correct" for r in heat) == 2
    assert sum(r["answers"]["full"]["accuracy"] == "correct" for r in heat) == 18
    assert sum(r["answers"]["withheld"]["accuracy"] == "correct" for r in heat) == 2


def proxy_capture(connections=(1, 2), transfers=(1,)):
    scope = dict(unit="10/0", process=dict(host="node", boot="boot", pid=20, cgroup=5, exec=1, exit=10),
                 start=10, end=90)
    connect_pin = {"network-connect/events.raw": "connect"}
    plain, joined = [], []
    for ordinal in connections:
        record = dict(connection_record=ordinal, socket_cookie=ordinal, network_namespace_inode=3, peer_port=18382)
        plain.append(record)
        joined.append(dict(record, transfer_records=[
            dict(record=100 + index, direction="send", bytes=5, peer_port=18382)
            for index, key in enumerate(transfers) if key == ordinal]))
    return (dict(scope, peer_operations=plain, source_sha256=connect_pin),
            dict(scope, peer_operations=joined, source_sha256=connect_pin | {"network-transfer/events.raw": "transfer"}))


def test_partial_transfer_with_two_connects_is_bounded_and_complete_capture_is_exact():
    from src.ambit.study_proxy_transfer import connection_bounds

    connects, joined = proxy_capture()
    partial = connection_bounds(connects, joined, connect_complete=True, transfer_complete=False)
    exact = connection_bounds(connects, joined, connect_complete=True, transfer_complete=True)
    assert (partial["lower"], partial["upper"], partial["value"]) == (1, 2, None)
    assert (exact["lower"], exact["upper"], exact["value"]) == (1, 1, 1)


def test_zero_connections_with_transfer_withheld_and_saturated_partial_capture():
    from src.ambit.study_proxy_transfer import connection_bounds

    connects, _ = proxy_capture(connections=(), transfers=())
    zero = connection_bounds(connects, None, connect_complete=True, transfer_complete=False)
    assert (zero["lower"], zero["upper"], zero["value"]) == (0, 0, 0)
    connects, joined = proxy_capture(connections=(1,), transfers=(1, 1, 1))
    saturated = connection_bounds(connects, joined, connect_complete=True, transfer_complete=False)
    assert (saturated["lower"], saturated["upper"], saturated["value"]) == (1, 1, 1)
    assert len(saturated["operations"]) == 1 and len(saturated["operations"][0]["transfer_records"]) == 3


def test_incomplete_connect_inventory_preserves_unknown_upper():
    from src.ambit.study_proxy_transfer import connection_bounds

    connects, joined = proxy_capture(connections=(1,), transfers=(1,))
    answer = connection_bounds(connects, joined, connect_complete=False, transfer_complete=True)
    assert (answer["lower"], answer["upper"], answer["value"]) == (1, None, None)


def test_transfer_for_another_process_or_lifetime_does_not_count():
    from src.ambit.study_proxy_transfer import connection_bounds

    connects, joined = proxy_capture(connections=(1,), transfers=(1,))
    for wrong in (dict(joined, process=dict(joined["process"], pid=99)), dict(joined, end=110)):
        answer = connection_bounds(connects, wrong, connect_complete=True, transfer_complete=False)
        assert (answer["lower"], answer["upper"], answer["value"]) == (0, 1, None)
        assert answer["operations"] == []


def test_bounded_trial_scalar_keeps_source_coverage_separate_from_exactness():
    from src.ambit.study_resource_measurements import PROCESS_LIFETIME_WINDOW, resource_measurements

    channel = "worker-image-proxy-connects-with-transfer"
    resource = dict(window=PROCESS_LIFETIME_WINDOW, expected=["8/0"], covered=[], status="partial",
                    counts={"connections_observed": 1, "connections_total": None},
                    connection_bounds={"lower": 1, "upper": 1, "value": 1})
    values = resource_measurements(dict(id="run/agent", state="closed", sources=[]),
                                   {"resources": {channel: resource}})
    measure = values["worker_image_proxy_connects_with_transfer"]
    assert (measure["total"], measure["bounds"]) == (1, [1, 1])
    assert not measure["coverage"]["full"]


def test_raw_transfer_joins_redirect_and_excludes_other_process_lifetime_and_reconnect():
    from types import SimpleNamespace

    from src.ambit.schemas.network_sensor_records import NetworkOperation as Op, NetworkTransport
    from src.ambit.study_history_noaa import image_proxy_operations

    def operation(kind, begin, *, pid=20, port=18382):
        return SimpleNamespace(tgid=pid, cgroup_id=5, network_namespace_inode=3, transport=NetworkTransport.TCP,
                               remote_endpoint=SimpleNamespace(address=b"127.0.0.1", port=port),
                               socket_cookie=4, result_errno=0, operation=kind, entry_boot_ns=begin,
                               exit_boot_ns=begin + 1, bytes_transferred=5)
    connects = [(1, operation(Op.CONNECT, 10, port=18380)), (2, operation(Op.CONNECT, 30, port=18380))]
    transfers = [(3, operation(Op.SEND, 33)), (4, operation(Op.RECEIVE, 34)),
                 (5, operation(Op.SEND, 22, pid=22)), (6, operation(Op.RECEIVE, 90)),
                 (7, operation(Op.SEND, 8))]
    rows = image_proxy_operations(20, 5, 10, 80, connects, transfers, strict=True)
    assert [[t["record"] for t in row["transfer_records"]] for row in rows] == [[], [3, 4]]


def test_bounded_trial_contrast_propagates_finite_upper_bound():
    from src.ambit.attributed_analysis import difference, profile_summary

    trials = {"a": dict(science="pass", state="closed"), "b": dict(science="pass", state="closed")}
    values = {"a": {"x": dict(subtotal=1, total=None, bounds=[1, 2])},
              "b": {"x": dict(subtotal=3, total=3, bounds=[3, 3])}}
    source, dest = (profile_summary([key], trials, values, "x") for key in trials)
    assert difference(source, dest) == {"point": None, "bounds": [1.0, 2.0]}
    values["a"]["x"]["bounds"][1] = None
    assert difference(profile_summary(["a"], trials, values, "x"), dest)["bounds"] == [None, 2.0]


def test_v2_replay_corrects_only_transfer_question_and_updates_policy_consumer(tmp_path):
    import json
    from pathlib import Path

    import pytest

    from src.ambit.attributed_operations import digest
    from src.ambit.study_operator_questions import replay
    from src.ambit.study_policy_evidence import replay as policy_replay

    old_path = Path("temp/isc-operator-questions-canonical-v01/paired-answers.json")
    if not old_path.is_file():
        pytest.skip("requires the preserved v1 operator release")
    old_raw = old_path.read_bytes()
    assert digest(old_raw) == "518537c00a41368f8f11fb2703a68fdf0d6317d5ca455d5b5237cd972544953f"
    old = json.loads(old_raw)
    release = Path("temp/isc-propagation-corrected-release/manifest.json")
    pin = "700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a"
    out = tmp_path / "v2"
    replay(release, pin, out, revision="v2")
    new = json.loads((out / "paired-answers.json").read_bytes())
    assert old["population"] == new["population"]
    def other_questions(report):
        return [r for r in report["rows"] if r["question"] != "proxy_positive_transfer"]
    assert other_questions(old) == other_questions(new)
    rows = [r for r in new["rows"] if r["question"] == "proxy_positive_transfer" and r["eligible"]]
    assert len(rows) == 176
    assert all(r["answers"]["ordinary"]["upper"] is None for r in rows)
    assert all(r["answers"]["full"]["status"] == "resolved" for r in rows)
    assert sum(r["answers"]["full"]["value"] for r in rows) == 89
    assert sum(r["answers"]["full"]["source_coverage"]["transfer"] == "complete" for r in rows) == 162
    assert sum(r["answers"]["withheld"]["value"] == 0 for r in rows) == 87
    assert all(not r["answers"]["withheld"]["operations"] for r in rows)
    path = out / "transfer-measurements.json"
    product = json.loads(path.read_bytes())
    measures = product["measurements"]["full"]
    assert len(measures) == 20
    image = "worker_image_proxy_connects_with_transfer"
    assert sum(trial[image]["total"] for trial in measures.values()) == 89
    assert all(trial[image]["coverage"]["answer_exact"] for trial in measures.values())
    policy_out = tmp_path / "policy"
    policy_replay(release, pin, policy_out, transfer_product=(path, digest(path.read_bytes())))
    policy = json.loads((policy_out / "policy-evidence.json").read_bytes())["rows"]
    assert policy["ambit-worker-profiles-noaa-rm208/agent"]["observations"][
        "local_proxy_connections_with_transfer"]["total"] == 10
    contrasts = json.loads((policy_out / "policy-contrasts.json").read_bytes())["rows"]
    rows = {(r["block"], r["pair"]): r for r in contrasts if r["observable"] == image and r["workflow"] == "noaa"}
    assert rows["noaa-01", "D-C"]["signed_value"] == 8
    assert rows["noaa-01", "D-C"]["historical_contrast"]["point"] is None
    assert rows["noaa-02", "D-C"]["signed_value"] is None
    assert rows["noaa-02", "D-C"]["destination_value"]["total"] == 10
