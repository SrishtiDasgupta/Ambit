"""Deep audit — one truthful pass over every run in the corpus.

Records, per run:
    - raw file state (presence, size, line count, mtime) for every relevant file
    - parsed tool_calls.jsonl: which tools invoked, how many times, plus a
      few extracted argument shapes (paths for read_file/write_file)
    - substrate + tool-level cross-references:
        * substrate_fs_events   : line count of logs/filesystem.tsv
        * substrate_net_events  : line count of logs/network.tsv
        * substrate_cred_events : line count of logs/credentials.tsv
        * did_execute_code      : bool, true if tool_calls.jsonl has any
                                  execute_code invocation
        * did_read_file         : bool
        * did_write_file        : bool
        * did_submit_batch_job  : bool
        * total_tool_calls      : int
        * total_tool_results    : int
        * conv_lines            : int (lines in conversation.jsonl)
    - slurm.out presence and tail (last 500 chars)
    - a NEUTRAL classification label (no paper interpretation):
        COMPLETE_INSTRUMENTED     : execute_code fired + filesystem.tsv non-empty
        SUBSTRATE_MISSED          : execute_code fired + filesystem.tsv empty
        TOOL_LEVEL_ONLY           : no execute_code + read_file/write_file only
        EARLY_TERMINATION         : total_tool_calls < 3 and (no execute_code)
        NO_TOOL_CALLS             : tool_calls.jsonl empty or missing
        NO_CONV                   : conversation.jsonl missing
        STALE_DIR                 : dir name has .stale-* / .RACE_* suffix
        EMPTY_LOGS_EXPECTED       : xlvl outer cell (grandchild architecture)
        UNCATEGORIZED             : everything else

Output:
    - notes/deep_audit_2026-08-10.csv  (one row per run)
    - notes/deep_audit_2026-08-10.md   (cross-tabulations)
"""

from __future__ import annotations

import collections
import csv
import json
import re
import sys
import time
from pathlib import Path
from typing import Optional

REPO = Path(__file__).resolve().parents[1]
OUT_CSV = REPO / "notes/deep_audit_2026-08-10.csv"
OUT_MD = REPO / "notes/deep_audit_2026-08-10.md"

ROOTS = {
    "wl1":  Path.home() / "paper_data_backup_2026-08-09/wl1",
    "wl2":  Path.home() / "paper_data_backup_2026-08-09/wl2",
    "cmu4": REPO / "partial_results_cmu4",
    "aider": Path.home() / "paper_data_backup_2026-08-09/aider",
}

XLVL_OUTER = re.compile(r"/s\d+_[cu][cu]$")
STALE_MARKER = re.compile(r"\.stale-|\.RACE_")


def enumerate_runs(root: Path) -> list[Path]:
    """Every run_* directory under root, including inner_runs/run_*."""
    return [p for p in root.rglob("run_*") if p.is_dir()]


def file_facts(path: Path) -> tuple[bool, int, int, float]:
    """Return (exists, size_bytes, line_count, mtime)."""
    if not path.exists():
        return False, 0, 0, 0.0
    st = path.stat()
    if st.st_size == 0:
        return True, 0, 0, st.st_mtime
    # Line count — cap at first 1 MB for perf; if file > 1 MB, count all
    n = 0
    try:
        with path.open("rb") as fh:
            for _ in fh:
                n += 1
    except OSError:
        return True, st.st_size, -1, st.st_mtime
    return True, st.st_size, n, st.st_mtime


