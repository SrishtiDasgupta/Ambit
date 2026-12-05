from pathlib import Path
import json

import pytest


def test_e1_subscribes_only_to_write_returns_and_preserves_receipt_join():
    sensor = Path("src/ambit/sensors/process_lifecycle/successful_exec_identity_v01.bpf.c").read_text()
    collector = Path("src/ambit/sensors/process_lifecycle/successful_exec_collector_v01.c").read_text()
    assert 'SEC("tracepoint/syscalls/sys_exit_write")' in sensor
    assert 'SEC("raw_tracepoint/sys_exit")' not in sensor
    body = sensor.split("int on_sbatch_write_exit(", 1)[1].split('SEC("', 1)[0]
    assert "struct trace_event_raw_sys_exit *context" in body
    assert "context->ret" in body
    assert "bpf_map_lookup_elem(&ambit_sbatch_writes, &tid)" in body
    assert "bpf_map_delete_elem(&ambit_sbatch_writes, &tid)" in body
    assert "bpf_program__attach(program)" in collector


def test_p1_control_refuses_a_runtime_change_and_missing_witness(tmp_path, monkeypatch):
    from src.ambit.isc_e1_live_plan import HISTORICAL, P1, P1_STAGE, PREVIOUS_SESSION, STAGE, freeze, pin

    review = tmp_path / "review"
    review.mkdir()
    contract = tmp_path / "contract.json"
    contract.write_text("{}")
    (review / "contract.sha256").write_text(f"{pin(contract)}  {contract}\n")
    (review / "native_qualification.json").write_text(json.dumps(dict(contract_sha256=pin(contract), hosts=[])))
    with pytest.raises(ValueError, match="qualification"):
        freeze(tmp_path, review, tmp_path / "control.py", P1)

    host = "white-lion-login"
    monkeypatch.setattr("src.ambit.isc_e1_live_plan.HOSTS", {host})
    (review / "native_qualification.json").write_text(json.dumps(dict(contract_sha256=pin(contract),
        hosts=[dict(host=host, passed=True)],
        artifact_sha256={"successful_exec_e1.bpf.o": "a"*64, "successful_exec_e1": "b"*64})))
    (tmp_path / STAGE).mkdir()
    (tmp_path / STAGE / "runtime.pyz").write_bytes(b"other runtime")
    (tmp_path / f"{STAGE}-{host}.json").write_text(json.dumps({"artifacts": {"runtime.pyz": "c"*64}}))
    for label in (P1_STAGE, HISTORICAL, PREVIOUS_SESSION):
        (tmp_path / f"{label}-{host}.json").write_text("{}")
    with pytest.raises(ValueError, match="P1 runtime differs"):
        freeze(tmp_path, review, tmp_path / "control.py", P1)


def test_p1_micro_schedule_preserves_off_full_order_without_reusing_p0():
    from src.ambit.isc_perf_micro_schedule import fixed_cells

    p1 = fixed_cells("p1")
    assert p1 == [("white-lion-login", "off"), ("white-lion-login", "full"),
                  ("white-lion-node4", "full"), ("white-lion-node4", "off")]
    assert [cell for cell in fixed_cells("p0") if cell[1] in ("off", "full")] == p1
    with pytest.raises(ValueError):
        fixed_cells("unknown")


def test_p1_replay_requires_five_hosts_with_the_original_burst_and_scoped_negatives():
    from src.ambit.isc_perf_e1 import check_native

    hosts = ["white-lion-login", *(f"white-lion-node{n}" for n in range(4, 8))]
    observations = [dict(host=host, passed=True, verified_execs=33, verified_sbatch_first_writes=32,
                         stdout_scope_negative_verified=True) for host in hosts]
    check_native(observations)
    for changed in (observations[:-1], [observations[0], *observations], [dict(observations[0],
        verified_sbatch_first_writes=31), *observations[1:]], [dict(observations[0],
        stdout_scope_negative_verified=False), *observations[1:]]):
        with pytest.raises(ValueError, match="native"):
            check_native(changed)


def test_write_return_perf_fd_must_identify_the_owned_program_and_exact_tracepoint():
    from src.ambit.isc_perf_report import check_programs

    program = dict(id=14, type=5, name="on_sbatch_write", tag="ab")
    att = dict(prog_id=14, event="sys_exit_write", fd_type="tracepoint", fd=9, pid=23)
    state = dict(programs=[program], links=[], tracepoint_fds=[att])
    assert check_programs({"success": state}, []) == {"success": ["ab"]}
    for changed in (dict(att, event="sys_enter_write"), dict(att, prog_id=15), dict(att, fd_type="kprobe")):
        with pytest.raises(ValueError):
            check_programs({"success": dict(state, tracepoint_fds=[changed])}, [])
