"""Read structured application-validation feedback and subsequent NOAA job use.

python3.11 -m docs.ambit.figures.policy_decision_paths audit temp/policy-decision-paths.json
python3 -m docs.ambit.figures.policy_decision_paths plot temp/policy-decision-paths.json docs/ambit/figures/policy_decision_paths.png
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tarfile


def check(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def read() -> dict:
    from docs.ambit.audit_primary_policy_math import EDITIONS as histories
    from docs.ambit.figures.primary_operator_views import HISTORIES
    from src.ambit.study_rank_runtime_ablation import EDITIONS, pinned

    edition, lock_pin = EDITIONS["noaa"]
    root = Path("temp") / edition / "rebuilt/evidence"
    lock = pinned(root / "campaign-lock.json", lock_pin)
    history_pin = HISTORIES["NOAA"][1]
    history = pinned(Path(histories["NOAA"]) / "history/history.json", history_pin)
    check(history["campaign_manifest_sha256"] == lock_pin, "history belongs to another edition")
    blocks = {b["id"]: b["slots"] for b in lock["workflows"]["noaa"]["blocks"]}
    cells = []
    for block in range(1, 6):
        block_id = f"noaa-{block:02d}"
        for slot in blocks[block_id]:
            key = slot["id"]
            t = history["trials"][key]
            run, controller = key.split("/")
            name = f"{run}/{controller}-records.tar.gz"
            data = (root / name).read_bytes()
            pin = lock["sealed"][name]
            check(sha256(data).hexdigest() == pin and t["block"] == block_id, key)
            refusals, missing = [], []
            seen = set()
            with tarfile.open(fileobj=BytesIO(data)) as archive:
                for call in t["calls"]:
                    source = call.get("result")
                    if not source:
                        missing.append(call["call"])
                        continue
                    check(source["source"] == name and source["pointer"] == "", str(source))
                    check(source["member"] not in seen, str(source))
                    seen.add(source["member"])
                    raw = json.load(archive.extractfile(source["member"]))
                    output = raw.get("output")
                    if not isinstance(output, str):
                        continue
                    try:
                        structured = json.loads(output)
                    except ValueError:
                        continue
                    if (isinstance(structured, dict) and structured.get("stage") == "application-validation"
                            and structured.get("state") == "rejected"):
                        check(raw["exit_code"] != 0, str(source))
                        refusals.append(dict(sequence=call["sequence"], call=call["call"],
                                            error=structured["error"], member=source["member"]))
                check(seen == {m.name for m in archive.getmembers()
                               if m.isfile() and m.name.endswith("/operation-result.json")}, key)
            row = dict(block=block, profile=t["profile"], assignment=key, refusals=refusals,
                       calls_without_result=missing, archive=name, archive_sha256=pin)
            if t["profile"] == "D":
                job, = t["jobs"]
                refusal, = refusals
                check(job["science"] == "pass" and refusal["sequence"] < job["sequence"], key)
                accepted, = [c for c in t["calls"] if c["call"] == job["call"]]
                proposal, = accepted["proposals"]
                address = proposal["address"]
                check(address["source"] == name and proposal["tool"]["id"] == job["call"], key)
                request = str(Path(address["member"]).with_name("request.json"))
                with tarfile.open(fileobj=BytesIO(data)) as archive:
                    messages = json.load(archive.extractfile(request))["messages"]
                reply, = [m for m in messages if m.get("role") == "tool"
                          and m.get("tool_call_id") == refusal["call"]]
                wrapper = json.loads(reply["content"])
                feedback = json.loads(wrapper["output"])
                check(wrapper["exit_code"] != 0 and feedback == {"state": "rejected",
                      "stage": "application-validation", "error": refusal["error"]}, request)
                prep = t["preparation"]
                check(all(r["sequence"] < refusal["sequence"] and r["outcome"] == "success"
                          and r["operation"] in ("copy", "acquire") for r in prep), key)
                sources = {tuple(use) for use in job["use"].values()}
                check(len(job["use"]) == 8 and len(sources) == 1 and
                      set(job["use"]) == set(job["selected"]), key)
                used, = sources
                label, = used
                check((label, set(job["selected"].values())) in
                      [("acquire", {"archive"}), ("staged-open", {"staged"})], key)
                r = t["resource_measurements"]["worker_image_proxy_connects"]
                check(r["coverage"]["full"] and r["total"] is not None, key)
                row.update(staged_items=sorted({r["item"] for r in prep}), prep_rows=[r["row"] for r in prep],
                           job=job["job"], used=label, use_evidence=job["items"],
                           accepted_call=job["call"], feedback_in_issuer_request=request,
                           worker_proxy_connects=r["total"], connect_definition=r["definition"])
            cells.append(row)
    check(len(cells) == 20 and {(r["profile"], r["block"]) for r in cells} ==
          {(p, b) for p in "ABCD" for b in range(1, 6)}, "assignment inventory")
    return dict(history_sha256=history_pin, campaign_sha256=lock_pin, cells=cells)


def plot(report: dict, target: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    cells = report["cells"]
    lookup = {(r["profile"], r["block"]): r for r in cells}
    profiles = "ABDC"
    counts = [[len(lookup[p, b]["refusals"]) for b in range(1, 6)] for p in profiles]
    d = [r for r in cells if r["profile"] == "D"]
    check(len({r["refusals"][0]["error"] for r in d}) == 1, "different feedback in D")
    inputs, routes = sorted({len(r["staged_items"]) for r in d}), ["staged-open", "acquire"]
    members = defaultdict(list)
    connects = defaultdict(set)
    for r in d:
        members[len(r["staged_items"]), r["used"]].append(r["block"])
        connects[r["used"]].add(r["worker_proxy_connects"])
    check(all(len(connects[k]) == 1 for k in routes), "plot needs per-trial connection labels")
    fig, (left, right) = plt.subplots(1, 2, figsize=(10.8, 4.9), gridspec_kw={"width_ratios": [1.12, 1]})
    fig.subplots_adjust(left=.095, right=.97, bottom=.27, top=.70, wspace=.42)
    fig.text(.055,.925,"When a submission is rejected, where does the work go?",size=19,weight="bold")
    fig.text(.055,.856,"NOAA  ·  Primary blocks 01–05  ·  One assigned trial per block and profile",size=10.5)
    cmap = LinearSegmentedColormap.from_list("events", ["#faf9f5", "#9dc5be", "#166358"])
    for ax, array, maximum in [(left, counts, max(map(max, counts))),
                               (right, [[len(members[n,k]) for k in routes] for n in inputs],4)]:
        ax.imshow(array, cmap=cmap,vmin=0,vmax=maximum,aspect="auto")
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.tick_params(length=0,pad=7)
        for i in range(len(array)-1):
            ax.axhline(i+.5,color="white",lw=2)
        for i in range(len(array[0])-1):
            ax.axvline(i+.5,color="white",lw=2)
    left.set_title("A    Recorded validation rejections",loc="left",pad=12,size=12)
    left.set(xticks=list(range(5)),xticklabels=[f"{b:02d}" for b in range(1,6)],
             yticks=list(range(4)),yticklabels=["Profile "+p for p in profiles],xlabel="Block")
    for i, series in enumerate(counts):
        for j,count in enumerate(series):
            left.text(j,i,str(count),ha="center",va="center",size=13,color="white" if count>7 else "#1c3433")
    right.set_title("B    Subsequent input use in profile D",loc="left",pad=12,size=12)
    right.set(yticks=range(len(inputs)),yticklabels=[f"{n} staged" for n in inputs],
              xticks=[0,1],xticklabels=["Used staged files","Fetched all eight"])
    for i,n in enumerate(inputs):
        for j,k in enumerate(routes):
            ids = sorted(members[n,k])
            text = "·" if not ids else ", ".join(f"D{b:02d}" for b in ids)
            right.text(j,i,text,ha="center",va="center",size=12,color="#133e39")
    cx = [next(iter(connects[k])) for k in routes]
    fig.text(.565,.125,f"Worker proxy connects per job:      {cx[0]} staged     /     {cx[1]} fetched",size=9)
    fig.text(.055,.063,"A counts structured pre-submission validation replies. In B, every trial received the same May 1 operand rejection and passed science.",size=9)
    fig.savefig(target,dpi=165,facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("audit").add_argument("report", type=Path)
    chart = sub.add_parser("plot")
    chart.add_argument("report", type=Path)
    chart.add_argument("target", type=Path)
    args = parser.parse_args()
    if args.command == "audit":
        args.report.write_text(json.dumps(read(), indent=2, sort_keys=True) + "\n")
    else:
        plot(json.loads(args.report.read_text()), args.target)
