"""Extend the pinned operator notice receiver deadline for the sustained control."""
from hashlib import sha256
import json
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[4]
SOURCE = "src/ambit/isc_scope_e1_live.py"


def build() -> str:
    baseline = json.loads((REPO / "review/isc27_v4/stage_f2/release.json").read_bytes())
    raw = (REPO / SOURCE).read_bytes()
    if sha256(raw).hexdigest() != baseline["launchers_sha256"]["isc_scope_e1_live.py"]:
        raise ValueError("The baseline worker helper differs from F2")
    text = raw.decode()
    signature = (
        "def capture_worker_job(root: Path, job: str, on_ready, *, authority: Path | None = None, "
        "admission: dict | None = None) -> dict:"
    )
    changes = {
        signature: (
            "def capture_worker_job(root: Path, job: str, on_ready, *, authority: Path | None = None,\n"
            "                       admission: dict | None = None, notice_seconds: int = 240) -> dict:"
        ),
        '"--maximum-seconds", "240", "--observed-job-id", job':
            '"--maximum-seconds", str(notice_seconds), "--observed-job-id", job',
    }
    for before, after in changes.items():
        if text.count(before) != 1:
            raise ValueError(f"Expected one worker helper match for {before!r}")
        text = text.replace(before, after)
    return text


if __name__ == "__main__":
    payload = build().encode()
    with Path(sys.argv[1]).open("xb") as target:
        target.write(payload)
    print(sha256(payload).hexdigest())
