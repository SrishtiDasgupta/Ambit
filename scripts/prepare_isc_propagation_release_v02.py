"""Publish the corrected propagation edition and its claim-by-assignment index."""
from __future__ import annotations

from collections import Counter
from hashlib import file_digest
import json
from pathlib import Path
import re
import sys

from src.ambit.attributed_operations import encode, ref
from src.ambit.study_history import Evidence
from src.ambit.study_propagation import escape, read_json
from src.ambit.study_propagation_binding import write_once_origin


CONTRACT = Path("docs/ambit/isc_propagation_v1.json")
CONTRACT_PIN = "c25460673b5cfa98bfa3128791e1538ef7cb7c6d01c03c00011a572ddd71cbea"
PAPER_FREEZE = ("temp/isc-paper-release-003.json", "1202db98722b556917683b0c43df12328517d399162d1c5f8aa1a6c40b4e61de")
FREEZES = {
    "noaa": PAPER_FREEZE,
    "heat": PAPER_FREEZE,
    "trajectory": ("temp/trajectory-combined-20261125/manifest.json",
                   "db20cac7235b26016ed73c8f913ebcf80182a51ea452967974f91c3e4609541e"),
    "ensemble": ("temp/ensemble-campaign-20261125/frozen.json",
                 "1969cf458640c79a379511b88128ceac3d9326ee06738b376e4cfc16d2ac95a0"),
}
GAP_AUDIT = ("temp/isc-propagation-gap-audit-001/gaps.json",
             "e3cbddaabd8d37c90099d5b062c4cc8dcea1509af3d8e42129a752898ca2bdfc")
E257 = "ambit-worker-profiles-ens-e257/agent"


