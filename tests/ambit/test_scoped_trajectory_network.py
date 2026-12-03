from copy import deepcopy

import pytest

from src.ambit.trajectory_rank_evidence import NETWORK_STREAMS, loss_examples, summarize


def test_transfer_loss_requires_every_omission_and_consistent_accounting():
    health = dict(events_written=19, kernel_operations_observed=19, ring_events_submitted=19,
                  syscall_entries_observed=19, syscall_exits_observed=19, userspace_events_received=19,
                  pending_update_failures=1, runtime_status=0, ring_reservation_failures=0,
                  abi_records_rejected=0, userspace_write_failures=0, pending_misses=0,
                  disposition="detected-incomplete")
    details = ("detail_capture_failures=1 entry_capture_failures=0 join_misses=0 peer_resolution_misses=0 "
               "detail_missing_socket=0 detail_missing_cookie=0 detail_missing_namespace=0 detail_unsupported_family=0 "
               "detail_unsupported_socket_type=1 detail_map_update_failures=0 peer_connected_state_misses=0 "
               "peer_user_read_failures=0 peer_endpoint_parse_failures=0")
    log = ("collector: loss-detail " + details + "\ncollector: unsupported-type family=10 type=3 protocol=58 "
           "operation=5 tgid=6 tid=6 cgroup_id=7 entry_boot_ns=8\n"
           "collector: unsupported-type-summary total=1 reported=1 unreported=0")
    assert loss_examples(health, log, 19)[0]["tgid"] == 6
    for broken in [log.replace("unreported=0", "unreported=1"), log.replace("join_misses=0", "join_misses=1"),
                   log.replace("tgid=6 ", ""), log.replace("type=3 ", "type=3 extra=1 ")]:
        assert loss_examples(health, broken, 19) is None
    assert loss_examples(dict(health, ring_reservation_failures=1), log, 19) is None
    assert loss_examples(health, log, 18) is None


def test_rank_subtotal_keeps_partial_denominator_and_rejects_shared_records():
    sources = {name: dict(records=[], exact=True) for name, _ in NETWORK_STREAMS}
    first = dict(host="worker", boot="boot1", job="42", sources=sources)
    second = deepcopy(first)
    first["sources"]["network-transfer"]["records"].append(dict(record=17, operation="send", errno=0))
    second["sources"]["network-transfer"]["exact"] = False
    host = {name: dict(stream=name, host_exact=name != "network-transfer") for name, _ in NETWORK_STREAMS}
    result = dict(run="trial", profile="A", windows=[first, second], hosts={"worker": host})
    row = summarize(result)
    transfer = row["counts"]["network-transfer"]
    assert (transfer["observed"], transfer["exact_windows"], transfer["expected_windows"], transfer["host_exact"]) == (1, 1, 2, 0)
    assert row["counts"]["network-dns"]["observed"] == 0
    assert row["counts"]["network-dns"]["exact_windows"] == 2
    assert row["job_observed"]["42"]["network-transfer"] == 1
    second["sources"]["network-transfer"]["records"].append(dict(record=17, operation="send", errno=0))
    with pytest.raises(ValueError, match="more than one scientific rank"):
        summarize(result)


def test_missing_rank_is_kept_in_network_denominator():
    sources = {name: dict(records=[], exact=True) for name, _ in NETWORK_STREAMS}
    result = dict(run="trial", profile="C", hosts={}, unresolved_windows=[dict(job="4", rank=1, reason="missing")],
                  windows=[dict(job="4", rank=0, sources=sources)])
    row = summarize(result)
    assert row["counts"]["network-dns"]["expected_windows"] == 2
    assert row["counts"]["network-dns"]["exact_windows"] == 1
    assert row["counts"]["network-dns"]["observed"] == 0


def test_rank_evidence_keeps_uncollected_trials_and_excludes_them_from_counts(tmp_path):
    import json
    from src.ambit.trajectory_rank_evidence import publish_study

    states = ["pending", "unstarted", "open", "unresolved-start"]
    slots = [dict(id=f"trial-{p}/agent", profile=p, raw=None) for p in "ABCD"]
    study = dict(schema="ambit.study-population/v1", workflow="lammps-lj-pair-histogram/v1", interface="test",
                 campaign="test", blocks=[dict(id="01", slots=slots)])
    trials = {s["id"]: dict(state=state) for s, state in zip(slots, states)}
    out = tmp_path / "rank-evidence"
    publish_study(tmp_path, study, {}, "a" * 64, trials, out)
    network = json.loads((out / "rank-network/summary.json").read_bytes())
    paths = json.loads((out / "pathnames.json").read_bytes())
    assert [row["state"] for row in network["trials"]] == states
    assert all("counts" not in row for row in network["trials"])
    assert all(row["state"] == state and "windows" not in row
               for row, state in zip(paths["trials"].values(), states))


def test_partial_pathname_recount_discloses_missing_rank(tmp_path, monkeypatch):
    import json
    from src.ambit import trajectory_rank_evidence as reader

    run = "trial-A"
    slots = [dict(id=f"trial-{p}/agent", profile=p, raw={} if p == "A" else None) for p in "ABCD"]
    study = dict(schema="ambit.study-population/v1", workflow="lammps-lj-pair-histogram/v1",
                 interface="test", campaign="test", blocks=[dict(id="01", slots=slots)])
    trials = {s["id"]: dict(state="pending" if s["raw"] is None else "closed") for s in slots}
    missing = [dict(job="4", rank=1, reason="missing")]
    sources = {name: dict(records=[], exact=True) for name, _ in NETWORK_STREAMS}
    network = dict(run=run, profile="A", hosts={}, unresolved_windows=missing,
                   windows=[dict(job="4", rank=0, host="worker", sources=sources)])
    row = dict(host="worker", job="4", rank=0, failed=2, enoent=1, unnamed_failed=0)
    monkeypatch.setattr(reader, "replay_trial", lambda *args: network)
    monkeypatch.setattr(reader, "audit_pathnames", lambda *args: dict(admission_sha256="b"*64, covered_ranks=[row]))
    out = tmp_path / "rank-evidence"
    reader.publish_study(tmp_path, study, {}, "a" * 64, trials, out)
    paths = json.loads((out / "pathnames.json").read_bytes())
    assert paths["windows"] == 1 and paths["expected_windows"] == 2 and paths["failed_opens"] == 2
    assert paths["trials"][run]["unresolved_windows"] == missing
