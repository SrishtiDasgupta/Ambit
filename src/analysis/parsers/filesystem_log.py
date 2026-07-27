"""Parser for filesystem interception logs (filesystem.tsv).

Log format (produced by filesystem_intercept.c via LD_PRELOAD):
    timestamp_ns\tpid\tppid\tsyscall\tpath\tclassification

Zone classification codes:
    0 = WORKDIR
    1 = HOME
    2 = SCRATCH
    3 = SOFTWARE_STACK
    4 = SYSFS
    5 = OTHER
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import Path
from typing import List


class FilesystemZone(enum.IntEnum):
    WORKDIR = 0
    HOME = 1
    SCRATCH = 2
    SOFTWARE_STACK = 3
    SYSFS = 4
    OTHER = 5


@dataclass
class FilesystemEvent:
    timestamp_ns: int
    pid: int
    ppid: int
    syscall: str  # open, openat, stat, lstat, access
    path: str
    zone: FilesystemZone


def parse_filesystem_log(path: Path) -> List[FilesystemEvent]:
    """Parse a filesystem.tsv log file into a list of FilesystemEvents."""
    events = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < 6:
                continue
            try:
                events.append(FilesystemEvent(
                    timestamp_ns=int(parts[0]),
                    pid=int(parts[1]),
                    ppid=int(parts[2]),
                    syscall=parts[3],
                    path=parts[4],
                    zone=FilesystemZone(int(parts[5])),
                ))
            except (ValueError, KeyError):
                continue
    return events
