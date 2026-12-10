"""Read per-file Darshan counters without inferring missing observations."""
from __future__ import annotations

import re


POSIX_COUNTERS = {"POSIX_OPENS", "POSIX_FILENOS", "POSIX_DUPS", "POSIX_READS", "POSIX_BYTES_READ"}


def posix_records(stdout: str, stderr: str) -> dict:
    flags = [line for line in (stdout + "\n" + stderr).splitlines()
             if "POSIX" in line and re.search(r"\b(incomplete|partial|truncat\w*)\b", line, re.IGNORECASE)]
    files = {}
    for line in stdout.splitlines():
        if not line.startswith("POSIX\t"):
            continue
        module, rank, record, counter, value, path, mount, fstype = line.split("\t")
        if counter not in POSIX_COUNTERS:
            continue
        key = (int(rank), record)
        item = files.setdefault(key, dict(rank=int(rank), record_id=record, path=path,
                                         mount=mount, filesystem=fstype, counters={}))
        if item["path"] != path or item["mount"] != mount or item["filesystem"] != fstype or counter in item["counters"]:
            raise ValueError(f"contradictory POSIX evidence for {module} {key}")
        integer = int(value)
        item["counters"][counter] = integer if integer >= 0 else None
    version = re.search(r"^#\s*darshan log version:\s*(\S+)", stdout, re.IGNORECASE | re.MULTILINE)
    return dict(files=list(files.values()), completeness_warnings=flags,
                log_format_version=version[1] if version else None)


def qualify_fixture(rank: int, stdout: str, stderr: str) -> dict:
    """For a dedicated non-MPI log, bind the log to an external Slurm rank witness."""
    result = posix_records(stdout, stderr)
    paths = {file["path"]: file for file in result["files"]}
    expected = ("/e4/shared", f"/e4/rank-{rank}")
    for path in expected:
        counters = paths.get(path, {}).get("counters", {})
        if any(counters.get(counter) != 1 for counter in ("POSIX_OPENS", "POSIX_READS", "POSIX_BYTES_READ")):
            raise ValueError(f"rank {rank}: missing one-byte open/read witness for {path}")
    return dict(result, fixture_rank=rank, supported=not result["completeness_warnings"],
                absent_path_has_posix_record=f"/e4/absent-{rank}" in paths)
