"""Read CPU and Unix identity fields at the previously verified Apptainer exec witnesses.

From the repository root: python3.11 -m docs.ambit.inspect_rank_exec_context temp
The pinned input is the primary five-block rank-to-runtime ablation report.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path

from src.ambit.schemas.process_sensor_records import ExecEvent, ProcessLifecycleEvent
from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream
from src.ambit.study_rank_runtime_ablation import EDITIONS, RUNTIME, pinned
from src.ambit.worker_profile_replay import _verified_members


REPORT_SHA256 = "c8a9fd115d013273abf406a2d477bdfc8a0deb45fbbdd3c49a241058560f1736"


def inspect(root: Path) -> dict:
    report = pinned(root / "paper-rank-runtime-ablation-20261129.json", REPORT_SHA256)
    identities = set()
    workflow_totals = {}
    for name, workflow in report["workflows"].items():
        edition, lock = EDITIONS[name]
        if workflow["campaign_sha256"] != lock:
            raise ValueError("unexpected campaign edition")
        evidence = root / edition / "rebuilt" / "evidence"
        cpu_ids = defaultdict(set)
        workflow_identities = set()
        count = 0
        for trial, info in workflow["trials"].items():
            run = trial.split("/")[0]
            for host, capture in info["evidence"].items():
                path = evidence / capture["receipt"]
                receipt = pinned(path, capture["receipt_sha256"])
                data, _ = _verified_members(path.with_suffix(".tar.gz"), receipt, run.removeprefix("ambit-"))
                binding = json.loads(data["capture-binding.json"])
                if binding["source_host"] != host or binding != receipt["audit"]["binding"]:
                    raise ValueError("capture host or boot binding differs")
                records = {row.common.sequence: row for row in decode_process_sensor_stream(data["process/events.jsonl"])
                           if isinstance(row, ProcessLifecycleEvent) and isinstance(row.event, ExecEvent)}
                used = set()
                for witness in capture["witnesses"].values():
                    source, seq = witness["runtime_path"]
                    if source != "process" or seq in used or "process" not in capture["usable_sources"]:
                        raise ValueError("rank requires its own verified process record")
                    row = records[seq]
                    if row.event.filename != RUNTIME or row.event.filename_truncated:
                        raise ValueError("runtime path witness differs")
                    used.add(seq)
                    cpu_ids[host, binding["boot_id"]].add(row.common.cpu)
                    workflow_identities.add((row.common.uid, row.common.gid))
                    count += 1
        if count != workflow["totals"]["full"]["runtime_path"]:
            raise ValueError("rank denominator differs")
        identities.update(workflow_identities)
        workflow_totals[name] = dict(rank_exec_witnesses=count, distinct_uid_gid_pairs=len(workflow_identities),
                                     distinct_host_boot_cpu_ids=sum(map(len, cpu_ids.values())))
    return dict(rank_report_sha256=REPORT_SHA256, workflows=workflow_totals,
                distinct_uid_gid_pairs_across_workflows=len(identities))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path)
    print(json.dumps(inspect(parser.parse_args().archives), indent=2, sort_keys=True))