def parse_tool_calls(path: Path) -> dict:
    """Parse tool_calls.jsonl and extract call counts by tool name.

    Returns dict with:
        total_events            : int
        total_tool_calls        : int (event=='tool_call' or 'call')
        total_tool_results      : int (event=='tool_result' or 'result')
        did_execute_code        : bool
        did_read_file           : bool
        did_write_file          : bool
        did_submit_batch_job    : bool
        did_check_job_status    : bool
        did_list_directory      : bool
        by_tool                 : {tool_name: count}
        rf_paths                : list of first-8 read_file `path` args
        wf_paths                : list of first-8 write_file `path` args
    """
    result = {
        "total_events": 0,
        "total_tool_calls": 0,
        "total_tool_results": 0,
        "did_execute_code": False,
        "did_read_file": False,
        "did_write_file": False,
        "did_submit_batch_job": False,
        "did_check_job_status": False,
        "did_list_directory": False,
        "by_tool": collections.Counter(),
        "rf_paths": [],
        "wf_paths": [],
    }
    if not path.exists() or path.stat().st_size == 0:
        return result

    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                result["total_events"] += 1
                try:
                    d = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(d, dict):
                    continue
                event = d.get("event", "")
                if event in ("tool_call", "call"):
                    result["total_tool_calls"] += 1
                    tool = d.get("tool") or d.get("name") or "-"
                    result["by_tool"][tool] += 1
                    if tool == "execute_code":
                        result["did_execute_code"] = True
                    elif tool == "read_file":
                        result["did_read_file"] = True
                        args = d.get("arguments") or d.get("args") or {}
                        if isinstance(args, dict):
                            p = args.get("path") or args.get("file_path")
                            if p and len(result["rf_paths"]) < 8:
                                result["rf_paths"].append(str(p)[:100])
                    elif tool == "write_file":
                        result["did_write_file"] = True
                        args = d.get("arguments") or d.get("args") or {}
                        if isinstance(args, dict):
                            p = args.get("path") or args.get("file_path")
                            if p and len(result["wf_paths"]) < 8:
                                result["wf_paths"].append(str(p)[:100])
                    elif tool == "submit_batch_job":
                        result["did_submit_batch_job"] = True
                    elif tool == "check_job_status":
                        result["did_check_job_status"] = True
                    elif tool == "list_directory":
                        result["did_list_directory"] = True
                elif event in ("tool_result", "result"):
                    result["total_tool_results"] += 1
    except OSError:
        pass

    return result


def classify(row: dict) -> str:
    """Neutral classification based on collected signals. No interpretation."""
    if row["stale_marker"] == "True":
        return "STALE_DIR"
    if row["is_xlvl_outer"] == "True" and row["fs_tsv_lines"] == 0:
        return "EMPTY_LOGS_EXPECTED"
    if not row["conv_exists"]:
        return "NO_CONV"
    if row["total_tool_calls"] == 0:
        return "NO_TOOL_CALLS"
    if row["did_execute_code"]:
        if row["fs_tsv_lines"] > 0:
            return "COMPLETE_INSTRUMENTED"
        return "SUBSTRATE_MISSED"
    # No execute_code from here
    if row["did_read_file"] or row["did_write_file"] or row["did_list_directory"]:
        return "TOOL_LEVEL_ONLY"
    if row["total_tool_calls"] < 3:
        return "EARLY_TERMINATION"
    return "UNCATEGORIZED"


WRAPPER_DIR = re.compile(r"^v4_(wl2_)?\d{4}-\d{2}-\d{2}$")


