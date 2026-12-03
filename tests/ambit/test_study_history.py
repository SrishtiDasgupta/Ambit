from types import SimpleNamespace as NS

from src.ambit.study_history import build_history, measure_history, route_signature
from src.ambit.study_history_mapping import ranked_stage_links
from src.ambit.study_history_noaa import bound_exit, dns_window, summarize_dns, summarize_files
from src.ambit.study_resource_measurements import DNS_WINDOW, resource_measurements


def operation(key, stage, operation, **fields):
    return dict(id=key, stage=stage, actor=fields.pop("actor", "harness"), operation=operation,
                item=None, outcome="success", call=None, job=None, step=None, rank=None, order=None,
                process=None, target=None, parents=[], sources=[], **fields)


def test_history_keeps_failed_jobs_and_one_assignment():
    trial = dict(id="r/agent", state="closed", science="fail", profile="C", block="noaa-02",
                 controller="agent", workload="NOAA", sources=[], coverage={"jobs": {"full": True}},
                 job_verdicts={"1": "fail", "2": "fail"})
    rows = [operation("a", "scheduler", "accept", **{}), operation("b", "scheduler", "accept")]
    rows[0].update(job="1", call="x", scheduler_state="FAILED")
    rows[1].update(job="2", call="y", scheduler_state="FAILED")
    history = build_history(trial, rows, {"x": {"sequence": 1}, "y": {"sequence": 3}}, {}, {})
    assert history["trial"] == "r/agent" and history["science"] == "fail"
    assert [(job["job"], job["science"]) for job in history["jobs"]] == [("1", "fail"), ("2", "fail")]
    assert history["transitions"] == [{"from": "1", "to": "2", "from_science": "fail", "to_science": "fail"}]


def test_route_uses_items_and_acquisition_context_but_ignores_peer():
    definition = ["selection", "preparation"]
    a = dict(status="observed", jobs=[{"selected": {"day1": "archive", "day2": "project"}}],
             preparation=[{"item": "day1", "operation": "acquire", "outcome": "success"}])
    b = dict(a, footprint=["different-connection"])
    c = dict(a, jobs=[{"selected": {"day2": "archive", "day1": "project"}}])
    assert route_signature(a, definition) == route_signature(b, definition)
    assert route_signature(a, definition) != route_signature(c, definition)


def test_distinguishes_pending_uncertain_zero_and_coverage_loss():
    trial = dict(id="r/agent", state="pending", science="unknown", profile="C", block="b",
                 controller="agent", workload="NOAA", sources=[], coverage={}, job_verdicts={})
    prep = operation("copy", "preparation", "copy", actor="login")
    assert build_history(trial, [], {}, {}, {})["status"] == "unstarted"
    assert build_history(dict(trial, state="uncertain"), [prep], {}, {}, {})["status"] == "unresolved"
    closed = dict(trial, state="closed", coverage={"jobs": {"full": True}})
    assert build_history(closed, [prep], {}, {}, {})["status"] == "no-submission"
    assert build_history(dict(closed, coverage={}), [], {}, {}, {})["status"] == "unresolved"


def test_unrelated_dns_name_or_lifetime_cannot_bind_peer(monkeypatch):
    import ipaddress
    import src.ambit.study_history_noaa as reader

    conn = NS(network_namespace_inode=8, entry_boot_ns=100, remote_endpoint=NS(address=b"192.0.2.7"))
    process = dict(pid=42, cgroup=9, exec_boot_ns=75)
    packet = dict(tgid=42, cgroup_id=9, network_namespace_inode=8, query_boot_ns=80, response_boot_ns=90,
                  record_type=1, server_address=ipaddress.ip_address("127.0.0.53").packed,
                  address_family=2, server_port=53)
    monkeypatch.setattr(reader, "parse_query", lambda name: NS(query_name=name, query_type=1))
    monkeypatch.setattr(reader, "project_dynamic_dns_record", lambda *args: NS(answers=[NS(address=b"192.0.2.7")]))
    packets = [NS(**packet, query_payload=b"unrelated.example"),
               NS(**dict(packet, query_boot_ns=12), query_payload=b"archive.example"),
               NS(**dict(packet, network_namespace_inode=4), query_payload=b"archive.example"),
               NS(**packet, query_payload=b"archive.example"),
               NS(**dict(packet, response_boot_ns=100), query_payload=b"archive.example"),
               NS(**dict(packet, response_boot_ns=101), query_payload=b"archive.example")]
    records = dns_window(packets, conn, process, "archive.example", 19)
    assert [row["record"] for row in records] == [4, 5]
    assert records[0]["connected_peer_record"] == 19


