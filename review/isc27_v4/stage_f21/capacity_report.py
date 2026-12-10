"""List measured spool headroom for every host before every qualification launch."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
order = ["01", "s3c-02-f21", "s3c-03-f21", "s3c-04-f21", "s3c-05-f21",
         "s3-01-f21", "e1", "chain", "s3c-01-f21r2", "s3c-02-f21r2"]
checks = [HERE / ("preflight-" + name) for name in order]
rows = {}
runs = []
for path in checks:
    values = [json.loads(p.read_bytes()) for p in path.glob("*.json")]
    if len(values) != 20:
        continue
    runs.append(path.name.removeprefix("preflight-"))
    for v in values:
        assert v["free_bytes"] >= v["reserve_bytes"] + v["margin_bytes"]
        rows.setdefault(v["host"], []).append(v["free_bytes"])

lines = ["# Pre-run free space by host", "",
         "Available MiB on the recorder filesystem, rounded down. The local reserve is 1024 MiB. "
         "Each preflight required another 256 MiB available. Each preflight directory retains the exact byte counts. "
         "Column 01 precedes the earlier-candidate S3c-01 attempt.", "",
         "| Host | " + " | ".join(runs) + " |", "|---|" + "---:|" * len(runs)]
for host, values in sorted(rows.items()):
    assert len(values) == len(runs)
    lines.append("| " + host + " | " + " | ".join(str(v // 2**20) for v in values) + " |")
(HERE / "capacity.md").write_text("\n".join(lines) + "\n")
