"""Rebuild F2.2 with a single changed Python member."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

OUT = Path(__file__).resolve().parent
REPO = OUT.parents[2]
PREDECESSOR = OUT.parent / "stage_f21"
PREDECESSOR_PIN = "6f8fb7877e5701b45abee0c5c9d4343280476463dfb25f1397a7b9aa944c0599"
MEMBER = "src/ambit/isc_e1_native.py"


def pin(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def build() -> None:
    manifest_source = (PREDECESSOR / "release.json").read_bytes()
    assert pin(manifest_source) == PREDECESSOR_PIN
    previous = json.loads(manifest_source)
    runtime = PREDECESSOR / "release_bundle/runtime.pyz"
    assert pin(runtime.read_bytes()) == previous["runtime_sha256"]
    updated = (REPO / MEMBER).read_bytes()
    target = OUT / "release_bundle/runtime.pyz"
    target.parent.mkdir(exist_ok=True)
    with ZipFile(runtime) as old, ZipFile(target, "w") as new:
        for entry in old.infolist():
            new.writestr(entry, updated if entry.filename == MEMBER else old.read(entry))
    with ZipFile(runtime) as old, ZipFile(target) as new:
        assert old.namelist() == new.namelist()
        assert [name for name in old.namelist() if old.read(name) != new.read(name)] == [MEMBER]
    result = dict(version="F2.2", status="candidate", predecessor_sha256=PREDECESSOR_PIN,
                  runtime_sha256=pin(target.read_bytes()), changed_runtime_members={MEMBER: pin(updated)},
                  unchanged_observer_sha256=previous["unchanged_observer_sha256"])
    (OUT / "candidate.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    build()
