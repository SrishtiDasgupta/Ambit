"""Build and qualify the E1 write-return change against the Stage D witnesses."""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import time

from .isc_e1_live_plan import HISTORICAL, P1, P1_STAGE, RETRY, STAGE, freeze, pin
from .isc_e1_live_review import review as live_review
from .isc_e1_overhead import Schedule, WRAPPER, load, save
from .isc_perf_probe import START, STOP, ZONE
from .noaa_fixed_b_qualification import verify_delta

REVIEW = Path("review/isc27_v4/stage_p/p1_quickfix")
D = Path("review/isc27_v4/stage_d")
TEMP = Path("temp")
BUILD = TEMP / "isc-e1-native-qualification-101"
WORK = TEMP / "isc-p1-controls"
STAGE_D_REVISION = "33b7fdeb9ef1003480235e3e54ca36c32aa2fd2e"


def check_native(rows: list[dict]) -> None:
    hosts = {"white-lion-login", *(f"white-lion-node{n}" for n in range(4, 8))}
    if (len(rows) != len(hosts) or {row["host"] for row in rows} != hosts
            or any(not row["passed"] or row.get("verified_execs") != 33
                   or row.get("verified_sbatch_first_writes") != 32
                   or not row.get("stdout_scope_negative_verified") for row in rows)):
        raise ValueError("the five-host native witness differs from the original burst design")


def legacy_replay() -> None:
    from .isc_scenario_stage_b import replay as stage_b
    from .isc_scenario_stage_c import replay as stage_c

    reference = load(D / "legacy_validity.json")
    if pin(Path("docs/ambit/isc_view_questions_v3.json")) != reference["contract_sha256"]:
        raise ValueError("the frozen contract differs")
    results = {}
    for stage, replay in (("stage_b", stage_b), ("stage_c", stage_c)):
        target = TEMP / "isc-p1-legacy" / stage
        replay(target)
        expected = reference["byte_identical_replays"][stage]
        results[stage] = {name: pin(target / name) for name in expected}
    complete = results == reference["byte_identical_replays"]
    save(REVIEW / "legacy_validity.json", dict(scenarios=reference["scenarios"], output_sha256=results,
         stage_d_validity_sha256=pin(D / "legacy_validity.json"), contract_sha256=reference["contract_sha256"],
         byte_identical=complete))
    if not complete:
        raise ValueError("historical replay differs")


def build_and_qualify(runner: Schedule) -> None:
    if not load(REVIEW / "legacy_validity.json")["byte_identical"]:
        raise ValueError("historical replay differs")
    WORK.mkdir(mode=0o700)
    runner.preflight("p1-orig", HISTORICAL, WORK / "preflight.log")
    runner.call("isc_perf_e1_build_v01", WORK / "build.log", {}, login=True)
    artifacts = BUILD / "artifacts"
    pins = {name: pin(artifacts / name) for name in ("successful_exec_e1", "successful_exec_e1.bpf.o")}
    build = load(artifacts / "build.json")["stdout"].splitlines()
    if not re.fullmatch(r"/tmp/ambit-e1-build\.[A-Za-z0-9_-]+", build[0]):
        raise ValueError("unexpected build directory")
    if any(f"{digest}  {name}" not in build for name, digest in pins.items()):
        raise ValueError("compiler and fetched artifact digests disagree")
    historical = WORK / "witness-source"
    play = "deploy/ansible/isc_e1_native_qualification_v01.yml"
    reader = "src/ambit/isc_e1_qualification_review.py"
    expected_source = load(D / "receipt.json")["code_sha256"]
    for name in (play, reader, "src/ambit/isc_e1_qualification_probe.py"):
        raw = subprocess.check_output(["git", "show", f"{STAGE_D_REVISION}:{name}"])
        if hashlib.sha256(raw).hexdigest() != expected_source[name]:
            raise ValueError(f"{name} differs from the published Stage D witness")
        dest = historical / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as out:
            out.write(raw)
    values = dict(e1_build_path=build[0], e1_attempt_suffix="-101", results_root=str(BUILD.resolve()),
                  e1_collector_sha256=pins["successful_exec_e1"], e1_bpf_sha256=pins["successful_exec_e1.bpf.o"])
    with (WORK / "witness.log").open("xb") as log:
        subprocess.run([WRAPPER, str(historical / play), "-e", json.dumps(values)],
                       env=dict(os.environ, AMBIT_ANSIBLE_LIMIT=":".join(runner.hosts)), check=True,
                       stdout=log, stderr=subprocess.STDOUT)
    hosts = runpy.run_path(str(historical / reader), run_name="src.ambit._stage_d_witness")["review"](BUILD)
    contract = (D / "contract.sha256").read_text()
    expected, name = contract.strip().split("  ")
    if pin(Path(name)) != expected:
        raise ValueError("frozen contract differs")
    with (REVIEW / "contract.sha256").open("x") as out:
        out.write(contract)
    save(REVIEW / "native_qualification.json", dict(schema="ambit.isc-e1-native-qualification/v1",
         attempt="101", artifact_sha256=pins, hosts=hosts, slurm_jobs_submitted=0, contract_sha256=expected))
    check_native(hosts)


