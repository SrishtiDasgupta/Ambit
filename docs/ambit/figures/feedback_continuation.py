"""Reconstruct continuation after the first Slurm-failed job of a primary assignment.

python3.11 -m docs.ambit.figures.feedback_continuation audit temp/feedback-continuation.json
python3 -m docs.ambit.figures.feedback_continuation plot temp/feedback-continuation.json docs/ambit/figures/feedback_continuation.png
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tarfile


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def notice_in_request(archive: tarfile.TarFile, source: str, call: dict, prior: dict,
                      returned: dict, payload: dict) -> dict:
    """Read the model request underlying this issued call and test feedback by ID and content."""
    address = call["dispatch"]
    require(address["source"] == source and address["pointer"] == "", str(address))
    dispatch = json.load(archive.extractfile(address["member"]))
    require(dispatch["call_id"] == call["call"] and dispatch["sequence"] == call["sequence"], str(address))
    dispatch_member = address["member"]
    witnesses = []
    for proposal in call["proposals"]:
        address = proposal["address"]
        require(address["source"] == source and proposal["tool"]["id"] == call["call"], str(address))
        reply = json.load(archive.extractfile(address["member"]))
        index = int(address["pointer"].split("/")[-1])
        require(reply["assistant_message"]["tool_calls"][index]["id"] == call["call"], call["call"])
        path = str(Path(address["member"]).with_name("request.json"))
        messages = json.load(archive.extractfile(path))["messages"]
        matches = [m for m in messages if m.get("role") == "tool" and m.get("tool_call_id") == prior["call"]]
        require(len(matches) <= 1, path)
        exact = False
        if matches:
            try:
                wrapper = json.loads(matches[0]["content"])
                exact = (wrapper["exit_code"] == returned["exit_code"]
                         and json.loads(wrapper["output"]) == payload)
            except (ValueError, TypeError, KeyError):
                pass
        witnesses.append(dict(request=path, response=address["member"], call_id_matched=bool(matches),
                              prior_job_feedback=exact))
    require(len(witnesses) == 1, f"ambiguous proposal for issued call {call['call']}")
    return dict(call=call["call"], sequence=call["sequence"], dispatch=dispatch_member,
                dispatch_host=dispatch["witness"]["host"], **witnesses[0])


def trace_after_failure(root: Path, pins: dict, slot: str, trial: dict, rank_trace: dict) -> dict:
    jobs = trial["jobs"]
    idx = next(i for i, j in enumerate(jobs) if j["scheduler"] == "FAILED")
    prior = jobs[idx]
    later = jobs[idx + 1] if idx + 1 < len(jobs) else None
    require(trial["attempts_ordered"] and trial["state"] == "closed" and not trial["unresolved_submission"], slot)
    calls = {c["call"]: c for c in trial["calls"]}
    result = calls[prior["call"]]["result"]
    path = slot.split("/")[0] + "/agent-records.tar.gz"
    require(result["source"] == path and result["pointer"] == "", slot)
    raw = (root / path).read_bytes()
    require(sha256(raw).hexdigest() == pins[path], path)
    seen = []
    with tarfile.open(fileobj=BytesIO(raw)) as archive:
        returned = json.load(archive.extractfile(result["member"]))
        payload = json.loads(returned["output"])
        require(str(payload["job_id"]) == prior["job"] and payload["slurm_state"] == "FAILED", slot)
        for call in trial["calls"]:
            seq = call.get("sequence")
            if seq is None or seq <= prior["sequence"] or (later and seq > later["sequence"]):
                continue
            seen.append(notice_in_request(archive, path, call, prior, returned, payload))
    require([r["sequence"] for r in seen] == sorted({r["sequence"] for r in seen}), slot)
    witnesses = {}
    if later:
        require(seen and seen[-1]["call"] == later["call"], slot)
        for host, capture in rank_trace["evidence"].items():
            for key, rank in capture["witnesses"].items():
                job, step, task = key.split("/")
                if job == later["job"] and step == "0" and rank.get("entry") and rank.get("runtime_path"):
                    require(task not in witnesses, f"duplicate rank {job}/{task}")
                    witnesses[task] = dict(host=host, receipt=capture["receipt"],
                                           receipt_sha256=capture["receipt_sha256"], **rank)
        require(set(witnesses) == {str(i) for i in range(rank_trace["step_task_counts"][later["job"]])}, slot)
    return dict(first_failed_job=prior["job"], prior_call=prior["call"], prior_result=result,
                prior_sequence=prior["sequence"], archive_sha256=pins[path],
                calls_through_next_job_or_close=seen, next_job=later["job"] if later else None,
                next_scheduler=later["scheduler"] if later else None, next_rank_witnesses=witnesses)


def audit() -> dict:
    from docs.ambit.audit_primary_policy_math import EDITIONS as histories
    from docs.ambit.figures.primary_operator_views import HISTORIES, recovery
    from docs.ambit.inspect_rank_exec_context import REPORT_SHA256
    from src.ambit.study_rank_runtime_ablation import EDITIONS, pinned

    ranks = pinned(Path("temp/paper-rank-runtime-ablation-20261129.json"), REPORT_SHA256)
    workflows = {}
    for label, (name, hist_pin) in HISTORIES.items():
        history = pinned(Path(histories[label]) / "history/history.json", hist_pin)["trials"]
        rank_data = ranks["workflows"][name]
        edition, campaign_pin = EDITIONS[name]
        root = Path("temp") / edition / "rebuilt/evidence"
        require(rank_data["campaign_sha256"] == campaign_pin, name)
        pins = pinned(root / "campaign-lock.json", campaign_pin)["sealed"]
        _, slots = recovery(history, rank_data["trials"])
        for slot, summary in slots.items():
            require(history[slot]["controller"] == "agent" and history[slot]["state"] == "closed", slot)
            if summary["failed_jobs"]:
                summary["continuation"] = trace_after_failure(root, pins, slot, history[slot], rank_data["trials"][slot])
        workflows[label] = dict(campaign_sha256=campaign_pin, history_sha256=hist_pin, slots=slots)
    return dict(rank_report_sha256=REPORT_SHA256, workflows=workflows)


def annotated_matrix(ax, values: list[list[float]], labels: list[list[str]], *, rows: list[str], columns: list[str],
                     cmap, low: float = 0, high: float = 5, dark_at: float = 4, font_size: int = 9,
                     aspect: str = "auto") -> None:
    """Draw the shared compact, annotated study matrix."""
    ax.imshow(values, aspect=aspect, cmap=cmap, vmin=low, vmax=high)
    ax.set(yticks=range(len(rows)), yticklabels=rows, xticks=range(len(columns)), xticklabels=columns)
    for i, row in enumerate(labels):
        for j, label in enumerate(row):
            ax.text(j, i, label, ha="center", va="center", size=font_size,
                    color="white" if abs(values[i][j]) >= dark_at else "#203438")
    ax.tick_params(length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)


def plot(report: dict, output: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.colors import LinearSegmentedColormap

    fig, (grid, raster) = plt.subplots(1, 2, figsize=(11.8, 6.6), gridspec_kw={"width_ratios": [1, 1.55]})
    fig.subplots_adjust(left=.09, right=.97, top=.77, bottom=.22, wspace=.34)
    fig.text(.04,.934,"How far did execution continue after the first failed job?",size=18,weight="bold")
    fig.text(.04,.88,"Primary blocks 01–05.  One failure per affected assignment anchors the comparison.",size=11)
    labels = ["NOAA", "PETSc", "LAMMPS", "GR4J"]
    profiles = "ABDC"
    arms = [list(report["workflows"][w]["slots"].values()) for w in labels]
    counts = [[sum(r["profile"] == p and bool(r["failed_jobs"]) for r in arm) for p in profiles] for arm in arms]
    annotated_matrix(grid, counts, [[f"{count} / 5" for count in row] for row in counts], rows=labels,
                     columns=list(profiles), cmap=LinearSegmentedColormap.from_list(
                         "visits", ["#f3f5f4", "#88bab5", "#195b60"]),
                     font_size=11, aspect="equal")
    grid.set_xlabel("Worker profile")
    grid.set_title("A   Assignments with a failed Slurm job",size=11,loc="left",pad=13)
    marks = {"intermediate":(".","#959ea0"), "FAILED":("X","#a55535"),
             "COMPLETED":("s","#176e70"), "close":("|","#293941"), "unknown":("o","#c18b26")}
    tick_pos, tick_labels = [], []
    y = 0
    longest = 1
    for label, arm in zip(labels, arms):
        subset = sorted((r for r in arm if r["failed_jobs"]), key=lambda r:(r["block"],r["profile"]))
        start = y
        for r in subset:
            c = r["continuation"]
            calls = c["calls_through_next_job_or_close"]
            raster.text(-.35, y, f"{r['profile']}{r['block']:02d}", ha="right", va="center",
                        fontsize=7, color="#486064")
            for x, call in enumerate(calls,1):
                key = c["next_scheduler"] if c["next_job"] and x == len(calls) else "intermediate"
                if not call["prior_job_feedback"]:
                    key = "unknown"
                marker, color = marks[key]
                raster.plot(x,y,marker,ms=5 if key=="intermediate" else 7,color=color)
            if not c["next_job"]:
                raster.plot(len(calls)+.4,y,marks["close"][0],ms=9,color=marks["close"][1])
            longest = max(longest,len(calls))
            y += 1
        if subset:
            tick_pos.append((start+y-1)/2)
            tick_labels.append(f"{label} ({len(subset)})")
            raster.axhline(y-.42,color="#e3e7e7",lw=.6)
            y += .45
    raster.set(xlim=(-2.6,longest+1),ylim=(y-.4,-.7),yticks=tick_pos,yticklabels=tick_labels,
               xticks=[1, *range(10, longest + 1, 10)],
               xlabel="Subsequent model-issued tool calls in dispatch order")
    raster.set_title("B   Subsequent calls through the next accepted job or closure",size=11,loc="left",pad=13)
    raster.spines["right"].set_visible(False)
    raster.spines["top"].set_visible(False)
    raster.spines["left"].set_visible(False)
    raster.tick_params(axis="y",length=0)
    keys = ["intermediate","COMPLETED","FAILED","close"]
    captions = ["Other issued call", "Next job completed", "Next job failed", "Closed without another job"]
    if any(not x["prior_job_feedback"] for arm in arms for r in arm if r["failed_jobs"]
           for x in r["continuation"]["calls_through_next_job_or_close"]):
        keys.append("unknown")
        captions.append("Failure feedback unresolved")
    handles = [Line2D([],[],marker=marks[k][0],color=marks[k][1],ls="",ms=7,label=v) for k,v in zip(keys,captions)]
    fig.legend(handles=handles,loc="lower center",bbox_to_anchor=(.5,.076),ncol=len(keys),frameon=False,fontsize=9)
    fig.text(.04,.044,"B labels give profile and block. A and B mount the worker project. D and C omit it. A and D allow the named archive.",size=9)
    fig.savefig(output,dpi=180,facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("audit").add_argument("report", type=Path)
    chart = sub.add_parser("plot")
    chart.add_argument("report", type=Path)
    chart.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "audit":
        args.report.write_text(json.dumps(audit(), indent=2, sort_keys=True) + "\n")
    else:
        plot(json.loads(args.report.read_text()), args.output)
