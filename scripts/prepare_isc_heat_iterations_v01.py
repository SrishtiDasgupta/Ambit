"""Regenerate the per-job and per-assignment PETSc iteration measurements."""
from collections import defaultdict
import json
from pathlib import Path
import re

from scripts.prepare_isc_overhead_followups_v01 import RELEASE_PIN, edition
from src.ambit.attributed_analysis import summarize
from src.ambit.attributed_operations import digest, ref
from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
from src.ambit.study_heat_iterations import iteration_answer, sum_iterations
from src.ambit.study_history_noaa import capture
from src.ambit.study_operator_questions import load
from src.ambit.study_population import read_pinned
from src.ambit.study_site_policy import accepted

BUILD = Path("temp/ambit-heat-v01")
LINK_PIN = "14b9359ea0593c9bf8ff6df415af76af24968740046911954ff99cd237f94eeb"
MEASURE = "accepted_solve_iterations"
EXPECTED_ZERO = {"14994", "14995", "14997", "15000"}
EXPECTED_RETRIES = {"14996", "14998", "15001"}


def build_provenance() -> tuple[str, dict]:
    link = load(BUILD / "link.json", LINK_PIN)
    plan = load(BUILD / "plan.json", link["plan_sha256"])
    source_pins = plan["source_pins"]
    source_files = {}
    for name in ("heat.c", "field_io.h"):
        source_files[name] = read_pinned(BUILD.resolve(), name, source_pins[name]).decode().splitlines()
    artifact = re.findall(r"^([a-f0-9]{64})  /new/output/heat$", link["stdout"], re.M)
    if (link["rc"] != 0 or len(artifact) != 1
            or source_files["heat.c"][131].strip() != "if (warm) PetscCall(LoadGuess(da, solution, seed_grid, seed, &load_s, &interp_s));"
            or source_files["heat.c"][156].strip() != "PetscCall(KSPSolve(ksp, rhs, solution));"
            or source_files["field_io.h"][50].strip() != "PetscCall(VecLoad(natural, viewer));"):
        raise ValueError("reviewed build or source no longer proves the control-flow order")
    return artifact[0], {str(BUILD / name): pin for name, pin in
                         (("link.json", LINK_PIN), ("plan.json", link["plan_sha256"]),
                          *((name, source_pins[name]) for name in source_files))}


def job_evidence(matches: dict, job: str, prefix: str, members: dict, plan: dict, artifact: str,
                 execs, sources: list) -> tuple[bool, bool]:
    def record(path: str) -> dict:
        return json.loads(members.get(prefix + path, b"{}"))

    launch = record("slurm/launch.json")
    accounting = record("slurm/accounting.json")
    failed = bool(accounting.get("rc") == 0 and
                  len([line for line in accounting["stdout"].splitlines()
                       if line.startswith(f"{job}.0|FAILED|98:0|8|")]) == 1
                  and matches["accounting_state"] == "FAILED")
    scientific = plan["scientific"]
    declared = matches["scientific_argv"]
    ranks = matches["ranks"]
    setup = json.loads(members.get("setup.json", b"{}"))
    if (setup.get("input_plan") != scientific or scientific["binary_sha256"] != artifact
            or scientific["allocation"]["ranks"] != 8
            or launch != matches["launch"] or f"{plan['build']}:/petsc-build:ro" not in launch.get("binds", [])
            or launch.get("selected", {}).get("worker_seed") != "/shared-project/seed.petsc"
            or declared[0] != "/petsc-build/heat" or len(ranks) != 8
            or {r["rank"] for r in ranks} != set(range(8))):
        return False, failed
    binaries = set()
    for rank in ranks:
        begin = record(f"work/science-begin-{rank['rank']}.json")
        if ((begin.get("job_id"), begin.get("step_id"), begin.get("rank"), begin.get("host"), begin.get("argv"))
                != (job, "0", rank["rank"], rank["host"], declared)
                or begin.get("process_begin", {}).get("pid") != rank["pid"]):
            return False, failed
        native, refs = execs(rank["host"])
        sources.extend(refs)
        event = native.get(rank["exec_record"])
        if (event is None or (event.tgid, event.cgroup_id) != (rank["pid"], rank["cgroup_id"])
                or event.observed_argv != tuple(word.encode() for word in declared)
                or event.filename != b"/petsc-build/heat"
                or not begin["process_begin"]["observed_boottime_ns"] <= event.boot_ns
                < rank["process_lifetime"]["end_boot_ns"]):
            return False, failed
        binaries.add((event.inode, event.file_size, event.ctime_ns))
    return len(binaries) == 1, failed


def independent_stacks(stderr: str) -> dict:
    """Recount the rank-specific source addresses independently of the answer parser."""
    messages = [line.partition("]PETSC ERROR: ") for line in stderr.splitlines() if line.startswith("[")]
    ranks = range(8)
    addresses = {}
    for rank in ranks:
        body = [message for label, separator, message in messages if separator and label == f"[{rank}"]
        addresses[rank] = [message.split(" at ", 1)[-1] for message in body
                           if message.endswith(("/new/field_io.h:51", "/new/heat.c:132"))]
    verified = all(addresses[r] == ["/new/field_io.h:51", "/new/heat.c:132"] for r in ranks)
    return dict(verified=verified, terminal_source_frames=addresses)


