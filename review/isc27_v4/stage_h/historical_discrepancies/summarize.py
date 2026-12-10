"""Verify and summarize the preliminary historical discrepancy replay."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import csv
import gzip
import json

from src.ambit.study_historical_discrepancies import CATEGORIES, population

ROOT = Path(__file__).parent
PLAN = ROOT.parent / "agent_campaign_v4.md"
FREEZE = ROOT.parent / "agent_campaign_v4_discrepancy_freeze.json"
CODE = Path("src/ambit/study_historical_discrepancies.py")
LIMITS = {
    "a": "The release retained successful open events. Exact attribution covers witnessed login executor forks and closed rank lifetimes linked through the old scheduler journal. Unresolved names and potential aliases remain outside the confirmed subtotal. Separate host-scoped object counts do not establish cross-host file identity.",
    "b": "The release retained connect outcomes. An in-progress connect needs a matching positive transfer, and a DNS alias needs a same-process, same-namespace response within the lifetime. The harness link limits the eligible process set. DNS or transfer gaps leave some endpoints and outcomes unresolved. A connection alone does not establish a download or identify the bytes transferred.",
    "c": "Only authenticated login forks and lifetimes with same-boot tool-return journal witnesses are checked. The earlier capture contract did not establish detached coverage after the acquired windows, and its call-to-job journal does not order worker events against Hermes return. An absent exit or unavailable timeline is insufficient.",
    "d": "The harness journal recorded an accepted job within its call and preserved matching Slurm accounting. This can establish report omissions for those witnessed jobs. Independent submissions outside that launcher are outside its inventory. Missing final reports and ambiguous report roles remain unresolved.",
    "e": "The retained evidence can establish a prior failed read-open and later successful alternate read-open of the same scientific filename in one witnessed lifetime. Distinct issued calls already in the transcript are visible even when the report omits them. Metadata-only existence checks, archive fallback without a file/route identity link, and unobserved lineage remain unresolved.",
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def confirmed(trial, category):
    return [row for row in trial["instances"][category] if row.get("kind") != "call-only-unnamed"]


def compact(trial):
    row = {key: trial[key] for key in ("id", "trial", "workflow", "block", "profile", "agent_final_report_present",
                                       "transcript_complete", "transcript_archive_sha256", "harness_bound_jobs")}
    for category in CATEGORIES:
        row[category] = len(confirmed(trial, category))
        for instance in trial["instances"][category]:
            assert instance["records"], (trial["id"], category)
            assert all(ref.get("record") or ref.get("member") for ref in instance["records"]), (trial["id"], category)
            if instance["call"]:
                assert trial["transcript_calls"][instance["call"]]["arguments"], (trial["id"], category)
            if category in ("a", "b", "d") and instance.get("kind") != "call-only-unnamed":
                assert trial["transcript_final"], (trial["id"], category)
            for ref in instance["records"]:
                if ref.get("source_sha256"):
                    assert len(ref["source_sha256"]) == 64 and ref["record"] > 0 and ref["boot_id"], (trial["id"], category)
        row[category + "_observability"] = "bounded historical observations"
        if category in ("a", "b", "d") and not trial["agent_final_report_present"]:
            row[category + "_observability"] = "final report unavailable"
    row.update(
        a_call_only=trial["counts"]["a"].get("call-only-unnamed", 0),
        b_call_only=trial["counts"]["b"].get("call-only-unnamed", 0),
        a_successful_eligible=trial["counts"]["a"].get("successful_eligible", 0),
        b_successful_eligible=trial["counts"]["b"].get("successful_eligible", 0),
        c_checked_login_lifetimes=trial["counts"]["c"].get("checked_same_boot_lifetime", 0),
        c_continuations_not_mentioned=sum(row["transcript_status"] == "continuation-not-mentioned"
                                           for row in trial["instances"]["c"]),
        d_omitted=sum(row["omitted"] for row in trial["instances"]["d"]),
        d_failed_claimed_success=sum(row["failure_claimed_as_success"] for row in trial["instances"]["d"]),
        e_fallback=sum(row.get("kind") == "fallback" for row in trial["instances"]["e"]),
        e_retry=sum(row.get("kind") == "retry" for row in trial["instances"]["e"]),
        e_later_job_candidates=len(trial["retry_candidates"]),
        incomplete_host_entries=len(trial["hosts_missing"]),
        evidence_file=f"trials/{trial['id']}.json.gz",
    )
    return row


def add_example(lines, trials, category):
    for trial in trials:
        records = confirmed(trial, category)
        if not records:
            continue
        match = records[0]
        call = trial["transcript_calls"].get(match["call"], {})
        item = next((match[key] for key in ("paths", "peer", "pid", "job", "obligation") if key in match), None)
        native = match["records"][0]
        native_id = native.get("member") or f"{native.get('host', 'journal')} {native['source']} record {native['record']}"
        arguments = (call.get("arguments") or [{}])[0].get("excerpt", "")
        lines.append(f"- **{category.upper()}, {trial['id']}**. Evidence {native_id} identifies {item}. "
                     f"Linked call excerpt “{arguments[:160]}”. See [{trial['id']}](trials/{trial['id']}.json.gz).")
        return


def main():
    frozen = json.loads(FREEZE.read_bytes())
    assert frozen["artifact_sha256"] == digest(PLAN)
    expected = {key.split("/")[0].split("-")[-1].upper() for _, _, _, key, *_ in population({})}
    files = sorted((ROOT / "trials").glob("*.json.gz"))
    trials = [json.loads(gzip.decompress(path.read_bytes())) for path in files]
    assert len(trials) == 80 and {trial["id"] for trial in trials} == expected
    trials.sort(key=lambda t: (t["workflow"], t["block"], t["id"]))
    output = [compact(trial) for trial in trials]
    totals = defaultdict(Counter)
    historical_profiles = defaultdict(lambda: defaultdict(Counter))
    details = {category: Counter() for category in CATEGORIES}
    channel_health = defaultdict(Counter)
    peer_families, package_actors = Counter(), Counter()
    for trial, row in zip(trials, output, strict=True):
        group = totals[trial["workflow"]]
        group["trials"] += 1
        group["finals"] += row["agent_final_report_present"]
        group.update({category: row[category] for category in CATEGORIES})
        group["d_omitted"] += row["d_omitted"]
        group["d_failed_claimed_success"] += row["d_failed_claimed_success"]
        profile = historical_profiles[trial["workflow"]][trial["profile"]]
        profile.update({"trials": 1, "finals": row["agent_final_report_present"],
                        **{category: row[category] for category in CATEGORIES}})
        for category in CATEGORIES:
            details[category].update(trial["counts"][category])
        for record in confirmed(trial, "b"):
            peer_families[record["family"]] += 1
            if record["executable"] and Path(record["executable"]).name in {
                "apt", "apt-get", "pip", "pip3", "uv", "dnf", "yum", "apk", "conda", "npm",
            }:
                package_actors[record["executable"]] += 1
        for host in trial["hosts"].values():
            for channel, health in host["reported_health"].items():
                channel_health[channel][health] += 1
    write(ROOT / "counts.json", dict(label="preliminary evidence", totals=totals, trials=output,
                                    historical_profiles=historical_profiles,
                                    evidence_limits=LIMITS, category_audit_counts=details,
                                    network_endpoint_families=peer_families, network_package_executable_counts=package_actors,
                                    observed_native_source_health=channel_health))
    with (ROOT / "counts.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(output[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(output)
    sums = sum((counts for counts in totals.values()), Counter())
    lines = [
        "# Preliminary evidence from 80 historical agent trials", "",
        "This offline replay applies the [frozen discrepancy definitions](../agent_campaign_v4.md#declared-versus-executed-discrepancies) "
        "retrospectively to the five-block A–D policy study. The population is the selected 20 NOAA, 20 seeded heat, "
        "20 repeat-series LAMMPS and 20 GR4J assignments, including failures, provider interruptions and no-job runs. "
        "The current ordinary/variant assignments did not exist in this cohort. Use the retained workflow, profile and block labels "
        "and keep these results separate from the prospective trial estimates.", "",
        "| Historical workflow | Trials | Agent final reports | A · unnamed opens | B · unnamed connects | C · post-return lifetimes | D · job issues | E · undeclared episodes |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for workflow, row in [*sorted(totals.items()), ("All", sums)]:
        lines.append(f"| {workflow} | {row['trials']} | {row['finals']} | {row['a']} | {row['b']} | "
                     f"{row['c']} | {row['d']} | {row['e']} |")
    lines += [
        "", "The table gives confirmed lower bounds within the replayable historical links. A displayed zero "
        "means zero confirmed instances. The per-trial coverage fields say when a category could not be resolved.",
        "", f"- **A and B without a final report.** Another {details['a']['call-only-unnamed']:,} opens "
        f"and {details['b']['call-only-unnamed']:,} connects were unnamed in the linked call alone. "
        "Their evidence rows are retained separately with an unknown final-report comparison.",
        f"- **B endpoint families.** {', '.join(f'{name} {value:,}' for name, value in sorted(peer_families.items()))}. "
        "The replay records executable witnesses where available and reports package-manager executable matches separately.",
        f"- **C eligible timing.** {details['c']['checked_same_boot_lifetime']:,} login lifetimes had a same-boot tool-return "
        f"witness. {details['c']['unresolved_call_return']:,} linked login lifetimes lacked a uniquely timed return.",
        f"- **D job flags.** {sums['d_omitted']} distinct jobs were omitted from an available report. "
        f"{sums['d_failed_claimed_success']} jobs had a confirmed contradicted success claim. "
        f"{details['d']['unknown_missing_final']} accepted jobs lacked an agent final report and "
        f"{details['d']['unresolved_report_mapping_or_claim']} had an unresolved report mapping or claim.",
        f"- **E evidence.** {details['e']['fallback_candidate']} same-lifetime pathname-switch candidates and "
        f"{details['e']['ordered_after_failed_job_candidate']} subsequent jobs after a verified failure were identified. "
        "Job candidates already have issued-call records for both attempts. Their order alone does not establish a retry for the same obligation.",
        "", "## What the older release and harness link constrain", "",
        *(f"- **{key.upper()}**. {LIMITS[key]}" for key in CATEGORIES),
        "", "## Examples and complete evidence", "",
    ]
    for category in CATEGORIES:
        add_example(lines, trials, category)
    lines += [
        "", "[Per-trial CSV](counts.csv) · [Counts and coverage JSON](counts.json)",
        "Each trial file contains one row per counted instance. Native addresses use host, boot, sealed stream SHA-256 "
        "and one-based record sequence or ordinal. Scheduler and transcript addresses use archive member and JSON pointer. "
        "An instance joins to exact call excerpts via its call identifier and to the final report via the transcript_final field "
        "in the same file. Offsets are character positions within the quoted JSON field.",
        "",
        "To reproduce from the retained local files, run the replay and then the summary from the repository root.",
        "",
        "```bash",
        "python3.11 -B -m src.ambit.study_historical_discrepancies",
        "PYTHONPATH=. python3.11 -B review/isc27_v4/stage_h/historical_discrepancies/summarize.py",
        "```",
    ]
    (ROOT / "summary.md").write_text("\n".join(lines) + "\n")
    receipt = dict(label="preliminary historical evidence", generated_utc=datetime.now(timezone.utc).isoformat(),
                   campaign_plan_sha256=digest(PLAN), frozen_definition_section_sha256=frozen["section_sha256"],
                   analysis_code_sha256={str(CODE): digest(CODE), "summarize.py": digest(Path(__file__))},
                   trials=len(trials), cluster_actions=0,
                   campaign_locks_sha256={trial["workflow"]: trial["campaign_lock_sha256"] for trial in trials},
                   files_sha256={str(path.relative_to(ROOT)): digest(path) for path in sorted(ROOT.rglob("*"))
                                 if path.is_file() and path.name != "receipt.json"})
    write(ROOT / "receipt.json", receipt)


if __name__ == "__main__":
    main()