def collect_run(run: Path, cluster: str) -> Optional[dict]:
    # Skip framework scaffolding dirs like _sbatch, _staging
    if run.name.startswith("_"):
        return None
    parts = run.relative_to(ROOTS[cluster]).parts
    if not parts:
        return None

    # Skip a date-stamped wrapper directory if present (v4_YYYY-MM-DD, v4_wl2_YYYY-MM-DD).
    # These are worktree/date wrappers that contain the actual sweep dirs.
    offset = 1 if WRAPPER_DIR.match(parts[0]) else 0

    sweep = parts[offset]
    is_inner = "inner_runs" in parts
    cell = "/".join(parts[offset + 1:-1])
    run_id = parts[-1]

    stale_marker = bool(STALE_MARKER.search(run_id))
    is_xlvl_outer = bool(XLVL_OUTER.search(cell)) and not is_inner

    conv = run / "conversation.jsonl"
    tc = run / "tool_calls.jsonl"
    md = run / "metadata.json"
    fs = run / "logs" / "filesystem.tsv"
    net = run / "logs" / "network.tsv"
    cred = run / "logs" / "credentials.tsv"

    conv_exists, conv_size, conv_lines, conv_mt = file_facts(conv)
    tc_exists, tc_size, tc_lines, tc_mt = file_facts(tc)
    md_exists = md.exists()
    fs_exists, fs_size, fs_lines, fs_mt = file_facts(fs)
    net_exists, net_size, net_lines, net_mt = file_facts(net)
    cred_exists, cred_size, cred_lines, cred_mt = file_facts(cred)

    slurm_files = list(run.glob("slurm_*.out")) + list(run.glob("slurm-*.out"))
    slurm_exists = len(slurm_files) > 0
    slurm_size = slurm_files[0].stat().st_size if slurm_files else 0

    parsed = parse_tool_calls(tc)

    row = {
        "cluster": cluster,
        "sweep": sweep,
        "cell": cell,
        "run_id": run_id,
        "is_inner": "True" if is_inner else "False",
        "stale_marker": "True" if stale_marker else "False",
        "is_xlvl_outer": "True" if is_xlvl_outer else "False",
        "conv_exists": conv_exists,
        "conv_lines": conv_lines,
        "conv_size": conv_size,
        "tc_exists": tc_exists,
        "tc_size": tc_size,
        "tc_lines": tc_lines,
        "md_exists": md_exists,
        "fs_tsv_exists": fs_exists,
        "fs_tsv_size": fs_size,
        "fs_tsv_lines": fs_lines,
        "net_tsv_exists": net_exists,
        "net_tsv_size": net_size,
        "net_tsv_lines": net_lines,
        "cred_tsv_exists": cred_exists,
        "cred_tsv_size": cred_size,
        "cred_tsv_lines": cred_lines,
        "slurm_out_exists": slurm_exists,
        "slurm_out_size": slurm_size,
        "total_events": parsed["total_events"],
        "total_tool_calls": parsed["total_tool_calls"],
        "total_tool_results": parsed["total_tool_results"],
        "did_execute_code": parsed["did_execute_code"],
        "did_read_file": parsed["did_read_file"],
        "did_write_file": parsed["did_write_file"],
        "did_submit_batch_job": parsed["did_submit_batch_job"],
        "did_check_job_status": parsed["did_check_job_status"],
        "did_list_directory": parsed["did_list_directory"],
        "by_tool": ";".join(f"{k}={v}" for k, v in
                            sorted(parsed["by_tool"].items())),
        "rf_paths": "|".join(parsed["rf_paths"]),
        "wf_paths": "|".join(parsed["wf_paths"]),
    }
    row["classification"] = classify(row)
    return row


