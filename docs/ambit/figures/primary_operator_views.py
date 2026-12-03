"""Recovery across four workflows and container image opens in the primary GR4J trials.

From the repository root:
python3.11 -m docs.ambit.figures.primary_operator_views audit temp/primary-operator-views.json
python3 -m docs.ambit.figures.primary_operator_views plot temp/primary-operator-views.json output/pdf/ambit_primary_operator_views.pdf
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tarfile


HISTORIES = {
    "NOAA": ("noaa", "ec90e0273e564e57efcfb435bfddc0434b47937acf096af598c612e9a5fc24de"),
    "PETSc": ("heat", "2c3e5ed33727a4faaca735c6d2cd78eb6ceaa63310cdefc762731c3d2b2d9487"),
    "LAMMPS": ("trajectory", "66155e15d39328bd30a4b6ecde9fde02c3bbea5fb31c32ead32cc5499d141dd9"),
    "GR4J": ("ensemble", "df0cabaa19075e2838eac1bf091f73a7d76313d10c55b2fb9bb3a53542df3a40"),
}
FORCING_CHECK = "9b79dc241975cc452189859a96e39251cd82b41ded59daa591331ac26bc8fb86"
RUNTIME_PATHS = {"/usr/bin/apptainer", "/usr/libexec/apptainer/bin/squashfuse_ll"}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def recovery(history: dict, ranked: dict) -> tuple[dict, dict]:
    counts = Counter(assigned=0, passed=0, no_job=0, failed_science=0, recovered=0,
                     failed_jobs=0, failed_job_ranks=0, recovered_failed_job_ranks=0, ranks=0)
    rows = {}
    assignments = set()
    for slot, trace in ranked.items():
        t = history[slot]
        profile, block = t["profile"], int(t["block"].rsplit("-", 1)[1])
        require(trace["profile"] == profile and (block, profile) not in assignments, slot)
        assignments.add((block, profile))
        sizes = trace["step_task_counts"]
        jobs = t["jobs"]
        require({j["job"] for j in jobs} == set(sizes), f"step inventory {slot}")
        require(all(j["scheduler"] in ("FAILED", "COMPLETED") for j in jobs), slot)
        failed = [j["job"] for j in jobs if j["scheduler"] == "FAILED"]
        science = t["science"]
        require((bool(jobs) and science in ("pass", "fail"))
                or (not jobs and not t["unresolved_submission"] and science in ("no_submission", "unknown")), slot)
        failed_ranks = sum(sizes[j] for j in failed)
        counts.update(assigned=1, passed=int(science == "pass"), no_job=int(not jobs),
                      failed_science=int(science == "fail"), recovered=int(science == "pass" and bool(failed)),
                      failed_jobs=len(failed), failed_job_ranks=failed_ranks,
                      recovered_failed_job_ranks=failed_ranks if science == "pass" else 0,
                      ranks=sum(sizes.values()))
        rows[slot] = dict(profile=profile, block=block, science=science, failed_jobs=failed, step_sizes=sizes)
    require(assignments == {(b, p) for b in range(1, 6) for p in "ABCD"}, "incomplete assignment population")
    return dict(counts), rows


def ordinary_member_sources(path: Path, digest: str) -> dict:
    """Predict the source of each completed member from application records alone."""
    contents = path.read_bytes()
    require(sha256(contents).hexdigest() == digest, str(path))
    result = {}
    with tarfile.open(fileobj=BytesIO(contents)) as archive:
        for item in archive:
            parts = Path(item.name)
            if not item.isfile() or parts.parent != Path("output") or parts.name == "summary.json":
                continue
            member = json.load(archive.extractfile(item))
            require(parts.stem == member["member"] and parts.stem not in result, item.name)
            result[parts.stem] = dict(job=str(member["job"]), result=item.name)
        begins = {}
        for item in archive.getmembers():
            if not item.isfile() or not item.name.endswith("/work/science-begin-0.json"):
                continue
            launch = json.load(archive.extractfile(item))
            job = str(launch["job_id"])
            argv = launch["argv"]
            script = argv.index("/contract/ensemble_model.py")
            operand = argv[script + 1]
            require(operand.startswith("/") and job not in begins and str(launch["step_id"]) == "0"
                    and launch["rank"] == 0, item.name)
            begins[job] = dict(source=operand, launch=item.name)
    for r in result.values():
        r.update(begins.get(r["job"], dict(source=None, launch=None)))
    return result


def image_events(root: Path, pins: dict, run: str, trace: dict, image_path: str) -> dict:
    from src.ambit.study_history_noaa import file_records, life_sources
    from src.ambit.study_rank_runtime_ablation import pinned
    from src.ambit.worker_profile_replay import _native_notices, _rank_process_intervals, _verified_members

    events, sources, unattributed = [], {}, []
    expected = {(int(j), 0, r) for j, n in trace["step_task_counts"].items() for r in range(n)}
    witnessed = set()
    for host, capture in trace["evidence"].items():
        path = capture["receipt"]
        require(pins[path] == capture["receipt_sha256"], path)
        receipt = pinned(root / path, pins[path])
        archive = Path(path).with_suffix(".tar.gz")
        require(receipt["archive"]["sha256"] == pins[str(archive)], path)
        require({"filesystem", "process", "success"} <= set(capture["usable_sources"]), f"coverage {path}")
        data, streams = _verified_members(root / archive, receipt, run.removeprefix("ambit-"))
        binding, terminal, life, execs = life_sources(data)
        require(binding == receipt["audit"]["binding"] and terminal == receipt["audit"]["capture_terminal"]
                and host == binding["source_host"] and terminal["boot_id"] == binding["boot_id"], path)
        start, end = binding["collectors_ready_boottime_ns"], terminal["capture_stopped_boottime_ns"]
        notices = [n for n in _native_notices(data["notices.jsonl"], host, binding["boot_id"])
                   if (n["job_id"], n["step_id"], n["global_task_id"]) in expected
                   and start <= n["callback_ns"] <= end]
        for n in notices:
            rank = n["job_id"], n["step_id"], n["global_task_id"]
            witness = capture["witnesses"]["/".join(map(str, rank))]["entry"]
            require(rank not in witnessed and n["task_pid"] == witness["task_pid"]
                    and n["notice_sequence"] == witness["notice_sequence"], f"rank identity {rank}")
            witnessed.add(rank)
        intervals, _ = _rank_process_intervals(life, execs, notices)
        by_pid = defaultdict(list)
        for execution in execs:
            by_pid[execution.tgid].append(execution)
        sources[host] = dict(receipt=path, receipt_sha256=pins[path], archive_sha256=pins[str(archive)],
                             boot=binding["boot_id"], stream_digests={k: streams[k] for k in
                             ("filesystem/filesystem.raw", "process/events.jsonl", "success/events.jsonl", "notices.jsonl")})
        operand = image_path.encode()
        for ordinal, op in file_records(data):
            if op.result < 0 or not op.object_enriched or not start <= op.entry_boot_ns <= op.exit_boot_ns <= end:
                continue
            if not ((op.resolved_path == operand and not op.resolved_path_truncated)
                    or (op.input_path == operand and not op.input_path_truncated)):
                continue
            owners = [(birth, rank) for birth, death, rank in intervals.get(op.tgid, ())
                      if birth <= op.entry_boot_ns <= op.exit_boot_ns < death]
            if not owners:
                unattributed.append([host, ordinal])
                continue
            require(len(owners) == 1, f"ambiguous lifetime {path}/{ordinal}")
            birth, rank = owners[0]
            prior = [e for e in by_pid[op.tgid] if birth <= e.boot_ns <= op.entry_boot_ns]
            latest = max(prior, key=lambda e: (e.boot_ns, e.sequence), default=None)
            exe = seq = None
            if latest and latest.cgroup_id == op.cgroup_id and not latest.filename_truncated:
                exe, seq = latest.filename.decode(), latest.sequence
            events.append(dict(host=host, record=ordinal, job=str(rank[0]), step=rank[1], rank=rank[2],
                               pid=op.tgid, birth_ns=birth, entry_ns=op.entry_boot_ns, cgroup=op.cgroup_id,
                               exe=exe, exec_sequence=seq, backing=[op.mount_namespace_inode, op.mount_id,
                               op.device_major, op.device_minor, op.inode]))
    require(witnessed == expected, f"missing rank entries {run}")
    return dict(image=image_path, sources=sources, events=events, unassigned_host_records=unattributed)


def audit() -> dict:
    from docs.ambit.audit_primary_policy_math import EDITIONS as histories
    from docs.ambit.inspect_rank_exec_context import REPORT_SHA256
    from src.ambit.study_rank_runtime_ablation import EDITIONS, pinned

    temp = Path("temp")
    ranks = pinned(temp / "paper-rank-runtime-ablation-20261129.json", REPORT_SHA256)["workflows"]
    recovery_totals, trials = {}, {}
    ensemble_history = {}
    for title, (name, digest) in HISTORIES.items():
        history = pinned(Path(histories[title]) / "history/history.json", digest)
        recovery_totals[title], trials[title] = recovery(history["trials"], ranks[name]["trials"])
        if name == "ensemble":
            ensemble_history = history["trials"]
    edition, lock = EDITIONS["ensemble"]
    root = temp / edition / "rebuilt/evidence"
    pins = pinned(root / "campaign-lock.json", lock)["sealed"]
    forcing = pinned(temp / edition / "verification.json", FORCING_CHECK)
    checks = {r["trial"]: r for r in forcing["trials"]}
    require(checks.keys() == trials["GR4J"].keys(), "GR4J trial population")
    profiles = {p: Counter(assigned=0, members=0, forcing=0, jobs=0, failed_jobs=0, image=0,
                           named_runtime=0, unlabelled=0, other_named=0) for p in "ABCD"}
    source_trials = {p: Counter() for p in "ABCD"}
    comparison = Counter()
    for slot, t in trials["GR4J"].items():
        run = slot.split("/")[0]
        plan = run + "/plan.json"
        configured = pinned(root / plan, pins[plan])["image"]
        check = checks[slot]
        require(check["profile"] == t["profile"] and {j["id"] for j in check["jobs"]} == t["step_sizes"].keys()
                and check["science"] == t["science"]
                and {j["id"] for j in check["jobs"] if j["state"] == "FAILED"} == set(t["failed_jobs"]), slot)
        evidence = image_events(root, pins, run, ranks["ensemble"]["trials"][slot], configured)
        events = evidence["events"]
        rows = check["totals"]
        records_path = run + "/agent-records.tar.gz"
        ordinary = ordinary_member_sources(root / records_path, pins[records_path])
        members, inputs = {}, set()
        positive_forcing = 0
        for job in check["jobs"]:
            for member in job["completed"]:
                require(member not in members, f"duplicate completed member {slot}")
                members[member] = (job["id"], job["source"])
            opened = [e for e in job["opens"] if e["result"] >= 0]
            positive_forcing += len(opened)
            if job["completed"]:
                require(len(opened) == 1 and opened[0]["operand"] == job["source"], job["id"])
                inputs.add(str(Path(job["source"]).parent))
        require(len(members) == rows["members"] and positive_forcing == rows["forcing_opens"], slot)
        if not members and not ordinary:
            verdict = "no_completed_member"
        elif set(ordinary) != set(members) or any(r["source"] is None for r in ordinary.values()):
            verdict = "unresolved_member_or_launch"
        elif all((r["job"], r["source"]) == members[m] for m, r in ordinary.items()):
            verdict = "same_sources"
        else:
            verdict = "different_sources"
        comparison[verdict] += 1
        copied = rows["copied_bytes"] > 0
        successful_copies = [r for r in ensemble_history[slot]["preparation"]
                             if r["operation"] == "copy" and r["outcome"] == "success"]
        require(copied == bool(successful_copies) and
                all(r["item"] == "USW00014739.dly" for r in successful_copies), f"staged forcing {slot}")
        source_trials[t["profile"]][f"copy={copied}; successful member sources={','.join(sorted(inputs))}"] += 1
        counts = dict(assigned=1, members=rows["members"], forcing=rows["forcing_opens"], jobs=rows["jobs"],
                      failed_jobs=len(t["failed_jobs"]), image=len(events),
                      named_runtime=sum(e["exe"] in RUNTIME_PATHS for e in events),
                      unlabelled=sum(e["exe"] is None for e in events),
                      other_named=sum(e["exe"] is not None and e["exe"] not in RUNTIME_PATHS for e in events))
        profiles[t["profile"]].update(counts)
        t.update(counts=counts, image_evidence=evidence, plan_sha256=pins[plan], copied_bytes=rows["copied_bytes"],
                 copy_rows=[r["row"] for r in successful_copies], completed_member_source_directories=sorted(inputs),
                 ordinary_records_sha256=pins[records_path], ordinary_member_source_predictions=ordinary,
                 ordinary_vs_witnessed_sources=verdict)
    return dict(rank_report_sha256=REPORT_SHA256, history_digests=HISTORIES, forcing_check_sha256=FORCING_CHECK,
                ensemble_campaign_sha256=lock, recovery=recovery_totals, profiles=profiles,
                ensemble_source_trials=source_trials, ordinary_vs_witnessed_sources=comparison, trials=trials)


def plot(report: dict, target: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.lines import Line2D

    fig = plt.figure(figsize=(10, 6.6))
    fig.subplots_adjust(left=.14, right=.94, bottom=.17, top=.77)
    grid = fig.add_gridspec(1, 2, width_ratios=(1, 1.22), wspace=.48)
    left, right = (fig.add_subplot(grid[0, i]) for i in range(2))
    fig.text(.055,.94,"Two views of work inside a Slurm allocation", fontsize=20, weight="bold")
    fig.text(.055,.883,"Primary blocks 01–05   ·   Five assigned agent trials per profile and workflow", fontsize=11)
    labels = list(HISTORIES)
    for y, w in enumerate(labels):
        row = report["recovery"][w]
        left.barh(y, row["passed"], height=.36, color="#dae4e7")
        left.barh(y, row["recovered"], height=.36, color="#126273")
        left.text(row["passed"]+.45, y, f'{row["recovered"]} / {row["passed"]}', va="center", fontsize=10)
    left.set(xlim=(0,26), xticks=[0,5,10,15,20], yticks=range(4), yticklabels=labels,
             xlabel="Scientifically successful trials")
    left.set_title("A    A successful trial can contain a failed job", loc="left", fontsize=11, pad=16)
    left.legend(handles=[Line2D([0],[0],color="#126273",lw=6,label="Contained a Slurm-failed job"),
                         Line2D([0],[0],color="#dae4e7",lw=6,label="All successful trials")],
                loc="upper left", bbox_to_anchor=(-.02,1.0), frameon=False, fontsize=9)
    right.set_title("B    Worker file opens across GR4J profiles", loc="left", fontsize=11, pad=16)
    styles = [("forcing","o","#93511b","Scientific forcing file"), ("named_runtime","s","#21839b","Image, named runtime process"),
              ("image","D","#253e54","Image, all rank-linked opens")]
    for y,p in enumerate("ABCD"):
        r = report["profiles"][p]
        for key,mark,color,_ in styles:
            x = r[key]
            right.plot(x,y,marker=mark,color=color,ms=7)
            right.text(x,y-.16,str(x),ha="center",va="bottom",color=color,fontsize=9)
    right.legend(handles=[Line2D([],[],marker=m,ls="",color=c,label=label) for _,m,c,label in styles],
                 loc="upper left",bbox_to_anchor=(-.02,1.0),frameon=False,fontsize=9)
    right.set(xlim=(0,max(r["image"] for r in report["profiles"].values())*1.12),
              yticks=range(4),yticklabels=["Profile "+p for p in "ABCD"],xlabel="Observed successful opens over five trials")
    for ax in (left,right):
        ax.set_ylim(3.6,-1.45)
        ax.spines["left"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["top"].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.set_axisbelow(True)
        ax.grid(axis="x",color="#e4e7e8",lw=.7)
    fig.text(.055,.062,"A uses Slurm states and the final scientific verdict. B counts native open records once per rank-linked process.",fontsize=9)
    fig.text(.055,.033,"Named runtime opens are a subset of image opens. An open counts an operation irrespective of bytes read or cache state.",fontsize=9)
    fig.savefig(target)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("audit").add_argument("report", type=Path)
    policy = commands.add_parser("policy-table")
    policy.add_argument("report", type=Path)
    policy.add_argument("sha256")
    chart = commands.add_parser("plot")
    chart.add_argument("report", type=Path)
    chart.add_argument("pdf", type=Path)
    args = parser.parse_args()
    if args.command == "audit":
        args.report.write_text(json.dumps(audit(), indent=2, sort_keys=True) + "\n")
    elif args.command == "policy-table":
        from src.ambit.study_policy_evidence import paper_table
        from src.ambit.study_rank_runtime_ablation import pinned

        report = pinned(args.report, args.sha256)
        require(report.get("schema") == "ambit.isc-policy-evidence/v1", "unsupported policy evidence schema")
        print(paper_table(report["cells"]), end="")
    else:
        plot(json.loads(args.report.read_text()), args.pdf)