def test_dns_counts_keep_failed_sends_and_deduplicate_shared_connection_windows():
    records = [dict(record=n, kind=kind) for n, kind in enumerate(
        ("wire_query", "response", "failed_send", "wire_query", "response"), 1)]
    witness = dict(process={"host": "login", "boot": "1"}, source_sha256="dns-pin", packets=records)
    counts = summarize_dns([witness, dict(witness, packets=records[1:])], complete=True)
    assert (counts["queries_total"], counts["responses_total"], counts["failed_sends_total"]) == (2, 2, 1)
    assert counts["total"] == 5
    partial = summarize_dns([witness], complete=False)
    assert partial["queries_observed"] == 2 and partial["queries_total"] is None


def test_shared_resource_projection_preserves_window_coverage_and_policy_gating():
    from src.ambit.attributed_analysis import summarize

    values, trials = {}, {}
    source = {"source": "native.tar.gz", "pointer": ""}
    for profile, status, total in (("D", "complete", 0), ("C", "partial", None)):
        trial = dict(id=profile, profile=profile, state="closed", science="pass", block="noaa-02",
                     workload="NOAA", population="assigned-study", policy_valid=profile == "D",
                     policy_status="verified" if profile == "D" else "unresolved", sources=[])
        footprint = dict(resources={"dns": dict(window=DNS_WINDOW, status=status, covered=[],
                          expected=[] if profile == "D" else ["query-window"], sources=[source],
                          counts={"queries_observed": 0 if profile == "D" else 3, "queries_total": total})})
        trials[profile] = trial
        values[profile] = resource_measurements(trial, footprint)
    measure = "login_dns_queries"
    verified, partial = values["D"][measure], values["C"][measure]
    assert verified["total"] == 0 and verified["window"] == DNS_WINDOW
    assert partial["subtotal"] == 3 and partial["total"] is None
    assert partial["coverage"]["sources"] == [source]
    assert partial["coverage"]["unavailable"] == ["query-window"]
    contrast, = summarize(trials, values, [measure])
    assert contrast["deltas"]["D-C"]["point"] is None
    assert contrast["deltas"]["D-C"]["policy_blockers"] == {"C": ["unresolved"]}
    assert resource_measurements(dict(trials["D"], workload="heat"), {})[measure]["total"] is None
    assert resource_measurements(dict(trials["D"], state="pending"), {})[measure]["total"] is None


def test_reused_pid_does_not_cross_rank_lifetimes():
    argv = (b"python", b"work.py")
    a = NS(tgid=21, cgroup_id=2, observed_argv=argv, boot_ns=15)
    b = NS(tgid=21, cgroup_id=6, observed_argv=argv, boot_ns=48)
    intervals = {21: [(10, 30, (7, 0, 0)), (40, 60, (8, 0, 0))]}
    exits = {(21, 2, 30): 3, (21, 6, 60): 9}
    assert bound_exit(21, 52, (8, 0, 0), argv, [a, b], intervals, exits) == (b, 60, 9)
    assert bound_exit(21, 52, (7, 0, 0), argv, [a, b], intervals, exits) is None


def test_noaa_connect_count_and_witnessed_transfer_have_independent_coverage():
    from src.ambit.study_history_noaa import worker_network_counts

    operations = [{"connection_record": 7, "transfer_records": [{"record": 1}, {"record": 2}]},
                  {"connection_record": 9, "transfer_records": []}]
    row = dict(unit="12/0", process={"host": "h", "boot": "boot"}, peer_operations=operations,
               source_sha256={"network-connect/events.raw": "pin"})
    # One connect can own multiple sends and receives.
    assert worker_network_counts([row], complete=True, require_transfer=True)["connections_total"] == 1
    assert worker_network_counts([row], complete=True, require_transfer=False)["connections_total"] == 2
    unknown = worker_network_counts([row], complete=False, require_transfer=True)
    assert (unknown["connections_observed"], unknown["connections_total"]) == (1, None)
    assert worker_network_counts([], complete=True, require_transfer=False)["connections_total"] == 0