def pin(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def require(condition: bool, message: object) -> None:
    if not condition:
        raise ValueError(message)


def save(path: Path, data: dict) -> None:
    with path.open("xb") as stream:
        stream.write(encode(data))


def reconcile_population(assignments: dict, frozen: dict) -> set[str]:
    slots = {}
    for key, row in assignments.items():
        cell = (row["workflow"], row["block"], row["profile"])
        if key != row["id"] or cell in slots:
            raise ValueError(f"duplicate or inconsistent assignment: {key}")
        slots[cell] = key
    expected = {cell: record["id"] for cell, record in frozen.items()}
    if slots != expected:
        raise ValueError("assignment IDs do not match the frozen cells")
    return set(slots.values())


def read_frozen(receipt: dict) -> tuple[dict, dict]:
    frozen, editions = {}, {}
    for workflow, cfg in receipt["editions"].items():
        path, digest = FREEZES[workflow]
        original = read_json(Path("."), path, digest)
        root = Path(cfg["root"]) / "evidence"
        lock = read_json(root, "campaign-lock.json", cfg["campaign"])
        editions[workflow] = (root, lock)
        old_blocks = original["workflows"][workflow]["blocks"][:5]
        new_blocks = lock["workflows"][workflow]["blocks"][:5]
        require([b["id"] for b in old_blocks] == [b["id"] for b in new_blocks]
                == [f"{workflow}-{n:02d}" for n in range(1, 6)], f"frozen blocks differ: {workflow}")
        for i, (old, new) in enumerate(zip(old_blocks, new_blocks)):
            require(sorted(s["profile"] for s in old["slots"]) == list("ABCD"), "unbalanced frozen block")
            keys = ("id", "profile", "plan_sha256", "binding")
            require([[slot[k] for k in keys] for slot in old["slots"]]
                    == [[slot[k] for k in keys] for slot in new["slots"]], f"frozen assignment changed: {old['id']}")
            for j, slot in enumerate(new["slots"]):
                frozen[workflow, new["id"], slot["profile"]] = dict(
                    slot, order=j + 1,
                    original=ref(path, f"/workflows/{workflow}/blocks/{i}/slots/{j}"),
                    lock=ref(str(root / "campaign-lock.json"), f"/workflows/{workflow}/blocks/{i}/slots/{j}"))
    require(len(frozen) == 80, "expected eighty frozen cells")
    return frozen, editions


def coverage_state(measure: dict, trial: dict) -> str:
    total, coverage = measure.get("total"), measure.get("coverage", {})
    if total is not None:
        return "exact-zero" if total == 0 else "exact"
    definition = measure.get("definition") or {}
    actors = definition.get("actors") or [definition.get("actor")]
    if (trial.get("submissions", {}).get("closed_zero")
            and actors and all(actor in {"worker", "solver"} for actor in actors)
            and not coverage.get("expected")):
        return "unexecuted"
    if coverage.get("status") == "not-applicable" or (coverage.get("reason") or "").startswith("not applicable"):
        return "inapplicable"
    return "partial" if coverage.get("covered") or measure.get("subtotal") else "unresolved"


def load_replay(root: Path, expected_pin: str) -> dict:
    receipt = read_json(root, "receipt.json", expected_pin)
    for name, expected in receipt["products"].items():
        require(Path(name).name == name and pin(root / name) == expected, f"replay product mismatch: {root}/{name}")
    require(receipt["contract_sha256"] == CONTRACT_PIN, "replayed contract differs")
    return receipt


def semantic_delta(old: Path, new: Path, previous: dict, corrected: dict) -> dict:
    require(previous["products"].keys() == corrected["products"].keys(), "replay inventory changed")
    require(previous["editions"] == corrected["editions"], "evidence edition changed")
    unchanged = sorted(name for name, sha in previous["products"].items() if corrected["products"][name] == sha)
    changed = sorted(set(previous["products"]) - set(unchanged))
    require(changed == ["assignments.json", "attempts.json", "links.json", "transitions.json"], changed)
    old_rows, new_rows = [{name: read(root / name)["rows"] for name in changed} for root in (old, new)]
    original_trial, trial = [rows["assignments.json"][E257] for rows in (old_rows, new_rows)]
    writer, = trial["units"]["mean"]["verified_attempt_ids"]
    require(original_trial["science"] == trial["science"] == "pass"
            and not original_trial["units"]["mean"]["verified_attempt_ids"], "E257 verdict or prior origin differs")
    slots_changed = [slot for slot, row in old_rows["assignments.json"].items()
                     if row != new_rows["assignments.json"][slot]]

    def move_summary(old_row: dict, new_row: dict) -> bool:
        removed = [source for source in old_row["sources"] if source not in new_row["sources"]]
        require(all(source.get("member") == "output/summary.json" for source in removed)
                and [source for source in old_row["sources"] if source not in removed] == new_row["sources"],
                "unexpected evidence change in aggregation")
        new_row["sources"] = old_row["sources"]
        return bool(removed)

    trial["units"]["mean"]["verified_attempt_ids"] = []
    moved_evidence = []
    for slot in slots_changed:
        if move_summary(old_rows["assignments.json"][slot]["units"]["mean"],
                        new_rows["assignments.json"][slot]["units"]["mean"]):
            moved_evidence.append(slot)
    require(old_rows["assignments.json"] == new_rows["assignments.json"], "unexpected assignment change")
    transitions = 0
    transition_evidence = 0
    for old_row, row in zip(old_rows["transitions.json"], new_rows["transitions.json"]):
        changed_evidence = False
        for side in ("source", "destination"):
            if row["unit"] != "mean":
                continue
            if row[side] in slots_changed:
                changed_evidence |= move_summary(old_row[f"{side}_unit"], row[f"{side}_unit"])
            if row[side] == E257:
                require(row[f"{side}_unit"]["verified_attempt_ids"] == [writer], "mean transition writer disagrees")
                row[f"{side}_unit"]["verified_attempt_ids"] = []
                transitions += 1
        transition_evidence += changed_evidence
    require(old_rows["transitions.json"] == new_rows["transitions.json"] and transitions == 2,
            "unexplained matched-unit transition change")
    baseline_attempts, attempts = [rows["attempts.json"] for rows in (old_rows, new_rows)]
    require(len(attempts) == len(baseline_attempts), "attempt count changed")
    witness = [item.copy() for item in attempts if item["trial"] == E257 and item["level"] == "aggregation"]
    witness.sort(key=lambda row: row["sequence"])
    require([(w["sequence"], w["state"], w.get("publication")) for w in witness] ==
            [(26, "success", "created"), (32, "failed", None), (36, "success", "reused")],
            "E257 publication witness differs")
    require(witness[0]["id"] == writer and all(w.get("publication_proof") for w in (witness[0], witness[2])),
            "E257 publication proof missing")
    enriched = []
    for old_attempt, new_attempt in zip(baseline_attempts, attempts):
        if "publication" in new_attempt:
            require(new_attempt["level"] == "aggregation", "unexpected publication")
            enriched.append(dict(id=new_attempt["id"], trial=new_attempt["trial"], publication=new_attempt.pop("publication")))
            proof = new_attempt.pop("publication_proof")
            removed = [address for address in old_attempt["sources"] if address not in new_attempt["sources"]]
            require(all(address in proof for address in removed), "previous evidence missing from publication proof")
            move_summary(old_attempt, new_attempt)
        if new_attempt["id"] == writer:
            require(new_attempt.pop("verified_effect") is True, "writer did not verify")
        require(old_attempt == new_attempt, f"unexplained attempt change: {old_attempt['id']}")
    baseline_links, links = [rows["links.json"] for rows in (old_rows, new_rows)]
    added, strengthened, comparable = [], [], []
    known = {(link["trial"], link["kind"], link["origin"], link["consumer"]): link
             for link in baseline_links if link["kind"] == "aggregation-produces-mean"}
    for link in links:
        if link["trial"] == E257 and link["kind"] in {"aggregation-produces-mean", "aggregation-reuses-mean"}:
            added.append(link)
            continue
        if link["kind"] == "aggregation-produces-mean":
            key = (link["trial"], link["kind"], link["origin"], link["consumer"])
            old_sources = known[key]["sources"]
            require(all(address in link["sources"] for address in old_sources), "aggregation replaced existing evidence")
            if link["sources"] != old_sources:
                strengthened.append(dict(trial=link["trial"], attempt=link["origin"]))
            link["sources"] = old_sources
        comparable.append(link)
    require(comparable == baseline_links and len(added) == 2, "unexplained relation changes")
    require(write_once_origin([(25, 1, "unknown"), (26, 1, "success"), (36, 1, "success")]) is None,
            "ambiguous earlier writer must remain unresolved")
    return dict(changed_products=changed, unchanged_products=unchanged, assignments_changed=slots_changed,
                conclusion_changed=[E257], assignments_with_summary_address_moved=moved_evidence,
                attempts_before=len(baseline_attempts), attempts_after=len(attempts), e257=witness,
                mean_transition_rows_changed=transitions, transition_rows_with_address_moved=transition_evidence,
                new_relations=added, publication_fields_added=enriched,
                existing_mean_relations_with_added_proof=strengthened, ambiguous_writer_negative="unresolved")


def ledger_row(trial: dict, claim: str, scientific_unit: object, actor: object, operation: str,
               window: str, expected: list, covered: list, subtotal: int | float | None,
               total: int | float | None, state: str, stop: object, sources: list, **extra) -> dict:
    return dict(assignment=trial["id"], workflow=trial["workflow"], block=trial["block"], profile=trial["profile"],
                claim=claim, scientific_unit=scientific_unit, actor=actor, operation=operation,
                window=window, expected=expected, covered=covered, witnessed_subtotal=subtotal,
                exact_total=total, coverage_state=state, scientific_verdict=trial["science"],
                execution="no-job-accepted" if trial["submissions"]["closed_zero"] else trial["state"],
                first_missing_evidence=stop, sources=sources, **extra)


def measure_rows(trial: dict, definition: dict, evidence: Path, gaps: dict) -> list[dict]:
    rows = []
    for claim, measure in sorted(trial["work"].items()):
        scope = measure.get("coverage") or {}
        m = measure.get("definition") or {}
        state = coverage_state(measure, trial)
        stop = None
        if state == "inapplicable":
            stop = scope.get("reason") if scope.get("status") != "not-applicable" else "no eligible interval for this window"
        elif state == "unexecuted":
            stop = "no job accepted; no worker operation could execute in this window"
        elif state in {"partial", "unresolved"}:
            stop = scope.get("reason") or "required population or observation unavailable"
        sources = list(scope.get("sources") or trial["sources"])
        interval_gaps = dict(scope.get("gaps", {}))
        if trial["workflow"] == "noaa":
            missing = set(scope.get("unavailable", []))
            for claim_window, witnesses, explanation in (
                ("worker_image_proxy_connects_with_transfer", gaps["strict_transfer_gaps"],
                 "worker host transfer source rejected an unsupported socket operation"),
                ("worker_exit_", gaps["missing_application_starts"],
                 "Slurm terminated the rank before an application-start marker was published"),
                ("worker_marker_", gaps["missing_application_starts"],
                 "Slurm terminated the rank before an application-start marker was published"),
            ):
                if not claim.startswith(claim_window):
                    continue
                category = "strict_transfer_gaps" if claim_window == "worker_image_proxy_connects_with_transfer" else (
                    "missing_application_starts")
                for i, witness in enumerate(witnesses):
                    affected = missing.intersection(witness.get("unavailable", [witness.get("unit")]))
                    if witness["trial"] == trial["id"] and affected:
                        interval_gaps.update({unit: explanation for unit in affected})
                        sources.append(ref(GAP_AUDIT[0], f"/{category}/{i}"))
        rows.append(ledger_row(trial, claim, definition["units"], m.get("actor") or m.get("actors"),
            m.get("operation") or claim, measure.get("window") or m.get("window") or "unqualified",
            scope.get("expected", []), scope.get("covered", []), measure.get("subtotal"), measure.get("total"),
            state, stop, sources, unit=measure.get("unit"),
            interval_gaps=interval_gaps, unavailable=scope.get("unavailable", []),
            event_ids=measure.get("row_ids", []), observation=measure.get("observation"),
            evidence_root=str(evidence), published_history=str(evidence.parent / "workflows" / trial["workflow"] / "history")))
    return rows


def units_rows(trial: dict, root: Path, attempts: dict) -> list[dict]:
    rows = []
    for name, unit in trial["units"].items():
        if name == "mean":
            writers = [attempts[attempt] for attempt in unit["verified_attempt_ids"]]
            state = ("verified" if writers else "ambiguous-ownership" if unit["status"] == "verified"
                     else "unexecuted" if not unit["attempt_ids"] else "unresolved")
            rows.append(ledger_row(trial, "ensemble-mean-publication", name, "login", "aggregate",
                "serialized tool calls through trial closure",
                unit["attempt_ids"], unit["verified_attempt_ids"], len(writers),
                None, state, None if writers else "checked output has no supported originating call"
                if state == "ambiguous-ownership" else "no verified mean publication",
                unit["sources"] + [proof for a in writers for proof in a.get("publication_proof", [])],
                ownership=state, unit_verdict=unit["status"], evidence_root=str(root)))
            continue
        status = unit["status"]
        state = ("exact-membership" if unit["membership_complete"] else "unexecuted" if status == "unexecuted"
                 else "failed-science" if status == "failed" else "partial" if unit["memberships"] else "unresolved")
        rows.append(ledger_row(trial, "verified-scientific-unit-and-resource", name, "scientific worker",
            "verify unit and link resource use", "observed attempts through independent checker",
            unit["attempt_ids"], unit["verified_attempt_ids"], len(unit["memberships"]), None, state,
            None if state == "exact-membership" else "no accepted attempt for this unit" if state == "unexecuted"
            else "no verified delivery for this unit" if state == "failed-science"
            else "complete resource membership not established", unit["sources"], unit_verdict=status,
            memberships=unit["memberships"], evidence_root=str(root)))
    return rows


def heat_iteration_rows(trial: dict, root: Path, inputs: Evidence) -> list[dict]:
    run = trial["id"].split("/")[0]
    name = f"{run}/agent-records.tar.gz"
    rows = []
    measure = trial["work"]["solve_iterations"]
    scope = measure["coverage"]
    for source in scope["sources"]:
        if not source["pointer"].startswith("/outcome/cases/"):
            continue
        result = inputs.record(source)
        job = str(result["job"])
        if job not in scope["expected"]:
            raise ValueError(f"unexpected solver job: {job}")
        solver = (result.get("science") or {}).get("solver") or {}
        iterations = solver.get("iterations")
        missing = job not in scope["covered"]
        require(missing == (iterations is None), f"unexplained solver outcome: {job}")
        proof = [source]
        stop = None
        if missing:
            archive = inputs.archive(name)
            for member in sorted(archive):
                if not re.fullmatch(r"journal/call-[0-9a-f]{64}/slurm/accepted\.json", member):
                    continue
                if str(inputs.record(ref(name, member=member)).get("job_id")) != job:
                    continue
                prefix = member.removesuffix("slurm/accepted.json")
                stderr = prefix + "work/slurm.stderr"
                require("MPI_File_open" in archive[stderr].decode(errors="replace")
                        and "/shared-project/seed.petsc" in archive[stderr].decode(errors="replace")
                        and prefix + "work/solver.json" not in archive
                        and result["accounting_state"] == "FAILED", f"iteration gap cause differs: {job}")
                proof.extend(ref(name, member=prefix + leaf) for leaf in (
                    "slurm/accepted.json", "slurm/accounting.json", "work/slurm.stderr", "slurm/scientific-verdict.json"))
                stop = "direct seed open failed in MPI_File_open before an iteration record was published"
            require(stop is not None, f"missing raw solver evidence: {job}")
        rows.append(ledger_row(trial, "accepted-solve-iterations", f"grid-{result['grid']}", "solver",
            "report PETSc iterations", "one accepted solve through its checker", [job], [] if missing else [job],
            iterations, iterations, "unresolved" if missing else "exact-zero" if iterations == 0 else "exact", stop,
            proof, job=job, scheduler_verdict=result["accounting_state"], evidence_root=str(root)))
    return rows


def host_rows(trial: dict, slot: dict, root: Path, inputs: Evidence, host_gaps: dict) -> list[dict]:
    rows = []
    run = trial["id"].split("/")[0]
    for channel in ("network-connect", "network-transfer", "network-dns"):
        expected = sorted(slot["binding"]["hosts"])
        gaps, covered, proofs = {}, [], []
        for host in expected:
            name = f"{run}/sealed-inputs/{host}.json"
            address = ref(name, f"/replay/native_source_audit/sources/{channel}")
            source = inputs.record(address)
            proofs.append(address)
            recorded = host_gaps.get((trial["id"], host, channel))
            require((source["status"] == "clean") == (recorded is None), f"host gap receipt disagrees: {name}/{channel}")
            if recorded:
                require(recorded["receipt_sha256"] == inputs.pins[name], f"gap audit receipt differs: {name}")
                gaps[host] = recorded["evidence_stop"]
                proofs.append(recorded["audit_source"])
            else:
                covered.append(host)
        state = "exact" if not gaps else "partial" if covered else "unresolved"
        rows.append(ledger_row(trial, f"host-source-coverage/{channel}", "host-channel recording",
            "all observed host processes", channel, "sealed host capture", expected, covered, len(covered),
            len(covered) if not gaps else None, state, gaps or None, proofs,
            evidence_root=str(root), unit="clean host sources",
            interval_gaps=gaps))
    return rows


def publish_ledgers(root: Path, receipt: dict, output: Path) -> dict:
    assignments = read(root / "assignments.json")["rows"]
    tries = {item["id"]: item for item in read(root / "attempts.json")["rows"]}
    frozen, editions = read_frozen(receipt)
    reconcile_population(assignments, frozen)
    _, gap_pin = GAP_AUDIT
    audit = read_json(Path("."), GAP_AUDIT[0], gap_pin)
    host_gaps = {(g["trial"], g["host"], g["source"]): dict(g, audit_source=ref(GAP_AUDIT[0], f"/host_source_gaps/{i}"))
                 for i, g in enumerate(audit["host_source_gaps"])}
    roster, ledger, heat_gaps = [], [], []
    for workflow, (evidence_root, lock) in editions.items():
        cfg = receipt["editions"][workflow]
        table = read_json(evidence_root.parent / "workflows" / workflow, "table/manifest.json", cfg["table"])
        pins = dict(lock["sealed"])
        for name, digest in table["sources"].items():
            require(pins.setdefault(name, digest) == digest, f"conflicting coverage evidence digest: {name}")
        inputs = Evidence(evidence_root, pins)
        for trial in sorted((a for a in assignments.values() if a["workflow"] == workflow), key=lambda a: a["id"]):
            slot = frozen[workflow, trial["block"], trial["profile"]]
            archive = trial["id"].replace("/agent", "/agent-records.tar.gz")
            require(trial["transcript"]["ordinary_sha256"] == lock["sealed"][archive],
                    f"ordinary record provenance differs: {trial['id']}")
            roster.append(dict(assignment=trial["id"], workflow=workflow, block=trial["block"],
                profile=trial["profile"], order=slot["order"], plan_sha256=slot["plan_sha256"],
                ordinary_archive_sha256=lock["sealed"][archive], science=trial["science"],
                no_job_accepted=trial["submissions"]["closed_zero"], accepted_jobs=trial["submissions"]["accepted"],
                status=trial["state"], archive=ref(str(evidence_root / archive)),
                execution="original-assignment", release_action="offline sealed replay",
                sources=[slot["original"], slot["lock"]]))
            ledger.extend(measure_rows(trial, cfg, evidence_root, audit))
            ledger.extend(units_rows(trial, evidence_root, tries))
            ledger.extend(host_rows(trial, slot, evidence_root, inputs, host_gaps))
            if workflow == "heat":
                cases = heat_iteration_rows(trial, evidence_root, inputs)
                ledger.extend(cases)
                heat_gaps.extend(row for row in cases if row["coverage_state"] == "unresolved")
            if trial["id"] == E257:
                refusal, = [a for a in tries.values() if a["trial"] == E257 and a["sequence"] == 32
                             and a["level"] == "aggregation"]
                response, = [s for s in refusal["sources"] if s.get("member", "").endswith("/operation-result.json")]
                payload = inputs.record(response)
                require(payload["exit_code"] == 1
                        and payload["output"] == "aggregation requires each of the four declared member IDs exactly once",
                        "E257 call 32 rejection does not match sealed result")
        inputs.read.cache_clear()
        inputs.archive.cache_clear()
    require({row["job"] for row in heat_gaps} == {"14994", "14995", "14997", "15000"}
            and len({row["assignment"] for row in heat_gaps}) == 3, "heat iteration exception inventory differs")
    require(sum(row["no_job_accepted"] for row in roster) == 15, "expected 15 pre-submission closures")
    host_rows_ = [r for r in ledger if r["claim"].startswith("host-source-coverage/")]
    require(sum(len(row["interval_gaps"]) for row in host_rows_) == len(host_gaps) == 26,
            "host gap ledger does not reconcile")
    require(sum(len(r["expected"]) for r in host_rows_ if r["claim"].endswith("/network-transfer")) == 340,
            "host population does not reconcile")
    exclusions = [
        dict(name="T995", classification="fresh post-collection agent repeat, outside 80",
             evidence="temp/paper-five-block-trajectory-t310-repeat-20261125-trajectory-03/repeat-ledger.jsonl"),
        dict(name="T251–T270", classification="earlier LAMMPS agent series, outside primary combined-observer series",
             evidence=FREEZES["trajectory"][0]),
        dict(name="NOAA block 06 (RM221–RM224)", classification="fresh supplemental agent assignments, outside 80",
             evidence="temp/paper-five-block-noaa-06/ledger.jsonl"),
        dict(name="RF913/RF914 and fixed controls", classification="fixed controller controls, outside agent denominator",
             evidence="temp/noaa-stability-20261126-001/rf913-final.json"),
    ]
    corrections = [
        dict(workflow="noaa", kind="sealed reread", result="verified executable-lifetime connections and coverage boundaries"),
        dict(workflow="heat", kind="sealed reread", result="closed file sources, seed and iteration coverage"),
        dict(workflow="trajectory", kind="sealed reread", result="T310 delivery recovery and corrected job/resource joins",
             original_preserved="ambit-worker-profiles-traj-t310/agent"),
        dict(workflow="ensemble", kind="sealed reread", result="independent member and forcing coverage; E257 mean provenance"),
    ]
    outcome = {w: dict(Counter(row["science"] for row in roster if row["workflow"] == w)) for w in editions}
    summary = dict(assignments=len(roster), claims=len(ledger), outcomes=outcome, pre_submission=15,
                   host_source_gaps=26, heat_iteration_gap_jobs=sorted(row["job"] for row in heat_gaps),
                   heat_iteration_gap_assignments=sorted({row["assignment"] for row in heat_gaps}),
                   claim_states=dict(Counter(row["coverage_state"] for row in ledger)))
    save(output / "reconciliation.json", dict(schema="ambit.isc-assignment-reconciliation/v1",
        freezes={w: dict(path=p, sha256=d) for w, (p, d) in FREEZES.items()}, rows=roster,
        exclusions=[dict(item, sha256=pin(Path(item["evidence"]))) for item in exclusions], corrections=corrections,
        summary=summary))
    save(output / "coverage-ledger.json", dict(schema="ambit.isc-claim-coverage/v1", receipt_sha256=pin(root/"receipt.json"),
        gap_audit=dict(path=GAP_AUDIT[0], sha256=gap_pin), rows=ledger, summary=summary))
    return summary


def checked_execution(directory: Path, action: str) -> dict:
    receipt = read(directory / "execution.json")
    require(receipt["results"][action]["returncode"] == 0, f"{action} did not pass: {directory}")
    for name, digest in receipt["sha256"].items():
        require(Path(name).name == name and pin(directory / name) == digest, f"execution file changed: {directory}/{name}")
    for name, digest in receipt["revision"].items():
        require(pin(Path(name)) == digest, f"source revision changed: {name}")
    return receipt


def final_manifest(verification: Path, focused: Path, suite: Path, output: Path) -> None:
    verified = checked_execution(verification, "verification")
    acceptance = read(verification / "acceptance.json")
    replays = {side: Path(acceptance["replay"][side]) for side in ("left", "right")}
    replay_pin = acceptance["replay"]["receipt_sha256"]
    receipts = {side: load_replay(path, replay_pin) for side, path in replays.items()}
    executions = {side: checked_execution(path.parent, "replay") for side, path in replays.items()}
    tests = {"focused": focused, "suite": suite}
    tests_receipts = {key: checked_execution(directory, "tests") for key, directory in tests.items()}
    expected_revision = verified["revision"]
    require(len({readout["python"] for readout in [verified, *executions.values(), *tests_receipts.values()]}) == 1,
            "replay and test environments differ")
    require(all(readout["revision"] == expected_revision for readout in (*executions.values(), *tests_receipts.values())),
            "replay and tests were run at different revisions")
    require(all(r == receipts["left"] for r in receipts.values()), "verified products differ")

    def reference(path: Path) -> dict:
        return dict(path=str(path), sha256=pin(path))

    def command(action: str, directory: Path, **settings) -> list[str]:
        return ["env", "AMBIT_ANSIBLE_LIMIT=localhost", "./deploy/ansible/run_white_lion_ansible.sh",
                "deploy/ansible/isc_propagation_local_v01.yml", "-i", "localhost,",
                "-e", f"propagation_action={action}", "-e", f"propagation_output={directory}",
                *[part for name, val in settings.items() for part in ("-e", f"propagation_{name}={val}")]]

    test_results = {}
    for label, directory in tests.items():
        log = directory / "tests.log"
        lines = log.read_text().splitlines()
        totals = {outcome: int(n) for n, outcome in re.findall(r"(\d+) (passed|skipped|failed|errors?)", lines[-1])}
        require(totals.get("passed", 0) > 0 and not (totals.get("failed") or totals.get("error") or totals.get("errors")),
                f"test totals unavailable: {label}")
        test_results[label] = dict(totals=totals, skip_reasons=[line for line in lines if line.startswith("SKIPPED ")],
            log=reference(log), receipt=reference(directory/"execution.json"), command=command(label, directory))
    verification_args = verified["results"]["verification"]["argv"]
    verify_command = command("verify", verification, replay_left=replays["left"], replay_right=replays["right"],
        receipt_sha256=replay_pin, previous=acceptance["replay"]["previous"],
        previous_sha256=acceptance["replay"]["previous_sha256"], baseline=verification_args[5])
    r = receipts["left"]
    manifest = dict(schema="ambit.isc-propagation-corrected-release/v2",
        contract=reference(CONTRACT), inputs=dict(freezes=read(verification/"reconciliation.json")["freezes"],
            editions=r["editions"], raw_evidence_read=r["inputs_read"], rank_ablation=r["rank_ablation"],
            gap_audit=dict(path=GAP_AUDIT[0], sha256=GAP_AUDIT[1])),
        canonical_replay=dict(root=str(replays["left"]), receipt_sha256=replay_pin, product_sha256=r["products"],
                              command=command("replay", replays["left"].parent)),
        repeated_replay=dict(root=str(replays["right"]), receipt_sha256=replay_pin,
                             command=command("replay", replays["right"].parent)),
        previous_replay=dict(root=acceptance["replay"]["previous"],
                             receipt_sha256=acceptance["replay"]["previous_sha256"]),
        acceptance=reference(verification/"acceptance.json"), verification_command=verify_command,
        coverage=reference(verification/"coverage-ledger.json"),
        reconciliation=reference(verification/"reconciliation.json"), tests=test_results,
        python=verified["python"], revision=expected_revision, summary=acceptance["coverage_ledger"])
    save(output, manifest)
    print(json.dumps(dict(manifest=str(output), sha256=pin(output), summary=manifest["summary"],
                          tests={key: v["totals"] for key, v in test_results.items()}), sort_keys=True))


if __name__ == "__main__":
    final_manifest(*(Path(arg) for arg in sys.argv[1:]))