def heat_replay(release: dict) -> dict:
    artifact, build = build_provenance()
    inputs, trials, histories = edition(release, "heat")
    previous = load(release["coverage"]["path"], release["coverage"]["sha256"])
    old = {row["job"]: row for row in previous["rows"] if row["claim"] == "accepted-solve-iterations"}
    jobs, measures = {}, {}
    for trial, assignment in trials.items():
        run = trial.removesuffix("/agent")
        name, replay_name = f"{run}/agent-records.tar.gz", f"{run}/campaign-replay.json"
        plan_name = f"{run}/plan.json"
        plan = inputs.record(ref(plan_name))
        archive = inputs.archive(name)
        accepted_jobs = accepted(archive)
        cases = inputs.record(ref(replay_name, "/outcome/cases"))
        if set(accepted_jobs) != set(assignment["accepted_jobs"]) or set(accepted_jobs) != {
                str(row["job"]) for row in cases if row.get("job")}:
            raise ValueError(f"{trial} accepted job inventory differs")
        native_cache = {}

        def execs(host):
            if host not in native_cache:
                data, _, refs = capture(inputs, run, host)
                events = decode_trusted_successful_exec_stream(data["success/events.jsonl"])[1:-1] if data else ()
                native_cache[host] = {e.sequence: e for e in events}, refs
            return native_cache[host]

        current = {}
        for index, case in enumerate(cases):
            if not case.get("job"):
                continue
            job = str(case["job"])
            if job in jobs or old[job]["assignment"] != trial:
                raise ValueError(f"duplicate or mismatched job {job}")
            prefix = accepted_jobs[job]
            sources = [ref(replay_name, f"/outcome/cases/{index}"), ref(plan_name)]
            sources.extend(ref(name, member=prefix + entry) for entry in
                           ("slurm/accepted.json", "slurm/accounting.json", "slurm/launch.json",
                            "slurm/scientific-verdict.json") if prefix + entry in archive)
            reported = (case.get("science") or {}).get("solver", {}).get("iterations")
            stderr = archive.get(prefix + "work/slurm.stderr", b"").decode(errors="replace")
            binding, failed = False, False
            if reported is None:
                binding, failed = job_evidence(case, job, prefix, archive, plan, artifact, execs, sources)
                sources.extend(ref(name, member=prefix + f"work/science-begin-{rank}.json") for rank in range(8)
                               if prefix + f"work/science-begin-{rank}.json" in archive)
                if stderr:
                    sources.append(ref(name, member=prefix + "work/slurm.stderr"))
            else:
                record_name = prefix + "work/solver.json"
                solver = json.loads(archive[record_name])
                if (str(solver["job"]), str(solver["step"]), solver["ranks"], solver["iterations"]) != (
                        job, "0", plan["scientific"]["allocation"]["ranks"], reported):
                    raise ValueError(f"raw collective solver report disagrees for {job}")
                sources.append(ref(name, member=record_name))
            answer = iteration_answer(reported, stderr, range(plan["scientific"]["allocation"]["ranks"]),
                                      binding=binding, failed=failed)
            witness = independent_stacks(stderr) if reported is None else None
            if answer["basis"] == "verified-pre-solver-zero" and not witness["verified"]:
                raise ValueError(f"independent terminal stack recount disagrees for {job}")
            jobs[job] = current[job] = dict(answer, assignment=trial, state=case["accounting_state"],
                                            grid=case["grid"], route=case["route"], old_value=old[job]["exact_total"],
                                            sources=list({json.dumps(item, sort_keys=True): item for item in sources}.values()),
                                            artifact_sha256=artifact if binding or reported is not None else None,
                                            independent_terminal_check=witness)
        totals = sum_iterations(current)
        if not current:
            if histories[trial]["status"] != "no-submission" or histories[trial]["unresolved_submission"]:
                totals["total"] = None
        values = {job: answer["old_value"] for job, answer in current.items()}
        prior = sum_iterations({job: {"value": value} for job, value in values.items()})
        measures[trial] = {MEASURE: dict(totals, old_total=prior["total"], jobs=list(current),
                                        science=assignment["science"], profile=assignment["profile"],
                                        block=assignment["block"], policy_status=assignment["policy_status"],
                                        basis="accepted solve jobs" if current else "reconciled worker absence",
                                        closure=ref(name, member="journal/trial-end.json") if not current else None)}
    changed = {job for job, row in jobs.items() if row["value"] != row["old_value"]}
    if set(jobs) != set(old) or changed != EXPECTED_ZERO or any(jobs[j]["value"] != 0 for j in EXPECTED_ZERO) or any(
            (jobs[j]["value"], jobs[j]["basis"], jobs[j]["route"]) != (10, "reported", "staged")
            for j in EXPECTED_RETRIES):
        raise ValueError(f"PETSc independent job check differs: { {j: (row['value'], row['basis']) for j, row in jobs.items()} }")
    contrasts = summarize(trials, measures, {MEASURE: None})
    old_contrasts = summarize(trials, {
        trial: {MEASURE: dict(total=row[MEASURE]["old_total"], subtotal=row[MEASURE]["subtotal"])}
        for trial, row in measures.items()}, {MEASURE: None})
    return dict(schema="ambit.isc-petsc-solver-iterations/v1", release_sha256=RELEASE_PIN,
                build=build, previous_ledger=release["coverage"], jobs=jobs, measurements=measures,
                contrasts=contrasts, previous_contrasts=old_contrasts, changed_jobs=sorted(changed),
                pinned_sources=inputs.used)
