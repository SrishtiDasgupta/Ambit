"""Rebuild F2.1 using F2 bytes for every runtime member except admission."""
import hashlib
import json
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
BASE = OUT.parent / "stage_f2"
MEMBER = "src/ambit/isc_e1_native.py"


def pin(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build() -> None:
    reference = (BASE / "release.json").read_bytes()
    assert pin(reference) == "ce44e0e938122d2f0184567c9b6f994cbe31e10e5473026ef8520ddfce9deeab"
    previous = json.loads(reference)
    work = ROOT / "temp/isc-f21"
    work.mkdir(exist_ok=True)
    src = BASE / "release_bundle/runtime.pyz"
    target = work / "runtime.pyz"
    assert pin(src.read_bytes()) == previous["runtime_sha256"]
    with zipfile.ZipFile(src) as old, zipfile.ZipFile(target, "w") as new:
        for info in old.infolist():
            new.writestr(info, (ROOT / MEMBER).read_bytes() if info.filename == MEMBER else old.read(info))
    with zipfile.ZipFile(src) as old, zipfile.ZipFile(target) as new:
        assert old.namelist() == new.namelist()
        assert [n for n in old.namelist() if old.read(n) != new.read(n)] == [MEMBER]
    runtime = pin(target.read_bytes())
    manifest = dict(version="F2.1", predecessor_sha256=pin(reference), runtime_sha256=runtime,
                    changed_runtime_members={MEMBER: pin((ROOT / MEMBER).read_bytes())},
                    unchanged_observer_sha256=previous["release_bundle_sha256"]["observer.so"],
                    dependency_policy="check-afterok-only-when-native-submission-declares-dependency")
    (OUT / "candidate.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    pins = dict(previous["native_artifacts_sha256"], **{"runtime.pyz": runtime})
    (work / "pins.json").write_text(json.dumps(pins, sort_keys=True) + "\n")
    print(pin((OUT / "candidate.json").read_bytes()), runtime)


if __name__ == "__main__":
    build()
