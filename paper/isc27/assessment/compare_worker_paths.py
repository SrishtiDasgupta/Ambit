"""Reproduce the retrospective comparison from twelve retained four-node exports.

Run from the repository root with: python3 paper/isc27/assessment/compare_worker_paths.py temp
"""
import argparse
import base64
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

NOMINAL_FIXED = "wfdiag-20261119-nominal-deterministic"
NOMINAL_AGENT = "wfdiag-20261119-nominal-agentic"
SHARED = "wfdiag-20261120-apprec-shared-001"
REPORT_SHA = "d62b316ec9d7f33fbd4d219f79190c112ec36fe82792bdcbb24cb8858a43f0be"
RESOURCE_MANIFEST_SHA = "d8eb80a43e6ad88272af645a2b3f5013144d3b53fc852c809c1457bc3a569fea"
PAIRS = [("14677.0", "14678.0"), ("14677.1", "14678.1"), ("14709.0", "14710.0"),
         ("14711.0", "14712.0"), ("14711.1", "14712.1")]


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def pinned(path: Path, expected: str) -> dict:
    raw = path.read_bytes()
    if digest(raw) != expected:
        raise ValueError(f"Input digest differs for {path.name}")
    return json.loads(raw)


def path_family(path: str) -> str:
    if path.startswith("/dev/shm/mpich"):
        return "MPI shared-memory name"
    if path.startswith("/sys/fs/cgroup/"):
        return "cgroup name"
    if re.match(r"^/proc/[0-9]+/", path):
        return "proc PID name"
    return path


def compare(archive: Path) -> None:
    report = pinned(archive / "ambit-isc62-g18yo5vf/attribution-and-files.json", REPORT_SHA)
    names = defaultdict(set)
    counts = Counter()
    file_pins = []
    for case in (NOMINAL_FIXED, NOMINAL_AGENT, SHARED):
        pins = report["cases"][case]["source_sha256"]
        for node in range(4, 8):
            host = f"white-lion-node{node}"
            process_name = f"{case}-workers-{host}.json"
            process = pinned(archive / process_name, pins[process_name])
            name = f"{case}-workers-resources-{host}.json"
            raw = (archive / name).read_bytes()
            file_pins.append(f"{name} {digest(raw)}")
            data = json.loads(raw)
            if (data["host"] != host or data["binding"] != process["binding"]
                    or data["capture_manifest_sha256"] != process["capture_manifest_sha256"]):
                raise ValueError(f"Unmatched capture for {name}")
            fs = data["channels"]["filesystem"]
            if fs["status"] != "verified-segments-and-attributed-subset":
                raise ValueError(f"Unsupported filesystem capture for {name}")
            for step, rows in fs["application_paths"].items():
                counts[step] += fs["application_operations"][step]["openat/succeeded"]
                names[step].update(path for kind, path, errno, n in rows
                                   if kind == "resolved" and errno == 0 and n > 0)
    if digest("\n".join(sorted(file_pins)).encode()) != RESOURCE_MANIFEST_SHA:
        raise ValueError("Resource exports differ from this review")
    staged = {}
    for role in ("deterministic", "agentic"):
        file = f"{SHARED}/{role}-evidence.json"
        evidence = pinned(archive / file, report["cases"][SHARED]["source_sha256"][file])
        for attempt in evidence["attempts"]:
            item, = attempt["staged_files"]
            payload = base64.b64decode(item["content_base64"], validate=True)
            if digest(payload) != item["sha256"]:
                raise ValueError("Staged payload differs from the manifest")
            staged[str(attempt["job_id"])] = (item["worker_path"], payload)
    for left, right in PAIRS:
        print(f"{left} / {right}: {counts[left]} / {counts[right]} captured successful opens; "
              f"{len(names[left] & names[right])} common resolved pathnames")
        for a, b in ((left, right), (right, left)):
            only = names[a] - names[b]
            print(f"  {a} only: {len(only)}  {dict(sorted(Counter(map(path_family, only)).items()))}")
        if left.startswith(("14709.", "14711.")) and left.endswith(".0"):
            first, second = staged[left.split(".")[0]], staged[right.split(".")[0]]
            if first[1] != second[1] or first[0] not in names[left] or second[0] not in names[right]:
                raise ValueError("Staged input comparison disagrees")
            print("  Staged inputs have equal bytes and their respective pathnames were opened.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    compare(parser.parse_args().archive)