def controls(runner: Schedule, *, prepared: bool = False) -> None:
    precedent = load(D / "e1_live_qualification.json")
    if live_review(TEMP / RETRY) != precedent:
        raise ValueError("the five historical E1 controls no longer replay")
    root = TEMP / P1
    if not prepared:
        runtime = pin(TEMP / STAGE / "runtime.pyz")
        runner.call("isc_e1_observer_stage_v01", WORK / "stage.log",
                    dict(e1_performance=True, e1_runtime_sha256=runtime))
        freeze(TEMP, REVIEW, Path("src/ambit/isc_e1a_controls.py"), P1)
    if {p.name for p in root.iterdir()} != {"plan.json", "control.py"}:
        raise ValueError("the frozen control has already been attempted")
    plan = load(root / "plan.json")
    if (plan["run_id"] != P1 or plan["stage"] != P1_STAGE or pin(root / "control.py") != plan["controller_sha256"]
            or any(pin(TEMP / f"{P1_STAGE}-{host}.json") != row["manifest_sha256"]
                   for host, row in plan["observer_release"]["hosts"].items())):
        raise ValueError("the frozen control or host manifest changed")
    log = "controls-prepared.log" if prepared else "controls.log"
    with (WORK / log).open("xb") as stream:
        proc = subprocess.run(["/bin/bash", "./deploy/ansible/run_isc_scenario_stage_c_v01.sh", "e1-p1"],
                              stdout=stream, stderr=subprocess.STDOUT)
    runner.preflight("p1-rest", HISTORICAL, WORK / "restored.log")
    witness = live_review(root)
    save(REVIEW / "e1_live_qualification.json", witness)
    keys = ("verdict", "independent_match", "in_job_rank_match")
    def verdicts(report):
        return {r: [row.get(k) for k in keys] for r,row in report["controls"].items()}
    if (proc.returncode or not witness["qualified"] or not witness["contention_verified"]
            or verdicts(witness) != verdicts(precedent)):
        raise ValueError(f"{P1_STAGE} live controls failed (controller {proc.returncode})")


