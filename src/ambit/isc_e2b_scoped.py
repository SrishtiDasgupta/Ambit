"""Orchestrate the reviewed E2b schedule through the F2 scoped operator."""
from __future__ import annotations

import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from . import isc_e2_campaign as prior
from .isc_e2_cloud import E3_HOSTS
from .isc_e2_report import allocation, questions
from .isc_d3_campaign import collector_delta
from .isc_perf_p3b import steal
from .isc_scope_acceptance import archive_closure
from .isc_e2b_stats import calibrate

WORK = Path("temp/isc-e2b-208")
LAYOUT = Path("temp/isc-e2b")
DEST = Path("review/isc27_v4/stage_g/e2b")
F2 = Path("review/isc27_v4/stage_f2/release.json")
HOSTS = dict(noaa=(1, 2, 3, 4), lammps=(1, 2, 4, 5), gr4j=(1,))
DEFAULT_CHANNELS = {"process", "success", "filesystem", "network-connect", "network-dns"}
PILOT_UNITS = {"gr4j": 10, "noaa": 25000, "lammps": 200}


def load(path: Path) -> dict:
    return json.loads(path.read_bytes())


def save(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(value, stream, sort_keys=True, indent=2, allow_nan=False)
            print(file=stream)
            stream.flush()
            os.fsync(stream.fileno())
            os.link(temporary, path)
        finally:
            temporary.unlink()


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def binding() -> dict:
    result = load(WORK / "qualification-and-run-binding.json")
    if result["release_sha256"] != sha(F2):
        raise ValueError("the bound F2 release changed")
    for filename, key in (("e1-208-review.json", "e1_review_sha256"),
                          ("isc-transit-f12-review.json", "chain_review_sha256"),
                          ("draft-primary-schedule.json", "schedule_sha256")):
        if sha(WORK / filename) != result["custody"][key]:
            raise ValueError(f"{filename}: qualification or schedule pin changed")
    return result



def platform() -> dict:
    qualified = binding()
    s1 = load(WORK / "s1-01-208-review.json")
    baseline = load(F2.with_name("answers.json"))["rows"]

    def outcomes(rows):
        return {(row["question"], row["view"]): (row["score"], row["label"]) for row in rows}

    original = [row for row in baseline if row["scenario"] == "S1" and row["run_id"].endswith("-01/s1-01")]
    if not s1["qualified"] or not original or outcomes(original) != outcomes(s1["answers"]):
        raise ValueError("the fresh S1 outcome differs from the frozen F2 slot")
    layout = prior.live_layout(f"probe-{time.time_ns()}", LAYOUT)
    previous = {row["host"]: row for row in load(F2.with_name("slurm_conf_current.json"))["rows"]}
    native = load(F2)["native_artifacts_by_canary_host"]
    e1 = load(WORK / "e1-208-review.json")["captures"]
    chain = {host: json.loads(load(WORK / f"isc-transit-f12-{host}.json")["stdout"])
             for host in prior.HOSTS[:4]}
    hosts, diff = {}, {}
    for host in prior.HOSTS:
        live = load(WORK / "fingerprint" / f"{host}.json")
        nova = layout["hosts"][host]
        if (live["server_id"], live["vcpus"]) != (nova["id"], nova["flavor"]["vcpus"]):
            raise ValueError(f"{host}: Nova differs from the guest identity")
        expected = native.get(host, native["white-lion-node1"])
        for profile in live["artifacts_sha256"].values():
            if any(expected[name] != digest for name, digest in profile.items()):
                raise ValueError(f"{host}: measured observer artifact bytes changed")
        prior_context = live.pop("f2_runtime_context")
        prior_identity = prior_context.get("context", {}).get("payload", {})
        same_boot = {}
        for control, captures in (("e1", e1), ("s3", chain)):
            if host in captures:
                same_boot[control] = captures[host]["terminal"]["boot_id"] == live["boot_id"]
        current_s1 = json.loads(load(WORK / f"s1-s1-01-208-result-{host}.json")["stdout"]) if host in prior.HOSTS[:5] else None
        if current_s1:
            same_boot["s1"] = current_s1["terminal"]["boot_id"] == live["boot_id"]
        if not all(same_boot.values()):
            raise ValueError(f"{host}: an applicable current-platform qualification came from another boot")
        diff[host] = dict(
            kernel=dict(f2=prior_identity.get("kernel_release"), current=live["kernel"]),
            btf_sha256=dict(f2=prior_identity.get("btf_sha256"), current=live["btf_sha256"]),
            slurm_conf_sha256=dict(f2=(previous.get(host) or {}).get("sha256"), current=live["slurm_conf_sha256"]),
            bpf_objects_equal=True,
            f2_package_versions=None,
            package_versions_note="Full package manifest unavailable in the F2 freeze.",
            f2_btf_context_sha256=prior_context.get("context_sha256"),
            qualification_boot_matches=same_boot,
        )
        hosts[host] = dict(live, hostId=nova["hostId"])
    artifact = dict(hosts=hosts, diff=diff, placement=layout, release_sha256=qualified["release_sha256"],
                    qualification=dict(e1_sha256=sha(WORK / "e1-208-review.json"),
                    s3_sha256=sha(WORK / "isc-transit-f12-review.json"),
                    s1_sha256=sha(WORK / "s1-01-208-review.json"),
                    s1_job_id=s1["run"]["job_id"], s1_frozen_outcomes_match=True))
    save(DEST / "platform-fingerprint.json", artifact)
    return artifact


def launch(hosts: tuple[str, ...], play: Path, arguments: dict, log: Path) -> int:
    with log.open("xb") as stream:
        return subprocess.run(
            ["./deploy/ansible/run_white_lion_ansible.sh", str(play), "-e", json.dumps(arguments)],
            env=dict(os.environ, AMBIT_ANSIBLE_LIMIT=",".join(hosts)), stdout=stream, stderr=subprocess.STDOUT,
        ).returncode


def reservation(action: str, series: Path) -> None:
    rc = launch(tuple(prior.HOSTS[:1]), Path("deploy/ansible/isc_e2_reservation.yml"),
                dict(reservation_action=action, reservation_minutes=2160), series / f"reservation-{action}.log")
    if rc:
        raise RuntimeError(f"reservation {action} failed: {series}")


def verify_arm(row: dict, hosts: tuple[str, ...], *, f23: dict | None = None) -> list[dict]:
    results = row["hosts"]
    problems = []
    ordinary = results.get(hosts[0], {}).get("ordinary") or {}
    job = ordinary.get("job")
    row["ordinary"] = ordinary
    for host in hosts:
        record = results.get(host, {})
        if record.get("job") != job or not all((record.get(phase) or {}).get("gate", {}).get("job") == job
                                             for phase in ("before", "after")):
            problems.append(dict(host=host, issue="missing job match or fenced endpoint probes"))
        target = ((record.get("release") or {}).get("capture_profile") or {}).get("capture_cgroup")
        if target:
            relative = Path(target).relative_to("/sys/fs/cgroup")
            for phase in ("before", "after"):
                cgroups = (record.get(phase) or {}).get("cgroup", "").splitlines()
                paths = [Path(line.removeprefix("0::")).relative_to("/") for line in cgroups if line.startswith("0::/")]
                if len(paths) != 1 or paths[0] == relative or relative in paths[0].parents:
                    problems.append(dict(host=host, phase=phase, issue="endpoint probe scope did not verify"))
    if not job or not ordinary.get("science", {}).get("passed"):
        problems.append(dict(issue="scientific verdict failed or missing"))
    elif set(allocation(ordinary, max_worker=8 if row.get("e3_nodes") else 5)) != set(hosts[1:]):
        problems.append(dict(issue="realized step 0 allocation differs"))
    login = results.get(hosts[0], {})
    fences = login.get("timer_fences") or {}
    if fences.get("job") != job or login.get("controller_rc") != 0:
        problems.append(dict(issue="controller or timing fence is incomplete"))
    if row["mode"] != "off":
        expected = DEFAULT_CHANNELS | ({"network-transfer"} if row["mode"] == "full" else set())
        if row["mode"] == "default-minus-dns":
            expected -= {"network-dns"}
        problems.extend(archive_closure(dict.fromkeys(hosts, expected), results))
        pins = load(F2)
        for host, result in results.items():
            release = result.get("release") or {}
            profile = release.get("capture_profile") or {}
            artifacts = release.get("artifacts") or {}
            if row["mode"] == "default-minus-dns" and profile.get("source_selection") != "benchmark-attribution-core-v1":
                problems.append(dict(host=host, issue="DNS-disabled source selection did not verify"))
            expected_artifacts = pins["native_artifacts_by_canary_host"].get(
                host, pins["native_artifacts_by_canary_host"]["white-lion-node1"])
            if f23:
                expected_artifacts = dict(f23["native_artifacts_by_host"][host], **{"runtime.pyz": f23["runtime_sha256"]})
                storage = profile.get("storage") or {}
                if (storage.get("success_segment_seconds"), storage.get("success_segment_bytes")) != (1, 16384):
                    problems.append(dict(host=host, issue="F2.3 success cadence did not verify"))
                if host != hosts[0] and (result.get("allocation_gate") or {}).get("status") != "ready":
                    problems.append(dict(host=host, issue="F2.3 allocation gate did not reach readiness"))
            if (artifacts != expected_artifacts or profile.get("filesystem_ring_capacity_bytes") != 134217728
                    or set((result.get("cadence") or {}).get("nominal_milliseconds", {}).values()) != {100}
                    or not (result.get("terminal") or {}).get("capture_lifecycle_complete")):
                problems.append(dict(host=host, issue="Observer artifact, cadence or capture witness mismatch"))
            if host != hosts[0] and (not result.get("stack_restored")
                    or not (result.get("decision") or {}).get("admitted")
                    or result.get("notice_receiver_rc") != 0):
                problems.append(dict(host=host, issue="worker admission or hook restoration did not verify"))
    return problems


def arm(spec: dict, fingerprint_path: Path = DEST / "platform-fingerprint.json", *,
        placement_check=None) -> dict:
    bound = binding()
    fingerprint_pin = sha(fingerprint_path)
    fingerprint = load(fingerprint_path)
    slot = spec["slot"]
    t6_node = spec.get("t6_node")
    scaling = spec.get("e3_nodes")
    workers = tuple(scaling) if scaling else ((t6_node,) if t6_node else tuple(f"white-lion-node{i}" for i in HOSTS[spec["route"]]))
    hosts = ("white-lion-login", *workers)
    experiment_work = Path("temp/isc-e3") if scaling else WORK
    layout_work = experiment_work if scaling else LAYOUT
    layout_hosts = E3_HOSTS if scaling else prior.HOSTS
    destination = experiment_work / "arms" / slot
    destination.mkdir(parents=True)
    layout_before = prior.live_layout(f"{slot}-before", layout_work, expected_hosts=layout_hosts)
    if placement_check is not None:
        placement_check(layout_before)
    if spec["route"] == "open-rate":
        manifest_pin = sha(Path("src/ambit/isc_e3_open_rate.c"))
    elif scaling:
        manifest_pin = load(experiment_work / "scaling-fixture.json")["manifest_sha256"]
    elif t6_node:
        manifest_pin = load(Path("review/isc27_v4/stage_e/d3_noaa/frozen.json"))["manifest_sha256"]
    else:
        manifest = (prior.DEST / "sizing/workload-members.sha256.json").read_bytes().rstrip(b"\n")
        manifest_pin = hashlib.sha256(manifest).hexdigest()
    platform_checks = {}
    for host in hosts:
        entry = fingerprint["hosts"][host]
        platform_checks[host] = dict(
            {key: entry[key] for key in ("boot_id", "kernel", "btf_sha256")},
            packages_sha256=hashlib.sha256(json.dumps(entry["packages"], sort_keys=True).encode()).hexdigest(),
        )
    spec = dict(spec, package_manifest_sha256=manifest_pin,
                platform_checks=platform_checks)
    save(destination / "intent.json", dict(spec=spec, hosts=hosts, layout_before=layout_before,
                                         binding_sha256=sha(WORK / "qualification-and-run-binding.json"),
                                         release_sha256=bound["release_sha256"], platform_fingerprint_sha256=fingerprint_pin))
    args = dict(action="arm", arm=spec, arm_hosts=hosts)
    if scaling:
        stage = "/var/tmp/isc-e3-open-tools-v01" if spec["route"] == "open-rate" else "/var/tmp/isc-e3-scaling-tools-v01"
        args.update(stage=stage, e3_experiment=True)
    elif t6_node:
        args["stage"] = "/var/tmp/isc-t6-tools-v02"
    elif slot.startswith("arm-"):
        args["stage"] = "/var/tmp/isc-e2b-208-tools-v07"
    rc = launch(hosts, Path("deploy/ansible/isc_e2b_scoped.yml"), args, destination / "ansible.log")
    return finish_arm(destination, rc, fingerprint_path)


def finish_arm(destination: Path, rc: int | None = None,
               fingerprint_path: Path | None = None) -> dict:
    intent = load(destination / "intent.json")
    spec, hosts, layout_before = (intent[key] for key in ("spec", "hosts", "layout_before"))
    slot = spec["slot"]
    scaling = spec.get("e3_nodes")
    layout_work = Path("temp/isc-e3") if scaling else LAYOUT
    layout_hosts = E3_HOSTS if scaling else prior.HOSTS
    if fingerprint_path is None:
        fingerprint_path = DEST / "platform-fingerprint.json"
        resumed = DEST / "platform-fingerprint-resume.json"
        if sha(fingerprint_path) != intent["platform_fingerprint_sha256"] and resumed.is_file():
            fingerprint_path = resumed
    fingerprint = load(fingerprint_path)
    fingerprint_pin = sha(fingerprint_path)
    if fingerprint_pin != intent["platform_fingerprint_sha256"]:
        raise ValueError(f"{slot}: the original platform fingerprint changed")
    results = {}
    diagnostics = []
    for host in hosts:
        path = destination / f"{host}.json"
        wrapper = load(path) if path.is_file() else {}
        if wrapper.get("rc") == 0:
            results[host] = json.loads(wrapper["stdout"])
        else:
            diagnostics.append(dict(host=host, issue=wrapper.get("stderr") or "missing operator receipt"))
    row = dict(spec, hosts=results, layout_before=layout_before, ansible_rc=rc,
               platform_fingerprint_sha256=fingerprint_pin)
    marker = layout_work / "layout-requests" / f"{slot}-after.request"
    reply = marker.with_suffix(".json")
    try:
        if reply.exists():
            layout = load(reply)
            if set(layout["hosts"]) != set(layout_hosts) or layout["begin_realtime_ns"] < marker.stat().st_mtime_ns:
                raise ValueError("the retained Nova reply is stale or incomplete")
            row["layout_after"] = layout
        else:
            row["layout_after"] = prior.live_layout(f"{slot}-after", layout_work, expected_hosts=layout_hosts)
    except RuntimeError as error:
        diagnostics.append(dict(issue=str(error)))
    if "layout_after" in row:
        row["placement_changes"] = [host for host in hosts if
            layout_before["hosts"][host]["hostId"] != row["layout_after"]["hosts"][host]["hostId"]]
    for host in hosts:
        known = fingerprint["hosts"][host]
        if known["hostId"] != layout_before["hosts"][host]["hostId"] or host in row.get("placement_changes", []):
            diagnostics.append(dict(host=host, issue="placement differs from the frozen platform"))
    diagnostics.extend(verify_arm(row, hosts))
    if row["mode"] != "off" and not diagnostics:
        operands = results[hosts[0]]["operands"]
        if not (destination / "operands.json").exists():
            save(destination / "operands.json", operands)
        if not (destination / "review.log").exists():
            launch(tuple(hosts), Path("deploy/ansible/isc_e2b_scoped.yml"),
                   dict(action="review", arm=spec, arm_hosts=hosts, e3_experiment=bool(scaling)), destination / "review.log")
        row["native_evidence"] = {}
        for host in hosts:
            path = destination / f"review-{host}.json"
            wrapper = load(path) if path.is_file() else {}
            if wrapper.get("rc") == 0:
                row["native_evidence"][host] = json.loads(wrapper["stdout"])
            else:
                diagnostics.append(dict(host=host, issue=wrapper.get("stderr") or "missing evidence recount"))
        if spec["route"] != "open-rate":
            row["questions"] = questions(row["ordinary"], operands, {
                host: data["source"] for host, data in row["native_evidence"].items()})
        row["channel_loss"] = {
            host: {
                role: {key: value for key, value in terminal.items()
                       if type(value) is int and any(token in key for token in ("failure", "drop", "miss", "rejected"))}
                for role, terminal in evidence["native_terminal"].items()
            }
            for host, evidence in row["native_evidence"].items()
        }
    elif row["mode"] == "off" and not diagnostics and spec["route"] != "open-rate":
        row["questions"] = questions(row["ordinary"], results[hosts[0]]["operands"], {})
    if not diagnostics:
        used = results[hosts[0]]
        ordinary = row["ordinary"]
        body_ns = ordinary["science"]["body_ns"]
        gate = used["timer_fences"]
        raw_total_ns = ordinary["total_end_ns"] - ordinary["total_begin_ns"]
        row["phase_seconds"] = body_ns / 1e9
        row["total_raw_seconds"] = raw_total_ns / 1e9
        row["total_seconds"] = (raw_total_ns - gate["before_ns"] - gate["after_ns"]) / 1e9
        row["steal_percent"] = {host: steal(result["before"]["ticks"], result["after"]["ticks"])
                                for host, result in results.items()}
        def cpu_sample(endpoint):
            return {"collector_cpu": {
                name: dict(record, hz=endpoint["clock_ticks_per_second"])
                for name, record in endpoint["collector_cpu"].items()
            }}
        row["collector_cpu_seconds"] = {
            host: collector_delta(cpu_sample(result["before"]), cpu_sample(result["after"]))
            for host, result in results.items()
        }
    row["diagnostics"] = diagnostics
    save(destination / "record.json", row)
    print(slot, row["ordinary"].get("job"), "passed" if not diagnostics else diagnostics, flush=True)
    return row


def pilots() -> None:
    binding()
    if not (DEST / "platform-fingerprint.json").exists():
        platform()
    series = WORK / f"pilots-{time.time_ns()}"
    series.mkdir()
    reservation("create", series)
    try:
        pilots = []
        for route, units in PILOT_UNITS.items():
            for mode in ("off", "default"):
                label = f"pilot-b208-{route}-{mode}"
                existing = sorted((WORK / "arms").glob(f"{label}-*/record.json"))
                row = next((record for path in existing if not (record := load(path))["diagnostics"]
                            and all((host.get("before") or {}).get("gate")
                                    and (host.get("after") or {}).get("gate") for host in record["hosts"].values())), None)
                if row is None:
                    number = len(list((WORK / "arms").glob(f"{label}-*"))) + 1
                    row = arm(dict(slot=f"{label}-{number:02d}", route=route, mode=mode, units=units,
                                   kind="pilot"))
                if row["diagnostics"]:
                    raise RuntimeError(f"{route} {mode} pilot did not qualify")
                pilots.append(row)
        for row in pilots:
            archive_record(row, "pilots")
        bands = dict(hosts=calibrate(pilots), inputs_sha256={
            row["slot"]: sha(WORK / "arms" / row["slot"] / "record.json") for row in pilots})
        label = "pilot-b208-gr4j-counter"
        attempts = len(list((WORK / "arms").glob(f"{label}-*"))) + 1
        check = arm(dict(slot=f"{label}-{attempts:02d}", route="gr4j", mode="off",
                         units=PILOT_UNITS["gr4j"], kind="counter-pilot"))
        archive_record(check, "pilots")
        validate_counters(check)
        save(DEST / "pilot-bands.json", dict(bands, counter_pilot_sha256=sha(
            WORK / "arms" / check["slot"] / "record.json")))

    finally:
        reservation("release", series)


def archive_record(row: dict, directory: str) -> None:
    target = DEST / directory
    target.mkdir(exist_ok=True)
    source = WORK / "arms" / row["slot"] / "record.json"
    path = target / (row["slot"] + ".json.gz")
    raw = source.read_bytes()
    if path.exists():
        if gzip.decompress(path.read_bytes()) != raw:
            raise ValueError(f"{path}: published record differs")
        return
    with path.open("xb") as stream:
        stream.write(gzip.compress(raw, mtime=0))



def validate_counters(row: dict) -> None:
    if row["diagnostics"] or not row["hosts"]:
        raise RuntimeError(f"{row['slot']}: independent counter capture failed")
    for host, result in row["hosts"].items():
        if host == "white-lion-login":
            continue
        observed = result.get("counter_diagnostic")
        if not observed:
            raise RuntimeError(f"{row['slot']} {host}: missing counter diagnostic")
        counts = observed["summary"]
        if not (counts["syscall_entries"] > counts["successful_execs"] > 0
                and counts["open_attempts"] >= counts["successful_opens"] > 0
                and counts["connect_attempts"] is not None):
            raise RuntimeError(f"{row['slot']} {host}: independent counter cross-check failed")


def freeze() -> dict:
    checked = binding()
    fingerprint = DEST / "platform-fingerprint.json"
    counter_fixture = DEST / "qualification" / "counter-fixture.json"
    witness = load(counter_fixture)
    if (witness["platform_fingerprint_sha256"] != sha(fingerprint)
            or witness["observed_calls"] != witness["inside_calls"]
            or witness["excluded_calls"] <= 0):
        raise ValueError("the independent cgroup counter witness did not verify")
    bands = load(DEST / "pilot-bands.json")
    if set(bands["hosts"]) != set(prior.HOSTS) or len(bands["inputs_sha256"]) != 2 * len(HOSTS):
        raise ValueError("the current-platform OFF and DEFAULT pilots are incomplete")
    for slot, digest in bands["inputs_sha256"].items():
        path = WORK / "arms" / slot / "record.json"
        if sha(path) != digest:
            raise ValueError(f"{slot}: pilot receipt changed")
        pilot = load(path)
        hosts = ("white-lion-login", *(f"white-lion-node{i}" for i in HOSTS[pilot["route"]]))
        if verify_arm(pilot, hosts):
            raise ValueError(f"{slot}: pilot timing and scope checks did not verify")
    old = load(WORK / "draft-primary-schedule.json")
    for key, digest in old["pins"].items():
        if sha(Path(key)) != digest:
            raise ValueError(f"{key}: reviewed design input changed")
    rows = []
    for row in old["rows"]:
        row = dict(row)
        if row["kind"] == "event-rate-diagnostic":
            row.update(kind="diagnostic", slot=f"arm-b208-{row['route']}-rates")
        else:
            group = "cmp" if row["kind"] == "comparison" else "ofo"
            row["slot"] = f"arm-b208-{row['route']}-{group}-{row['block']:02d}-{row['member']}"
        rows.append(row)
    if len(rows) != 195 or len({row["slot"] for row in rows}) != len(rows):
        raise ValueError("the reviewed primary schedule does not contain 192 timed arms and three diagnostics")
    plan = dict(platform_fingerprint_sha256=sha(fingerprint), release_sha256=checked["release_sha256"],
                pilot_bands_sha256=sha(DEST / "pilot-bands.json"),
                counter_fixture_sha256=sha(counter_fixture),
                analysis_sha256=sha(DEST / "preregistration.md"),
                harness_sha256={str(path): sha(path) for path in (
                    Path("deploy/ansible/isc_e2b_scoped.yml"), Path("src/ambit/isc_e2b_site.py"),
                    Path("src/ambit/isc_e2b_gate.py"), Path("src/ambit/isc_e2b_counters.py"),
                    Path("src/ambit/isc_e2b_fingerprint.py"),
                    Path("src/ambit/isc_perf_delivery_sweep.py"),
                    Path("src/ambit/isc_e2b_scoped.py"), Path("src/ambit/isc_e2b_stats.py"))},
                cpu_scope="transitive native sbatch", placement="shared", profile="default",
                pilot_slots=sorted(bands["inputs_sha256"]), rows=rows)
    save(DEST / "frozen.json", plan)
    return plan


def continuation(plan: dict) -> tuple[Path, list[dict], str]:
    """Verify every retained assignment and the dated fingerprint before resuming."""
    resume = load(DEST / "resume.json")
    fingerprint = DEST / "platform-fingerprint-resume.json"
    original_pin = plan["platform_fingerprint_sha256"]
    start = resume["first_unstarted_index"]
    if (sha(DEST / "frozen.json") != resume["frozen_sha256"]
            or sha(fingerprint) != resume["platform_fingerprint_sha256"]
            or not 0 < start < len(plan["rows"])
            or plan["rows"][start]["slot"] != resume["first_unstarted_slot"]
            or sha(DEST / "attempts.json") != resume["attempts_sha256"]):
        raise ValueError("the E2b continuation binding differs")
    retained = resume["retained_sha256"]
    if set(retained) != {row["slot"] for row in plan["rows"][:start]}:
        raise ValueError("retained records do not cover the planned prefix")
    for spec in plan["rows"][:start]:
        slot = spec["slot"]
        folder = "diagnostics" if spec["kind"] == "diagnostic" else "runs"
        path = DEST / folder / f"{slot}.json.gz"
        if not path.is_file() or sha(path) != retained[slot]:
            raise ValueError(f"{slot}: retained archive differs")
        raw = gzip.decompress(path.read_bytes())
        record = load(WORK / "arms" / slot / "record.json")
        if (json.loads(raw) != record or record["platform_fingerprint_sha256"] != original_pin
                or any(record[key] != value for key, value in spec.items())):
            raise ValueError(f"{slot}: retained arm differs from its original assignment")
    before, after = load(DEST / "platform-fingerprint.json")["hosts"], load(fingerprint)["hosts"]
    fields = ("kernel", "btf_sha256", "bpf_object_sha256", "artifacts_sha256",
              "slurm_conf_sha256", "hostId", "server_id", "vcpus")
    if set(before) != set(after) or any(
        before[host][key] != after[host][key] for host in before for key in fields
    ):
        raise ValueError("the resumed platform differs in a field that must stay fixed")
    return fingerprint, plan["rows"][start:], resume["scoped_runner_sha256"]


def run(resume: bool = False) -> None:
    qualified = binding()
    plan = load(DEST / "frozen.json")
    fingerprint = DEST / "platform-fingerprint.json"
    rows = plan["rows"]
    harness = dict(plan["harness_sha256"])
    if resume:
        fingerprint, rows, pin = continuation(plan)
        harness["src/ambit/isc_e2b_scoped.py"] = pin
    if (plan["release_sha256"] != qualified["release_sha256"]
            or plan["platform_fingerprint_sha256"] != sha(DEST / "platform-fingerprint.json")
            or plan["pilot_bands_sha256"] != sha(DEST / "pilot-bands.json")
            or plan["counter_fixture_sha256"] != sha(DEST / "qualification" / "counter-fixture.json")
            or plan["analysis_sha256"] != sha(DEST / "preregistration.md")
            or any(sha(Path(path)) != pin for path, pin in harness.items())):
        raise ValueError("the frozen measurement binding differs")
    for row in rows:
        if (WORK / "arms" / row["slot"]).exists():
            raise ValueError(f"{row['slot']}: existing assignment requires reconciliation")
    series = WORK / f"campaign-{time.time_ns()}"
    series.mkdir()
    bands = load(DEST / "pilot-bands.json")["hosts"]
    reservation("create", series)
    try:
        for spec in rows:
            result = arm(dict(spec, bands=bands), fingerprint)
            archive_record(result, "diagnostics" if spec["kind"] == "diagnostic" else "runs")
            if spec["kind"] == "diagnostic":
                validate_counters(result)
            if len(result["hosts"]) < len(HOSTS[spec["route"]]) + 1:
                raise RuntimeError(f"{spec['slot']}: recover the missing operator receipts before the next arm")
    finally:
        reservation("release", series)



if __name__ == "__main__":
    if sys.argv[1:] == ["pilot"]:
        pilots()
    elif sys.argv[1:] == ["freeze"]:
        freeze()
    elif sys.argv[1:] == ["run"]:
        run()
    elif sys.argv[1:] == ["resume"]:
        run(resume=True)
    elif len(sys.argv) == 3 and sys.argv[1] == "reconcile":
        slot = sys.argv[2]
        finish_arm(WORK / "arms" / slot)
    else:
        raise SystemExit("use pilot, freeze, run, resume, or reconcile <slot>")
