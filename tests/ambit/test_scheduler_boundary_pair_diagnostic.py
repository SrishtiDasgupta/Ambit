"""Two-host diagnostic joins must not merge clocks, PIDs or local sequence IDs."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest
import yaml

from src.ambit.scheduler_boundary_pair_diagnostic import analyze_boundary_pair, main
from tests.ambit.test_scheduler_service_boundary_diagnostic import service_capture


def split_capture():
    rows = service_capture()
    outputs = []
    for client in (True, False):
        context = dict(rows[0], schema="ambit.scheduler-message-boundary-diagnostic/v0.4",
                       bpf_sha256="d" * 64,
                       host="login" if client else "mgmt", boot_id="boot-C" if client else "boot-S",
                       capture_role="client-only" if client else "combined",
                       service_pid=0 if client else 10)
        events = copy.deepcopy([r for r in rows[1:-1] if (r["pid"] != 10) == client])
        mapping = {r["sequence"]: n for n, r in enumerate(events, 1)}
        for r in events:
            for field in ("sequence", "call_id", "connection_id", "request_id", "service_call_id"):
                if r.get(field):
                    r[field] = mapping[r[field]]
            # Client PID deliberately equals the daemon PID on a different host.
            if client and r["pid"] == 21:
                r.update(pid=10, tid=10, process_start_ns=10, thread_start_ns=10)
            r["monotonic_ns"] += 10**14 if client else 10**9
        terminal = dict(rows[-1], observed=len(events), emitted=len(events))
        outputs.append([context, *events, terminal])
    return outputs


def test_cross_host_join_uses_local_lifetimes_and_request_bytes_not_pid_or_clock():
    client, service = split_capture()
    result = analyze_boundary_pair(client, service)
    decision, = result["service_responses"]
    assert decision["client_pid"] == 10
    assert decision["client_identity"]["host"] == "login"
    assert decision["service_identity"]["host"] == "mgmt"
    assert decision["delivery"] == "client-receive-observed"
    assert decision["return_code"] == 0
    assert result["unresolved_client_exchanges"] == 0
    assert result["platform_qualified"] is False
    assert result["causal_attribution_established"] is False
    assert client[0]["service_pid"] == 0


@pytest.mark.parametrize("mutation", ["loss", "client-loss", "same-boot", "same-host", "wrong-library", "wrong-bpf", "wrong-role", "old-schema"])
def test_pair_rejects_incomplete_or_incompatible_endpoints(mutation):
    client, service = split_capture()
    if mutation == "loss":
        service[-1]["lost"] = 1
    elif mutation == "client-loss":
        client[-1]["lost"] = 1
    elif mutation == "same-boot":
        service[0]["boot_id"] = client[0]["boot_id"]
    elif mutation == "same-host":
        service[0]["host"] = client[0]["host"]
    elif mutation == "wrong-library":
        service[0]["object_sha256"] = "f" * 64
    elif mutation == "wrong-bpf":
        service[0]["bpf_sha256"] = "f" * 64
    elif mutation == "wrong-role":
        client[0]["capture_role"] = "combined"
    else:
        client[0]["schema"] = "ambit.scheduler-message-boundary-diagnostic/v0.3"
    with pytest.raises(ValueError):
        analyze_boundary_pair(client, service)


def test_missing_request_match_stays_unresolved_even_with_matching_reply():
    client, service = split_capture()
    next(r for r in service if r.get("direction") == "receive")["message_sha256"] = "f" * 64
    result = analyze_boundary_pair(client, service)
    assert result["service_responses"] == []
    assert result["unresolved_client_exchanges"] == 1


def test_repeated_remote_request_is_not_selected_by_timing_or_equal_reply():
    client, service = split_capture()
    repeated = copy.deepcopy(service[1:-1])
    offset = len(repeated)
    for row in repeated:
        for field in ("sequence", "call_id", "request_id", "service_call_id"):
            if row.get(field):
                row[field] += offset
        row["monotonic_ns"] += 1000
    service[-1].update(observed=2 * offset, emitted=2 * offset)
    service[-1:-1] = repeated
    result = analyze_boundary_pair(client, service)
    assert result["service_responses"] == []
    assert result["ambiguous_request_groups"] == 1
    assert result["unresolved_service_requests"] == 2


def test_unsupported_response_never_becomes_success_on_the_remote_endpoint():
    client, service = split_capture()
    for r in service:
        if r.get("response_type") == 8001:
            r.update(response_type=2050, code_valid=0, return_code=0)
            if r["kind"] == "frame":
                r.update(wire_code_valid=0, wire_code=0)
    result = analyze_boundary_pair(client, service)
    assert result["service_responses"] == []
    assert result["unresolved_client_exchanges"] == 1


def test_returned_nonzero_code_does_not_mean_permission_denied():
    client, service = split_capture()
    for r in service:
        if r.get("code_valid"):
            r["return_code"] = 2017
            if r.get("wire_code_valid"):
                r["wire_code"] = 2017
    decision, = analyze_boundary_pair(client, service)["service_responses"]
    assert decision["status"] == "service-reported-nonzero"
    assert decision["permission_decision"] == "not-classified"


def test_different_reply_retains_service_code_but_not_confirmed_delivery():
    client, service = split_capture()
    next(r for r in client if r.get("direction") == "receive")["message_sha256"] = "f" * 64
    result = analyze_boundary_pair(client, service)
    decision, = result["service_responses"]
    assert decision["return_code"] == 0
    assert decision["delivery"] == "unknown"
    assert result["unconfirmed_reply_deliveries"] == 1


def test_pair_cli_binds_both_raw_files_and_does_not_rewrite_them(tmp_path, capsys):
    paths, raws, pins = [], [], []
    for name, rows in zip(("client", "service"), split_capture()):
        raw = "".join(json.dumps(r) + "\n" for r in rows).encode()
        path = tmp_path / (name + ".jsonl")
        path.write_bytes(raw)
        paths.append(path); raws.append(raw); pins.append(hashlib.sha256(raw).hexdigest())
    args = [str(paths[0]), str(paths[1]), "--client-sha256", pins[0], "--service-sha256", pins[1]]
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["source_sha256"] == dict(client=pins[0], service=pins[1])
    assert [p.read_bytes() for p in paths] == raws
    paths[1].write_bytes(raws[1] + b"\n")
    with pytest.raises(SystemExit) as exc:
        main(args)
    assert exc.value.code == 65


def test_client_only_scope_is_enabled_without_a_fake_service_pid():
    root = Path(__file__).resolve().parents[2]
    native = root / "src/ambit/sensors/scheduler_diagnostic"
    assert "!cfg->enabled" in (native / "message_boundary.bpf.c").read_text()
    assert '"--client-only"' in (native / "message_boundary.c").read_text()


def test_two_host_launch_requires_both_ready_and_keeps_per_host_outputs():
    root = Path(__file__).resolve().parents[2]
    play = yaml.safe_load((root / "deploy/ansible/scheduler_message_boundary_diagnostic_v01.yml").read_text())[0]
    assert "ambit_boundary_separate_hosts" in play["hosts"]
    assert play["strategy"] == "linear"
    assert "inventory_hostname" in play["vars"]["boundary_local"]
    launch = next(t for t in play["tasks"] if t.get("register") == "boundary_queries")
    assert "boundary_queries_allowed" in str(launch["when"])
    assert "hostvars" in play["vars"]["boundary_queries_allowed"]
    assert "white-lion-mgmt" in play["vars"]["boundary_queries_allowed"]
    assert "white-lion-login" in play["vars"]["boundary_queries_allowed"]
