"""Small correspondence regressions; these do not qualify live attachment."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest
import yaml

from src.ambit.scheduler_message_boundary_diagnostic import analyze_boundary_records, main


def test_query_child_is_unprivileged_while_async_modules_keep_root_ownership():
    root = Path(__file__).resolve().parents[2]
    play = yaml.safe_load((root / "deploy/ansible/scheduler_message_boundary_diagnostic_v01.yml").read_text())[0]
    assert play["become"] is True and play["become_user"] == "root"
    tasks = play["tasks"]
    launch = next(task for task in tasks if task.get("register") == "boundary_queries")
    poll = next(task for task in tasks if task.get("register") == "boundary_query_results")
    for task in (launch, poll):
        assert task.get("become_user", play["become_user"]) == "root"
        assert task.get("become", play["become"]) is True
    assert launch["ansible.builtin.command"]["argv"] == [
        "/usr/sbin/runuser", "-u", "{{ boundary_user }}", "--",
        "{{ boundary_input_root }}/ambit-scheduler-message-boundary",
        "--query-clients", "{{ ambit_boundary_scontrol_sha256 }}", "{{ boundary_query_count | string }}",
    ]
    assert launch["ignore_errors"] is True
    assert poll["when"] == "boundary_queries.ansible_job_id is defined"
    retention = next(task for task in tasks if task["name"] == "Save command results privately on the Mac")
    assert "'query_launch': boundary_queries" in retention["ansible.builtin.copy"]["content"]
    assert retention["ansible.builtin.copy"]["mode"] == "0600"
    checks = tasks[-1]["ansible.builtin.assert"]["that"]
    assert "(boundary_query_results.rc | default(65)) == 0" in checks
    assert "boundary_query_results.finished | default(false)" in checks


def test_native_initializer_clears_every_byte_without_overwriting_guards(tmp_path):
    compiler = shutil.which("cc")
    if compiler is None:
        pytest.skip("native C compiler unavailable")
    root = Path(__file__).resolve().parents[2]
    binary = tmp_path / "initialization-test"
    subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-pedantic",
                    "-I", str(root / "src/ambit/sensors/scheduler_diagnostic"),
                    str(root / "tests/ambit/native/scheduler_boundary_initialization.c"),
                    "-o", str(binary)], check=True, capture_output=True, text=True)
    subprocess.run([str(binary)], check=True, capture_output=True, text=True)


def test_optimized_initializer_does_not_reintroduce_a_memset_call(tmp_path):
    compiler = shutil.which("clang")
    if compiler is None:
        pytest.skip("Clang unavailable for initializer lowering check")
    root = Path(__file__).resolve().parents[2]
    ir = tmp_path / "clear.ll"
    subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-pedantic",
                    "-S", "-emit-llvm", "-I", str(root / "src/ambit/sensors/scheduler_diagnostic"),
                    str(root / "tests/ambit/native/scheduler_boundary_clear_ir.c"),
                    "-o", str(ir)], check=True, capture_output=True, text=True)
    lowered = ir.read_text()
    assert "bpf_probe_read_kernel" in lowered
    assert "zeroinitializer" in lowered
    assert "llvm.memset" not in lowered
    assert not re.search(r"\bcall\b.*@memset", lowered)


def test_bpf_map_namespace_and_collector_lookups_agree():
    """Kernel headers may contain generic typedefs such as `config`."""
    root = Path(__file__).resolve().parents[2] / "src/ambit/sensors/scheduler_diagnostic"
    bpf = (root / "message_boundary.bpf.c").read_text()
    collector = (root / "message_boundary.c").read_text()
    definitions = re.findall(r'\}\s+([A-Za-z_]\w*)\s+SEC\("\.maps"\);', bpf)
    lookups = re.findall(r'bpf_object__find_map_fd_by_name\(obj,\s*"([^"]+)"\)', collector)
    assert len(definitions) == len(set(definitions)) == 6
    assert all(name.startswith("ambit_") and len(name) <= 15 for name in definitions)
    assert set(lookups) == {"ambit_mb_cfg", "ambit_mb_stats", "ambit_mb_events"}
    assert set(lookups) <= set(definitions)


def test_service_fault_case_is_confined_to_a_private_namespace_and_retained():
    root = Path(__file__).resolve().parents[2]
    play = yaml.safe_load((root / "deploy/ansible/scheduler_message_boundary_diagnostic_v01.yml").read_text())[0]
    tasks = play["tasks"]
    fault = next(t for t in tasks if t.get("register") == "boundary_fault_job")
    negative = next(t for t in tasks if t.get("register") == "boundary_negative_job")
    assert fault["ansible.builtin.command"]["argv"][:7] == [
        "/usr/bin/unshare", "--net", "--", "/usr/sbin/runuser", "-u", "{{ boundary_user }}", "--"]
    assert "--query-error" in negative["ansible.builtin.command"]["argv"]
    retained = next(t for t in tasks if t["name"] == "Save command results privately on the Mac")
    content = retained["ansible.builtin.copy"]["content"]
    assert "'negative_queries': boundary_negative_results" in content
    assert "'fault_queries': boundary_fault_results" in content
    for t in (fault, negative):
        assert t["ignore_errors"] is True
        assert t["async"] == 15
        assert t.get("become_user", play["become_user"]) == "root"


def capture():
    return [
        {"kind": "context", "schema": "ambit.scheduler-message-boundary-diagnostic/v0.1",
         "host": "mgmt", "boot_id": "boot", "object_sha256": "a" * 64},
        {"kind": "frame", "sequence": 1, "monotonic_ns": 300, "direction": "send", "pid": 21,
         "tid": 21, "process_start_ns": 100, "thread_start_ns": 100,
         "message_sha256": "b" * 64, "length": 80, "error": 0},
        {"kind": "frame", "sequence": 2, "monotonic_ns": 310, "direction": "receive", "pid": 10,
         "tid": 12, "process_start_ns": 50, "thread_start_ns": 70,
         "message_sha256": "b" * 64, "length": 80, "error": 0},
        {"kind": "terminal", "observed": 2, "emitted": 2, "lost": 0,
         "read_failures": 0, "write_failures": 0},
    ]


def test_matching_frames_remain_boundary_evidence_not_scheduler_success():
    result = analyze_boundary_records(capture())
    assert result["unique_frame_pairs"] == 1
    assert result["scheduler_outcomes_established"] is False
    assert result["causal_attribution_established"] is False
    assert result["platform_qualified"] is False
    assert result["pairs"][0]["sender"]["process_start_ns"] == 100


def test_distinct_complete_frames_keep_distinct_sender_lifetimes():
    records = capture()
    for seq, direction, pid in ((3, "send", 22), (4, "receive", 10)):
        row = copy.deepcopy(records[1])
        row.update(sequence=seq, direction=direction, pid=pid, tid=pid,
                   process_start_ns=200 if pid == 22 else 50,
                   thread_start_ns=200 if pid == 22 else 50,
                   message_sha256="c" * 64)
        records.insert(-1, row)
    records[-1].update(observed=4, emitted=4)
    assert analyze_boundary_records(records)["unique_frame_pairs"] == 2


def test_empty_capture_is_not_qualified_by_clean_terminal_counters():
    records = capture()
    records = [records[0], dict(records[-1], observed=0, emitted=0)]
    result = analyze_boundary_records(records)
    assert result["unique_frame_pairs"] == 0
    assert result["platform_qualified"] is False


def test_pid_reuse_does_not_erase_retained_process_lifetime():
    records = capture()
    for seq, direction, start in ((3, "send", 200), (4, "receive", 50)):
        row = dict(records[1], sequence=seq, direction=direction,
                   process_start_ns=start, thread_start_ns=start, message_sha256="c" * 64)
        records.insert(-1, row)
    records[-1].update(observed=4, emitted=4)
    pairs = analyze_boundary_records(records)["pairs"]
    assert [row["sender"]["process_start_ns"] for row in pairs] == [100, 200]


def test_repeated_frame_bytes_are_ambiguous_even_with_different_processes():
    records = capture()
    repeated = dict(records[1], sequence=3, pid=22, tid=22)
    records.insert(-1, repeated)
    records[-1].update(observed=3, emitted=3)
    result = analyze_boundary_records(records)
    assert result["unique_frame_pairs"] == 0
    assert result["ambiguous_frame_groups"] == 1


@pytest.mark.parametrize("field", ["lost", "read_failures", "write_failures"])
def test_loss_or_failed_capture_prevents_clean_correspondence_claim(field):
    records = capture()
    records[-1][field] = 1
    with pytest.raises(ValueError, match="incomplete"):
        analyze_boundary_records(records)


def test_send_without_receive_is_not_called_blocked():
    records = capture()
    del records[2]
    records[-1].update(observed=1, emitted=1)
    result = analyze_boundary_records(records)
    assert result["unmatched_sends"] == 1
    assert result["scheduler_outcomes_established"] is False


@pytest.mark.parametrize("mutation", ["sequence", "length", "terminal", "read"])
def test_malformed_or_incomplete_capture_is_rejected(mutation):
    records = capture()
    if mutation == "sequence":
        records[2]["sequence"] = 1
    elif mutation == "length":
        records[2]["length"] = 81
    elif mutation == "terminal":
        records.pop()
    else:
        records[2]["error"] = 1
    with pytest.raises(ValueError):
        analyze_boundary_records(records)


def test_cli_checks_the_input_pin_without_rewriting_capture(tmp_path, capsys):
    path = tmp_path / "capture.jsonl"
    payload = b"".join((json.dumps(row) + "\n").encode() for row in capture())
    path.write_bytes(payload)
    pin = hashlib.sha256(payload).hexdigest()
    assert main([str(path), "--sha256", pin]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["unique_frame_pairs"] == 1
    assert result["platform_qualified"] is False
    assert path.read_bytes() == payload
    path.write_bytes(payload + b"\n")
    with pytest.raises(SystemExit) as exc:
        main([str(path), "--sha256", pin])
    assert exc.value.code == 65


def test_duplicate_json_keys_are_rejected_even_with_matching_file_pin(tmp_path):
    path = tmp_path / "capture.jsonl"
    payload = b'{"kind":"context","kind":"terminal"}\n'
    path.write_bytes(payload)
    with pytest.raises(SystemExit) as exc:
        main([str(path), "--sha256", hashlib.sha256(payload).hexdigest()])
    assert exc.value.code == 65