def publish(destination: Path) -> None:
    from .isc_perf_report import micro
    baseline_file = REVIEW.parent / "p0_baseline/results.json"
    previous_receipt = load(baseline_file.parent / "receipt.json")
    if pin(baseline_file) != previous_receipt["outputs_sha256"][baseline_file.name]:
        raise ValueError("P0 timings differ from the committed baseline")
    previous = load(baseline_file)["micro"]
    current, inputs = micro(TEMP, series="p1")
    witness = load(REVIEW / "native_qualification.json")
    live = load(REVIEW / "e1_live_qualification.json")
    check_native(witness["hosts"])
    reader = "src/ambit/isc_e1_qualification_review.py"
    original_reader = WORK / "witness-source" / reader
    expected_code = load(D / "receipt.json")["code_sha256"]
    if pin(original_reader) != expected_code[reader]:
        raise ValueError("the independent Stage D reader changed")
    native_review = runpy.run_path(str(original_reader), run_name="src.ambit._stage_d_witness")["review"]
    if (native_review(BUILD) != witness["hosts"]
            or any(pin(BUILD / "artifacts" / obj) != sha for obj, sha in witness["artifact_sha256"].items())):
        raise ValueError("the native witness or release artifacts failed replay")
    if live != live_review(TEMP / P1) or not live["qualified"] or not live["contention_verified"]:
        raise ValueError("sealed live controls failed replay")
    release = load(TEMP / P1 / "plan.json")["observer_release"]
    release_pins = {}
    for host, row in release["hosts"].items():
        old_path, new_path = [TEMP / f"{stage}-{host}.json" for stage in (STAGE, P1_STAGE)]
        old, new = load(old_path), load(new_path)
        replacements = {"successful_exec_bpf": witness["artifact_sha256"]["successful_exec_e1.bpf.o"],
                        "successful_exec_collector": witness["artifact_sha256"]["successful_exec_e1"]}
        verify_delta(old, new, host, replacements=replacements)
        if pin(new_path) != row["manifest_sha256"] or row["release"] != new["release_id"]:
            raise ValueError(f"{host} timed release differs from sealed plan")
        inputs.extend((old_path, new_path))
        release_pins[host] = dict(prior=old["release_id"], candidate=new["release_id"],
                                  prior_manifest_sha256=pin(old_path), candidate_manifest_sha256=pin(new_path))
    legacy = load(REVIEW / "legacy_validity.json")
    if (not legacy["byte_identical"] or legacy["contract_sha256"] != witness["contract_sha256"]
            or legacy["output_sha256"] != load(D / "legacy_validity.json")["byte_identical_replays"]
            or any(pin(TEMP / "isc-p1-legacy" / stage / name) != sha
                   for stage, files in legacy["output_sha256"].items() for name, sha in files.items())
            or legacy["contract_sha256"] != pin(Path("docs/ambit/isc_view_questions_v3.json"))):
        raise ValueError("contract or historical replay differs")
    verified = [load(TEMP / f"isc-overhead-preflight-e1-p1-{code}.json") for code in ("orig", "rest")]
    def host_state(check):
        return {r["host"]: {k: v for k, v in r.items() if k != "available_bytes"} for r in check["hosts"]}
    if any(v["scheduler_snapshot"] for v in verified) or host_state(verified[0]) != host_state(verified[1]):
        raise ValueError("restored hooks or scheduler state differ")
    suite_log = TEMP / "isc-p1-portable-01.log"
    suite = suite_log.read_text().strip().splitlines()[-1]
    focused = (TEMP / "isc-p1-focused-01.log").read_text().strip().splitlines()[-1]
    if not re.search(r"\d+ passed", suite) or not re.fullmatch(r"\d+ passed in .+", focused):
        raise ValueError("portable verification is incomplete")
    failed_attempts = []
    first_log = TEMP / "isc-p1-live-01.log"
    if first_log.exists() and "PermissionError: [Errno 13]" in first_log.read_text():
        if (WORK / "controls.log").stat().st_size != 0:
            raise ValueError("cannot confirm the launcher stopped before invoking the controller")
        failed_attempts.append(dict(phase="controls", submitted_jobs=0, reason="local launcher permission error",
                                    log=str(first_log)))
    destination.mkdir(parents=True, exist_ok=True)
    results = {}
    lines = ["# E1 write-return comparison", "",
             f"The five kernels verified {sum(h['verified_execs'] for h in witness['hosts'])} successful execs "
             f"and {sum(h['verified_sbatch_first_writes'] for h in witness['hosts'])} first stdout writes. "
             f"All five negative controls excluded other executables' stdout. The independent live review "
             f"reported {sum(r['verdict'] == 'unique' for r in live['controls'].values())} unique submissions, "
             "including the two jobs submitted from one session within the same second.", "",
             "The quantity in the final column is the change in FULL minus OFF between releases. A negative "
             "value means lower measured overhead on P1 for that operation. P0 and P1 ran sequentially. "
             "Quartiles describe observations within one block per host and setting.", ""]
    for host, settings in current.items():
        old, rows = previous[host], {}
        results[host] = rows
        lines.extend(["## " + host, "", "| Operation | P0 OFF ns | P0 FULL ns | P1 OFF ns | P1 FULL ns | Change ns |",
                      "| --- | ---: | ---: | ---: | ---: | ---: |"])
        for mode, cell in settings.items():
            if cell["release"] != load(TEMP / f"{P1_STAGE}-{host}.json")["release_id"]:
                raise ValueError(f"{host}/{mode} timed release differs from qualification")
            if any(cell[key] != old[mode][key] for key in ("workload_sha256", "kernel", "workload_affinity")):
                raise ValueError(f"{host}/{mode} workload, platform or placement differs")
            if cell["boot_id"] != old[mode]["boot_id"]:
                lines += ["", f"The host rebooted between the {mode} observations.", ""]
            if cell["program_tags"].keys() != old[mode]["program_tags"].keys():
                raise ValueError(f"{host}/{mode} source set differs from P0")
            for role, tags in old[mode]["program_tags"].items():
                if role != "success" and cell["program_tags"].get(role) != tags:
                    raise ValueError(f"{host}/{mode}/{role} non-E1 kernel program differs")
        for op in settings["full"]["operations"]:
            values = [r[mode]["operations"][op]["median_ns"] for r in (old, settings) for mode in ("off", "full")]
            a, b, c, d = values
            diff = (d-c) - (b-a)
            rows[op] = dict(p0_off_ns=a, p0_full_ns=b, p1_off_ns=c, p1_full_ns=d, effect_change_ns=diff)
            lines.append(f"| {op} | {a} | {b} | {c} | {d} | {diff:+d} |")
        full = settings["full"]
        read, write, send = rows["file_read"], rows["file_write"], rows["tcp_send"]
        lines += ["", f"On this host the median FULL overhead on a cached 4 KiB read changed from "
                  f"{read['p0_full_ns']-read['p0_off_ns']} to {read['p1_full_ns']-read['p1_off_ns']} ns. "
                  f"On the corresponding write it changed from {write['p0_full_ns']-write['p0_off_ns']} "
                  f"to {write['p1_full_ns']-write['p1_off_ns']} ns. The TCP send overhead changed from "
                  f"{send['p0_full_ns']-send['p0_off_ns']} to {send['p1_full_ns']-send['p1_off_ns']} ns.", "",
                  f"The FULL capture {'completed cleanly' if full['capture_complete'] else 'reported incomplete source capture'}. "
                  + ("Every expected delivery terminal arrived." if not full["missing_delivery_terminals"]
                     else "Missing delivery terminals were " + ", ".join(full["missing_delivery_terminals"]) + "."), ""]
        for role, terminal in full["source_terminals"].items():
            if full["collector_exit_codes"][role] or terminal.get("ring_reservation_failures"):
                lines += [f"- {role} recorded {terminal.get('ring_reservation_failures')} ring reservation failures "
                          f"and {terminal.get('pending_update_failures')} aggregate pending-update failures "
                          f"among {terminal.get('kernel_operations_observed')} reported operations. "
                          f"Collector exit code was {full['collector_exit_codes'][role]}.", ""]
        for line in full["source_stderr"].get("network-transfer", "").splitlines():
            if ": unsupported-type " in line:
                details = line.split(": unsupported-type ", 1)[1].split(" tgid=", 1)[0]
                lines += [f"The network collector also identified an unsupported socket with {details}. "
                          "The component counters and the original diagnostic are retained in results.json.", ""]
        io = full["cells"]["tcp"]["collectors"]["network-transfer"]["io_delta"]
        lines += [f"In the FULL TCP cell the transfer collector issued {io['syscw']:,} output writes "
                  f"for {io['wchar']:,} bytes.", ""]
    differences = [row["effect_change_ns"] for host in results.values() for row in host.values()]
    lines[2:2] = [f"The median FULL minus OFF cost fell in {sum(v < 0 for v in differences)} "
                  f"of {len(differences)} host/operation comparisons and rose in {sum(v > 0 for v in differences)}. "
                  "These descriptive contrasts come from one block per setting. They do not establish "
                  "an overall application speedup.", ""]
    lines += ["The candidate changes the E1 write-return attachment. The network sensor still admits descriptor "
              "candidates at syscall entry, and the per-frame transfer output path is identical. The scope-check "
              "reorder was withheld because it changes cleanup across cgroup migration. P1 measured microbenchmarks "
              "and verified scheduler attribution. An application slowdown result requires paired application runs.", ""]
    lines += ["All five host configurations matched the preflight after the controls. Both microbenchmark hosts "
              "also restored their predecessor hook after each block.", ""]
    if failed_attempts:
        lines += ["The first live controller launcher returned a local permission error before activation or "
                  "submission. Bash then executed the same frozen controller. The first attempt log is retained.", ""]
    lines += [f"The portable suite reported {suite}. "
              "The baseline records the existing expired-selector registry failures. The tests added after "
              f"suite collection were also run in the focused P1 verification, which reported {focused}.", "",
              "Offline replay uses a fresh directory with "
              "`python3.11 -m src.ambit.isc_perf_e1 publish --destination temp/isc-p1-offline-replay`.", ""]
    out = destination / "results.json"
    save(out, dict(schema="ambit.isc-e1-performance/v1", comparisons=results, micro=current,
                   native_qualified=True, live_qualified=True, restored=verified[1], portable_suite=suite,
                   focused_tests=focused,
                   failed_attempts=failed_attempts))
    with (destination / "summary.md").open("x") as f:
        f.write("\n".join(lines))
    inputs += [p for pattern in ("isc-e1-native-qualification-101/**/*", "isc-p1-controls/**/*",
        "isc-p1-live-0[12].log", "isc-p1-portable-01.log", "isc-p1-focused-01.log", "isc-p1-witness-01.log",
        "isc-p1-login-*-01.log", "isc-p1-n4-*-01.log", "isc-overhead-preflight-e1-p1-*.json",
        "ambit-worker-profiles-isc-e1-p1/**/*", "obs-live-worker-profiles-isc-e1-p1-*.json",
        "obs-audit-worker-profiles-isc-e1-p1-*.json", "obs-replay-worker-profiles-isc-e1-p1-*.json",
        f"{P1_STAGE}-*.json") for p in TEMP.glob(pattern) if p.is_file()]
    inputs += [baseline_file, baseline_file.parent / "receipt.json", D / "receipt.json", D / "legacy_validity.json",
               D / "e1_live_qualification.json", *sorted((TEMP / "isc-p1-legacy").glob("*/*.json"))]
    code = [Path(p) for p in ("src/ambit/isc_e1_live_plan.py", "src/ambit/isc_perf_e1.py",
            "src/ambit/isc_e1_live_review.py", "src/ambit/isc_perf_probe.py",
            "src/ambit/isc_perf_workload.c", "src/ambit/isc_perf_bpf.c", "src/ambit/isc_e1_native.py",
            "tests/ambit/test_isc_perf_e1_exit.py", "src/ambit/isc_perf_micro_schedule.py", "src/ambit/isc_perf_report.py",
            "deploy/ansible/isc_perf_e1_build_v01.yml", "deploy/ansible/isc_perf_micro_v01.yml",
            "deploy/ansible/isc_e1_observer_stage_v01.yml", "deploy/ansible/run_isc_scenario_stage_c_v01.sh",
            "deploy/ansible/isc_scenario_e1a_v01.yml", "deploy/ansible/isc_scenario_stage_c_restore_v01.yml",
            "deploy/ansible/isc_scenario_stage_c_terminal_recovery_v01.yml",
            "src/ambit/sensors/process_lifecycle/successful_exec_identity_v01.bpf.c",
            "src/ambit/sensors/process_lifecycle/successful_exec_collector_v01.c")]
    def pins(paths):
        return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(paths))}
    reference = ["design.md", "contract.sha256", "legacy_validity.json", "native_qualification.json",
                 "e1_live_qualification.json"]
    outputs = {name: pin(REVIEW / name) for name in reference}
    outputs.update({name: pin(destination / name) for name in ("results.json", "summary.md")})
    save(destination / "receipt.json", dict(code_sha256=pins(code), inputs_sha256=pins(inputs),
         outputs_sha256=outputs, native_artifacts_sha256=witness["artifact_sha256"],
         contract_sha256=pin(Path("docs/ambit/isc_view_questions_v3.json")),
         releases=release_pins))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("legacy", "witness", "controls", "controls-prepared", "measure", "publish"))
    parser.add_argument("--destination", type=Path, default=REVIEW, help="directory for offline publication")
    args = parser.parse_args()
    phase = args.phase
    if phase == "legacy":
        legacy_replay()
        return
    if phase == "publish":
        publish(args.destination)
        return
    if not START <= time.time() < STOP - 1200:
        raise TimeoutError("outside the authorized window for new controls")
    hosts = load(D / "overhead/design.json")["hosts"]
    runner = Schedule(dict(hosts=hosts, operator_confirmed=True, authority="Stage P qualification window",
                           start=datetime.fromtimestamp(START, ZONE).isoformat(),
                           end=datetime.fromtimestamp(STOP, ZONE).isoformat()))
    if phase == "witness":
        build_and_qualify(runner)
    elif phase in ("controls", "controls-prepared"):
        controls(runner, prepared=phase == "controls-prepared")
    else:
        from .isc_perf_micro_schedule import run
        validation = live_review(TEMP / P1)
        if not validation["qualified"] or validation != load(REVIEW / "e1_live_qualification.json"):
            raise ValueError("E1 live qualification cannot be reproduced")
        run(1, series="p1")


if __name__ == "__main__":
    main()