def test_noaa_delayed_archive_accepts_only_individually_closed_clean_channels():
    from src.ambit.study_history_noaa import worker_channels

    names = ("process", "success", "filesystem", "network-connect", "network-transfer")
    native = {n: dict(status="clean") for n in names}
    native["network-transfer"]["status"] = "incomplete"
    saved = {n: dict(stream_id=n, archive_terminal_sha256=n) for n in names}
    terminal = dict(setup_ready=True, raw_sources_finalized=True, budget_exceeded=False,
                    errors=[], collector_failures={}, stop_reason="requested",
                    collector_exit_codes=dict.fromkeys(names, 0),
                    storage=dict(archive_publication_complete_for_closed_streams=False, errors=[],
                                 recording_readers={n: dict(forced=False, returncode=0) for n in names},
                                 archive_terminal_receipts={}))
    assert worker_channels(terminal, native, saved, names) == set(names[:-1])
    assert worker_channels(terminal, native, saved, ("process", "success")) == {"process", "success"}
    terminal["storage"]["archive_terminal_receipts"]["process"] = dict(stream_id="wrong", terminal_sha256="process")
    assert "process" not in worker_channels(terminal, native, saved, names)
    terminal["storage"]["recording_readers"]["success"]["forced"] = True
    assert "success" not in worker_channels(terminal, native, saved, names)
    terminal["raw_sources_finalized"] = False
    assert not worker_channels(terminal, native, saved, names)


def test_worker_executable_lifetime_needs_one_rank_owned_exec_and_exit():
    from src.ambit.study_history_noaa import worker_image

    task, argv = (12, 0, 3), (b"python", b"worker.py")
    exe = NS(tgid=21, cgroup_id=2, observed_argv=argv, boot_ns=15, sequence=4)
    intervals = {21: [(10, 30, task), (42, 78, (13, 0, 3))]}
    exits = {(21, 2, 30): 9}
    assert worker_image(task, argv, intervals, [exe], exits, 1, 95) == (exe, 30, 9)
    assert worker_image((13, 0, 3), argv, intervals, [exe], exits, 1, 95) is None
    assert worker_image(task, argv, intervals, [exe], {}, 1, 95) is None
    other = NS(tgid=21, cgroup_id=2, observed_argv=(b"other",), boot_ns=23, sequence=5)
    assert worker_image(task, argv, intervals, [exe, other], exits, 1, 95) is None
    assert worker_image(task, argv, intervals, [exe, exe], exits, 1, 95) is None


def test_image_proxy_queries_keep_native_namespace_and_process_scope():
    from src.ambit.study_history_noaa import image_proxy_operations
    from src.ambit.schemas.network_sensor_records import NetworkOperation as Op, NetworkTransport

    peer = NS(address=b"127.0.0.1", port=18382)
    def record(ns, op, pid=21, begin=20):
        return NS(tgid=pid, cgroup_id=2, network_namespace_inode=ns, transport=NetworkTransport.TCP,
                  remote_endpoint=peer, socket_cookie=7, result_errno=0, operation=op, entry_boot_ns=begin,
                  exit_boot_ns=begin+1, bytes_transferred=5 if op == Op.RECEIVE else 0)
    connects = [(1, record(10, Op.CONNECT)), (2, record(11, Op.CONNECT)), (3, record(10, Op.CONNECT, pid=99)),
                (4, record(10, Op.CONNECT, begin=70))]
    transfers = [(8, record(11, Op.RECEIVE, begin=24))]
    rows = image_proxy_operations(21, 2, 15, 40, connects, transfers)
    assert [(op["connection_record"], op["network_namespace_inode"], len(op["transfer_records"])) for op in rows] == [
        (1, 10, 0), (2, 11, 1)]