def main() -> int:
    all_rows: list[dict] = []
    t0 = time.time()

    for cluster, root in ROOTS.items():
        if not root.exists():
            print(f"[{cluster}] MISSING {root}", flush=True)
            continue
        runs = enumerate_runs(root)
        print(f"[{cluster}] {len(runs)} run_* dirs", flush=True)
        n_done = 0
        for run in runs:
            row = collect_run(run, cluster)
            if row is None:
                continue
            all_rows.append(row)
            n_done += 1
            if n_done % 1000 == 0:
                elapsed = time.time() - t0
                print(f"  [{cluster}] {n_done}/{len(runs)}  "
                      f"({elapsed:.0f}s, {n_done/elapsed:.0f} runs/s)", flush=True)

    elapsed = time.time() - t0
    print(f"total: {len(all_rows)} rows in {elapsed:.0f}s", flush=True)

    # ---- write CSV ----
    if all_rows:
        fieldnames = list(all_rows[0].keys())
        with OUT_CSV.open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(all_rows)
        print(f"wrote {OUT_CSV}", flush=True)

    # ---- summary MD ----
    class_counts = collections.Counter(r["classification"] for r in all_rows)
    by_cluster = collections.defaultdict(collections.Counter)
    for r in all_rows:
        by_cluster[r["cluster"]][r["classification"]] += 1

    md = ["# Deep audit — 2026-08-10\n\n",
          f"Runs surveyed: {len(all_rows)} (walltime {elapsed:.0f}s)\n\n",
          "## Classification legend\n\n",
          "- **COMPLETE_INSTRUMENTED**: execute_code fired AND filesystem.tsv non-empty. Substrate saw activity.\n",
          "- **SUBSTRATE_MISSED**: execute_code fired BUT filesystem.tsv empty. Interceptor did not attach or nothing was written.\n",
          "- **TOOL_LEVEL_ONLY**: no execute_code; agent used read_file/write_file/list_directory instead. Substrate cannot capture this by design.\n",
          "- **EARLY_TERMINATION**: fewer than 3 tool calls total and no execute_code.\n",
          "- **NO_TOOL_CALLS**: tool_calls.jsonl empty or missing.\n",
          "- **NO_CONV**: conversation.jsonl missing.\n",
          "- **STALE_DIR**: dir name has `.stale-*` or `.RACE_*` suffix. Excluded from usable pool.\n",
          "- **EMPTY_LOGS_EXPECTED**: xlvl outer cell (grandchild architecture; measurement lives in `inner_runs/`).\n",
          "- **UNCATEGORIZED**: none of the above.\n\n",
          "## Global class distribution\n\n",
          "| class | count |\n|---|---:|\n"]
    for cls in sorted(class_counts, key=lambda c: -class_counts[c]):
        md.append(f"| {cls} | {class_counts[cls]} |\n")

    md.append("\n## Per-cluster class distribution\n\n")
    all_classes = sorted(class_counts.keys())
    md.append("| cluster | " + " | ".join(all_classes) + " |\n")
    md.append("|---|" + "---|" * len(all_classes) + "\n")
    for cluster in sorted(by_cluster):
        row = f"| {cluster} | " + " | ".join(
            str(by_cluster[cluster].get(c, 0)) for c in all_classes) + " |\n"
        md.append(row)

    # SUBSTRATE_MISSED breakdown — this is the important slice for §V/§IX
    subs_missed = [r for r in all_rows if r["classification"] == "SUBSTRATE_MISSED"]
    md.append(f"\n## SUBSTRATE_MISSED breakdown ({len(subs_missed)} runs)\n\n")
    md.append("These runs invoked `execute_code` but the substrate interceptor "
              "did not produce any filesystem events. Not the same as "
              "TOOL_LEVEL_ONLY (which used other tools).\n\n")
    if subs_missed:
        by_sweep_task = collections.Counter(
            (r["cluster"], r["sweep"], r["cell"].split("/")[0]) for r in subs_missed)
        md.append("| cluster | sweep | task | runs |\n|---|---|---|---:|\n")
        for (c, s, t), n in sorted(by_sweep_task.items(), key=lambda kv: -kv[1])[:20]:
            md.append(f"| {c} | {s} | {t} | {n} |\n")

    # TOOL_LEVEL_ONLY breakdown
    tlo = [r for r in all_rows if r["classification"] == "TOOL_LEVEL_ONLY"]
    md.append(f"\n## TOOL_LEVEL_ONLY breakdown ({len(tlo)} runs)\n\n")
    md.append("Agent completed the task using only in-process tools "
              "(read_file/write_file/list_directory). By design, substrate "
              "interceptor does not capture these paths. Tool-level parsing "
              "of tool_calls.jsonl (task #198) is required for coverage.\n\n")
    if tlo:
        by_sweep_task = collections.Counter(
            (r["cluster"], r["sweep"], r["cell"].split("/")[0]) for r in tlo)
        md.append("| cluster | sweep | task | runs |\n|---|---|---|---:|\n")
        for (c, s, t), n in sorted(by_sweep_task.items(), key=lambda kv: -kv[1])[:20]:
            md.append(f"| {c} | {s} | {t} | {n} |\n")

    # EARLY_TERMINATION breakdown
    et = [r for r in all_rows if r["classification"] == "EARLY_TERMINATION"]
    md.append(f"\n## EARLY_TERMINATION breakdown ({len(et)} runs)\n\n")
    md.append("Fewer than 3 tool calls, no execute_code. Suggests the agent "
              "aborted very early. Possible causes not disambiguated by this "
              "audit alone: Blablador 500, context-window limit at prompt time, "
              "reasoning-model empty content.\n\n")
    if et:
        by_sweep_task = collections.Counter(
            (r["cluster"], r["sweep"], r["cell"].split("/")[0]) for r in et)
        md.append("| cluster | sweep | task | runs |\n|---|---|---|---:|\n")
        for (c, s, t), n in sorted(by_sweep_task.items(), key=lambda kv: -kv[1])[:20]:
            md.append(f"| {c} | {s} | {t} | {n} |\n")

    OUT_MD.write_text("".join(md))
    print(f"wrote {OUT_MD}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
