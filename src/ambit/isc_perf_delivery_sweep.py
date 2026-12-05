"""Run independent per-rate captures on one host. Preserve failures and receipts."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile


RATES = (1000, 4000, 16000, 64000, 256000, 0)


def native_tails(report: dict) -> dict:
    """Authenticate and read the last archived segment for the two JSONL terminals."""
    result = {}
    storage = report.get("terminal", {}).get("storage") or {}
    for role in ("process", "success"):
        if role not in storage.get("archive_terminal_receipts", {}):
            continue
        receipt = storage["archive_terminal_receipts"][role]
        root = Path(receipt["archive_root"]) / "streams" / receipt["stream_id"]
        def pinned(path, expected):
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f"{path} differs from its receipt")
            return data
        terminal = json.loads(pinned(root / "terminal.json", receipt["terminal_sha256"]))
        if (terminal["source_context"]["channel"] != role or terminal["stream_id"] != receipt["stream_id"]
                or terminal["source_context"]["capture_session_id"] != report["terminal"]["session_id"]):
            raise ValueError("terminal source differs")
        last = terminal["segments"][-1]
        directory = root / f'{last["ordinal"]:020d}'
        descriptor = json.loads(pinned(directory / "commit.json", last["descriptor_sha256"]))
        if descriptor["stream_id"] != receipt["stream_id"] or descriptor["ordinal"] != last["ordinal"]:
            raise ValueError("final segment source differs")
        payload = pinned(directory / "payload", descriptor["payload_sha256"])
        offset = 0
        record = None
        for _ in range(descriptor["record_count"]):
            size = int.from_bytes(payload[offset:offset+8], "big")
            if size <= 0 or offset+8+size > len(payload):
                raise ValueError("invalid native frame")
            offset += 8
            record = payload[offset:offset+size]
            offset += size
        if offset != len(payload) or not record:
            raise ValueError("incomplete terminal segment")
        result[role] = dict(record=json.loads(record), terminal_sha256=receipt["terminal_sha256"],
                            final_descriptor_sha256=last["descriptor_sha256"])
    return result


def sweep(work: Path, host: str, mode: str) -> None:
    with tarfile.open(work / "results.tar.gz", "x:gz") as archive:
        for index, rate in enumerate(RATES):
            root = work.parent / f"{work.name}-{index}"
            root.mkdir(mode=0o755)
            for name in ("probe.py", "bench", "bench.c", "inventory", "baseline.json", "default.json"):
                (root / name).symlink_to(work / name)
            command = [sys.executable, "-I", "-S", "-B", str(root / "probe.py"), "run",
                       str(root), mode, host, str(root / "inventory"), str(rate)]
            proc = subprocess.run(command, capture_output=True, timeout=600)
            evidence = root / mode
            evidence.mkdir(exist_ok=True)
            record = dict(rc=proc.returncode, stderr=proc.stderr.decode(errors="replace"),
                          stdout=proc.stdout.decode(errors="replace"), offered=rate)
            report = evidence / "report.json"
            if report.is_file():
                try:
                    record["native_tails"] = native_tails(json.loads(report.read_bytes()))
                except (KeyError, ValueError, IndexError, OSError) as exc:
                    record["native_tail_error"] = repr(exc)
            (evidence / "execution.json").write_text(json.dumps(record, sort_keys=True))
            for path in sorted(evidence.rglob("*")):
                if path.is_file() and path.suffix in (".json", ".stderr"):
                    archive.add(path, f"{index}/{path.relative_to(evidence)}", recursive=False)


if __name__ == "__main__":
    if sys.argv[1] == "tails":
        print(json.dumps(native_tails(json.loads(Path(sys.argv[2]).read_bytes()))))
    else:
        sweep(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