def test_stage_link_uses_witnessed_mount_and_commit():
    mount = dict(id=9, mode=["ro"], type="nfs4", device="0:4", source="server:/export/run/stage")
    view = dict(staged=mount, mount_namespace_inode=17)
    commit = dict(path="/run/stage/day.nc", inode=8, sha256="pin")
    source = NS(record=lambda a: view if "view" in a["member"] else commit)
    preparation = dict(id="a", call="prep", operation="acquire", actor="login", item="day", outcome="success",
                       digest="pin", sources=[dict(member="stage/staged-object.json")])
    target = dict(path="/job-inputs/day.nc", inode=8, matches_worker_view=True,
                  mount_id=9, mount_namespace_inode=17, device=[0, 4])
    opened = dict(id="b", operation="staged-open", outcome="success", item="day", target=target,
                  sources=[dict(member="call/work/view-1.json")])
    calls = {"prep": {"sequence": 1}, "submit": {"sequence": 3}}
    assert len(ranked_stage_links(source, [preparation], [opened], calls, "submit", "/run/stage")) == 1
    target["mount_namespace_inode"] = 22
    assert ranked_stage_links(source, [preparation], [opened], calls, "submit", "/run/stage") == []


def test_file_observables_count_occurrences_once_and_real_repeats_twice():
    opened = [dict(record=n, success=True, object=["host", "boot", 1, 2, 0, 3, 4]) for n in (1, 2)]
    witness = dict(process=dict(host="host", boot="boot", exec=5, pid=3), source_sha256="pin", opens=opened)
    values = summarize_files([witness, witness], complete=True)
    assert (values["N"], values["D"], values["B"], values["R"]) == (2, 1, 0, 1)
    assert values["successful_total"] == 2
    assert summarize_files([], complete=True)["successful_total"] == 0
    assert summarize_files([witness], complete=False)["successful_total"] is None


def test_withholding_worker_network_changes_zero_to_unknown():
    spec = dict(stage="workload", actors=["worker"], operation="proxy-connect", outcomes=["observed"],
                unit="occurrence", item="item", context="context", coverage="science_sockets")
    trial = dict(sources=[], coverage={"science_sockets": dict(full=True, expected=["1/0"],
                 covered=["1/0"], unavailable=[], sources=[])})
    assert measure_history([], trial, {"proxy": spec}, [], set())["proxy"]["total"] == 0
    assert measure_history([], trial, {"proxy": spec}, [], {"worker-network"})["proxy"]["total"] is None


def test_trajectory_retry_keeps_job_verdict_and_binds_only_the_checked_output():
    from src.ambit.study_history_mapping import trajectory_job

    source = {"source": "qualification.json", "pointer": "/cases/0"}
    files = {"per.dat": {"sha256": "a" * 64}, "mean.dat": {"sha256": "b" * 64}}
    scientific = {"passed": True, "per_sha256": "a" * 64, "aggregate_sha256": "b" * 64}
    jobs = [dict(job="1", kind="analyze", online={"scientific_result": "fail"}, files={}),
            dict(job="2", kind="produce", online={"scientific_result": "intermediate"}, files={}),
            dict(job="3", kind="analyze", online={"scientific_result": "pass"}, files=files)]
    case = dict(route="deferred", science=scientific, workspace_complete=True, jobs=jobs)

    def projected(index):
        job = jobs[index]
        accepted = {"sources": [dict(source, pointer=f"/cases/0/jobs/{index}")]}
        return trajectory_job(NS(record=lambda _: job), job["job"], [], accepted, case, source)

    results = [projected(i) for i in range(3)]
    assert [r["science"] for r in results] == ["fail", "intermediate", "pass"]
    assert [r["histogram_check"] for r in results] == [None, None, scientific]
    jobs[0]["online"] = {}
    assert projected(0)["science"] == "unknown"
    jobs[-1]["files"] = {"per.dat": files["per.dat"]}
    assert projected(2)["histogram_check"] is None


def test_trajectory_history_keeps_named_open_errors_separate_from_successful_use():
    from src.ambit.study_history_mapping import trajectory_job
    from src.ambit.trajectory_controls import FRAME

    source = {"source": "qualification.json", "pointer": "/cases/0/jobs/0"}
    job = dict(job="15078", kind="analyze", online={"scientific_result": "fail"},
               coverage={"complete": True})
    missing = dict(id="missing-frame", operation="open", item=FRAME, outcome="failed",
                   rank=0, mode="read", target={"result": -2})
    other = dict(missing, id="missing-library", item="/lib/unrelated.so")
    view = trajectory_job(NS(record=lambda _: job), job["job"], [missing, other],
                          {"sources": [source]}, {}, None)
    assert view["open_attempts"] == [
        {"row": "missing-frame", "rank": 0, "mode": "read", "outcome": "failed", "result": -2}]
    assert view["items"]["trajectory"] == []
    assert view["use"] == {"trajectory": []}
