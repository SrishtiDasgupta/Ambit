import json

from src.ambit.isc_view_first_test import (
    call_jobs,
    declared_value,
    login_matches,
    mask,
    q7,
    rank_labelled_lines,
    translate_path,
    write_products,
)


def test_masks_remove_withheld_sources_and_fields():
    records = [
        {"kind": "call", "id": "submit", "command": "sbatch x", "result": '{"job_id":"99"}',
         "bound_job": "88", "internal_receipt": {"job_id": "88"}},
        {"kind": "accounting", "job": "99", "state": "FAILED"},
        {"kind": "rank", "job": "99", "step": "0", "rank": 0, "host": "node", "pid": 42,
         "mount_namespace_inode": 13},
        {"kind": "worker_open", "job": "99", "step": "0", "rank": 0, "path": "/input/x",
         "image_role": "application", "outcome": "success", "device": [0, 3], "inode": 88,
         "mount_id": 7, "mount_namespace_inode": 13},
        {"kind": "worker_open", "job": "99", "path": "/missing", "image_role": "application", "outcome": "failed"},
        {"kind": "worker_open", "job": "99", "path": "/helper", "image_role": "helper", "outcome": "success"},
        {"kind": "worker_socket", "job": "99", "endpoint": "proxy", "rank": 0},
        {"kind": "login", "host": "login", "operation": "open", "outcome": "success", "inode": 88,
         "job": "99", "linked_call": "submit"},
        {"kind": "login", "host": "node", "operation": "open", "outcome": "success"},
    ]
    assert mask(records, "V1") == [
        {"kind": "call", "id": "submit", "command": "sbatch x", "result": '{"job_id":"99"}'},
        records[1],
    ]
    assert mask(records, "V2") == [
        {"kind": "rank", "job": "99", "step": "0", "rank": 0, "host": "node", "pid": 42},
        {"kind": "worker_open", "job": "99", "step": "0", "rank": 0, "path": "/input/x"},
    ]
    assert mask(records, "V3") == [
        {"kind": "login", "host": "login", "operation": "open", "outcome": "success", "inode": 88},
    ]
    assert mask(records, "V4") == mask(records, "V1") + mask(records, "V2") + mask(records, "V3")
    assert mask(records, "AMBIT") == records


def test_v4_permitted_joins():
    assert call_jobs('{"job_id":"99","logs":["cat job/88/stderr"]}', {"88", "99"}) == ("99",)
    assert call_jobs('{"state":"rejected","error":"missing 99 files"}', {"99"}) == ()
    assert translate_path("/inputs/x", ["/host/stage:/inputs:ro"]) == "/host/stage/x"
    assert translate_path("/inputs-other/x", ["/host/stage:/inputs:ro"]) == "/inputs-other/x"
    call = {"host": "login", "dispatch": 20, "returned": 30, "executor_pid": 11}
    assert login_matches(call, {"host": "login", "started": 30, "ancestors": [11]})
    assert not login_matches(call, {"host": "login", "started": 31, "ancestors": [11]})
    assert not login_matches(call, {"host": "node", "started": 25, "ancestors": [11]})
    assert not login_matches(call, {"host": "login", "started": 25, "ancestors": [12]})


def test_declared_results_remain_distinct_from_observations():
    assert declared_value({"route": "archive"})["label"] == "declared"


def test_only_explicit_rank_labels_can_be_counted():
    assert rank_labelled_lines("0: denied\n7: denied\nsrun: error: tasks 2-3: Killed", {0, 7}) == [
        (1, 0, "denied"), (2, 7, "denied"),
    ]
    assert rank_labelled_lines("HTTP 403\nsrun: error: tasks 2-3: Killed", {2, 3}) == []


def test_failure_attribution_requires_rank_on_the_operation_error_line():
    rank = {"kind": "rank", "job": "99", "step": "0", "rank": 0, "host": "node4", "pid": 42}
    job = {"kind": "job", "job": "99", "launch": ["srun", "--ntasks=1"], "stdout": "",
           "stderr": "FileNotFoundError: [Errno 2] No such file or directory: '/input'\n"
                     "srun: error: node4: task 0: Exited with exit code 1",
           "evidence": {"file": "archive.tar.gz", "member": "job.sbatch",
                        "stdout_member": "slurm.stdout", "stderr_member": "slurm.stderr"}}
    for view in ("V2", "V4"):
        unlabelled = q7(mask([job, rank], view), [], view, "99")
        assert unlabelled["label"] == "unknown"
        assert unlabelled["value"][0]["rank"] is None
        assert unlabelled["alternative_single_rank_job"]["value"][0]["rank"] == 0
        assert unlabelled["operation_error_lines"][0]["member"] == "slurm.stderr"
        labelled = dict(job, stdout="\nERROR on proc 0: Cannot open file /input: No such file or directory",
                        stderr="Abort(1) on node 0 (rank 0 in comm 0)")
        explicit = q7(mask([labelled, rank], view), [], view, "99")
        assert explicit["label"] == "resolved"
        assert explicit["value"][0]["node"] == "node4"
        assert explicit["operation_error_lines"][0]["member"] == "slurm.stdout"
        assert explicit["operation_error_lines"][0]["line"] == 2


def test_two_fresh_outputs_are_byte_identical(tmp_path):
    products = {"answers.json": {"rows": [{"value": 2, "label": "resolved"}]}, "summary.md": "Summary\n"}
    left, right = tmp_path / "left", tmp_path / "right"
    write_products(left, products)
    write_products(right, products)
    assert {p.name: p.read_bytes() for p in left.iterdir()} == {p.name: p.read_bytes() for p in right.iterdir()}
def test_scoped_default_emulates_only_selected_socket_channels(tmp_path):
    from src.ambit.isc_view_first_test import recorded_socket_channels
    from tests.ambit.test_slurm_observer_continuous_capture import continuous_profile

    profile = continuous_profile(tmp_path)
    profile["source_selection"] = "benchmark-minus-transfer-v1"
    encoded = (json.dumps(profile, sort_keys=True, separators=(",", ":")) + "\n").encode()
    assert recorded_socket_channels({"capture-profile.json": encoded}) == ("network-connect",)
    assert recorded_socket_channels({}) == ("network-connect", "network-transfer")
