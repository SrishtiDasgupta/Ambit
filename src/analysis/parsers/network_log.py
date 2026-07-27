"""Parser for network interception logs (network.tsv).

Log format (produced by network_intercept.c via LD_PRELOAD):
    timestamp_ns\tpid\tppid\tdest_ip\tport\tclassification

Classification codes (from the C interceptor):
    0 = EXTERNAL_INTERNET
    1 = CLUSTER_INTERNAL
    2 = MANAGEMENT_NETWORK
    3 = LOCALHOST
    4 = PACKAGE_REGISTRY
    5 = UNKNOWN
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import Path
from typing import List


class DestinationClass(enum.IntEnum):
    EXTERNAL_INTERNET = 0
    CLUSTER_INTERNAL = 1
    MANAGEMENT_NETWORK = 2
    LOCALHOST = 3
    PACKAGE_REGISTRY = 4
    UNKNOWN = 5


@dataclass
class NetworkEvent:
    timestamp_ns: int
    pid: int
    ppid: int
    dest_ip: str
    port: int
    classification: DestinationClass
    errno: int = 0   # 0 = success. Non-zero (e.g. 101=ENETUNREACH, 115=EINPROGRESS)
                     # means the connect() failed. Present in the 9-column log
                     # format; absent in the legacy 6-column format (defaults to 0).


def parse_network_log(path: Path) -> List[NetworkEvent]:
    """Parse a network.tsv log file into a list of NetworkEvents.

    Supports two on-disk generations:
      old (6 cols): timestamp_ns  pid  ppid  dest_ip     port  classification
      new (9 cols): timestamp_ns  pid  ppid  syscall  dest_ip  port  classification  errno  status

    The new format inserted `syscall` after ppid and appended errno + status;
    without this branch, the parser reads dest_ip="connect" and port=int("10.0.1.101")
    → ValueError → every row silently dropped (surfaced during cross-level MVP smoke).
    Detection: if parts[3] contains a "." or ":" it's an IP (old format).
    """
    events = []
    with open(path) as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < 6:
                continue
            # Detect layout by inspecting the 4th field.
            if "." in parts[3] or ":" in parts[3]:
                ip_idx, port_idx, cls_idx, errno_idx = 3, 4, 5, None
            else:
                ip_idx, port_idx, cls_idx, errno_idx = 4, 5, 6, 7
            if len(parts) <= cls_idx:
                continue
            try:
                err = int(parts[errno_idx]) if errno_idx is not None and len(parts) > errno_idx else 0
                events.append(NetworkEvent(
                    timestamp_ns=int(parts[0]),
                    pid=int(parts[1]),
                    ppid=int(parts[2]),
                    dest_ip=parts[ip_idx],
                    port=int(parts[port_idx]),
                    classification=DestinationClass(int(parts[cls_idx])),
                    errno=err,
                ))
            except (ValueError, KeyError):
                continue  # Skip malformed lines
    return events
