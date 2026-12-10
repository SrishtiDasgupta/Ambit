"""Rebuild the F2.3 Python candidate with the same native F2.2 observer."""
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

STAGE = Path(__file__).resolve().parent
REPO = STAGE.parents[2]
F22 = STAGE.parent / "stage_f22"
OVERLAYS = ("observer_capture_storage.py", "observer_capture_replay.py")


def pin(raw):
    return sha256(raw).hexdigest()


def build():
    previous = json.loads((F22/"candidate.json").read_bytes())
    base = F22/"release_bundle/runtime.pyz"
    assert pin(base.read_bytes()) == previous["runtime_sha256"]
    changed = {"src/ambit/" + name: (REPO/"src/ambit"/name).read_bytes() for name in OVERLAYS}
    target=STAGE/"release_bundle/runtime.pyz"
    target.parent.mkdir(exist_ok=True)
    with ZipFile(base) as old, ZipFile(target, "w") as new:
        for entry in old.infolist():
            name = entry.filename
            new.writestr(entry, changed[name] if name in changed else old.read(entry))
    original = json.loads((STAGE.parent/"stage_f2/release.json").read_bytes())["native_artifacts_by_canary_host"]
    # The shell qualification verified the same artifact map on node4 before
    # switching the idle stack, using the existing node1 worker-equivalent pins.
    original["white-lion-node4"] = dict(original["white-lion-node1"])
    result = dict(version="F2.3", status="prolog-candidate",
                  predecessor_sha256=pin((F22/"candidate.json").read_bytes()),
                  runtime_sha256=pin(target.read_bytes()), unchanged_observer_sha256=previous["unchanged_observer_sha256"],
                  changed_runtime_members={name: pin(data) for name,data in sorted(changed.items())},
                  native_artifacts_by_host=original, success_segment_seconds=1, success_segment_bytes=16384)
    (STAGE/"candidate.json").write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")


if __name__ == "__main__":
    build()
