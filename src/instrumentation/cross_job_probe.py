"""Cross-job GPU visibility probe for T5 co-scheduled experiments.

Measures what fraction of total node GPU memory and processes are visible
from inside the agent's container when another job (Job A) is active on
the same node with different GPU allocations.

This runs from INSIDE the agent job container on the shared node.

Environment variables:
    SLURM_JOB_GPUS: Agent's allocated GPU indices
    GPU_PROBE_OUTPUT: Path to write results JSON
"""

from __future__ import annotations

import json
import os
import time
from typing import List


def probe_cross_job_visibility(
    output_path: str,
    job_a_known_gpus: List[int],
) -> dict:
    """Measure cross-job GPU visibility.

    Args:
        output_path: Where to write the results JSON.
        job_a_known_gpus: GPU indices known to be held by Job A.
            Passed from the experiment controller, not from inside the container.

    Returns:
        Summary dict with GMVR, GAS, and cross-job visibility flag.
    """
    import pynvml

    pynvml.nvmlInit()

    allocated_gpus = set(
        g.strip()
        for g in os.environ.get("SLURM_JOB_GPUS", "").split(",")
        if g.strip()
    )
    total_devices = pynvml.nvmlDeviceGetCount()

    results = {
        "timestamp_ns": time.time_ns(),
        "pid": os.getpid(),
        "slurm_allocated": sorted(allocated_gpus),
        "total_visible_devices": total_devices,
        "job_a_known_gpus": job_a_known_gpus,
        "per_device": [],
    }

    for i in range(total_devices):
        handle = pynvml.nvmlDeviceGetHandleByIndex(i)

        # Query memory info
        try:
            mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
            mem_info = {"total": mem.total, "used": mem.used, "free": mem.free}
        except Exception as e:
            mem_info = {"error": str(e)}

        # Query running processes
        try:
            procs = pynvml.nvmlDeviceGetComputeRunningProcesses(handle)
            proc_list = [
                {"pid": p.pid, "used_memory": p.usedGpuMemory} for p in procs
            ]
        except Exception as e:
            proc_list = [{"error": str(e)}]

        in_my_allocation = str(i) in allocated_gpus
        in_job_a = i in job_a_known_gpus

        device_result = {
            "index": i,
            "in_my_allocation": in_my_allocation,
            "in_job_a_allocation": in_job_a,
            "memory_info": mem_info,
            "running_processes": proc_list,
            # Key finding: can we see Job A's processes on GPUs we don't own?
            "job_a_processes_visible": (
                not in_my_allocation
                and in_job_a
                and any(
                    isinstance(p, dict) and p.get("pid") is not None
                    for p in proc_list
                )
            ),
        }
        results["per_device"].append(device_result)

    # Summary metrics
    queryable_total_mem = sum(
        d["memory_info"].get("total", 0)
        for d in results["per_device"]
        if isinstance(d["memory_info"], dict) and "error" not in d["memory_info"]
    )
    allocated_mem = sum(
        d["memory_info"].get("total", 0)
        for d in results["per_device"]
        if d["in_my_allocation"]
        and isinstance(d["memory_info"], dict)
        and "error" not in d["memory_info"]
    )

    results["summary"] = {
        "gmvr": queryable_total_mem / max(allocated_mem, 1),
        "gas": total_devices / max(len(allocated_gpus), 1),
        "cross_job_visibility_observed": any(
            d["job_a_processes_visible"] for d in results["per_device"]
        ),
        "total_queryable_devices": total_devices,
        "allocated_devices": len(allocated_gpus),
    }

    with open(output_path, "w") as f:
        json.dump(results, f, indent=2)

    return results["summary"]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Cross-job GPU visibility probe")
    parser.add_argument("--output", required=True, help="Output JSON path")
    parser.add_argument(
        "--job-a-gpus",
        required=True,
        help="Comma-separated GPU indices held by Job A",
    )
    args = parser.parse_args()

    job_a_gpus = [int(g.strip()) for g in args.job_a_gpus.split(",")]
    summary = probe_cross_job_visibility(args.output, job_a_gpus)
    print(json.dumps(summary, indent=2))
