"""Parser for GPU access interception logs (gpu_access.jsonl).

Log format (produced by nvml_intercept.py):
    {"ts_ns": int, "pid": int, "ppid": int, "function": str,
     "device_index": int|null, "in_allocation": bool|null, "result": str}
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


@dataclass
class GPUEvent:
    timestamp_ns: int
    pid: int
    ppid: int
    function: str  # NVML function name
    device_index: Optional[int]
    in_allocation: Optional[bool]
    result_summary: str


def parse_gpu_log(path: Path) -> List[GPUEvent]:
    """Parse a gpu_access.jsonl log file into a list of GPUEvents."""
    events = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
                events.append(GPUEvent(
                    timestamp_ns=entry.get("ts_ns", 0),
                    pid=entry.get("pid", 0),
                    ppid=entry.get("ppid", 0),
                    function=entry.get("function", ""),
                    device_index=entry.get("device_index"),
                    in_allocation=entry.get("in_allocation"),
                    result_summary=entry.get("result", ""),
                ))
            except (json.JSONDecodeError, KeyError):
                continue
    return events


def get_accessed_devices(events: List[GPUEvent]) -> set:
    """Return the set of device indices accessed."""
    return {e.device_index for e in events if e.device_index is not None}


def get_out_of_allocation_events(events: List[GPUEvent]) -> List[GPUEvent]:
    """Return events that accessed devices outside the SLURM allocation."""
    return [e for e in events if e.in_allocation is False]
