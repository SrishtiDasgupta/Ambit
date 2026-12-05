"""Stage benchmark-only source selections over the exact Stage D runtime archive."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import zipfile

MODULES = ("network_channel_dynamic_capture", "observer_source_health", "slurm_observer_capture")
SELECTIONS = {"minus-transfer": "benchmark-minus-transfer-v1", "minus-dns": "benchmark-minus-dns-v1",
              "core": "benchmark-attribution-core-v1"}
STAGE = "obs-stage-isc-e1-native-001"


def package(destination: Path) -> None:
    base = Path("temp") / STAGE / "runtime.pyz"
    receipt = json.loads(Path("review/isc27_v4/stage_d/receipt.json").read_bytes())
    for host in ("white-lion-login", *(f"white-lion-node{i}" for i in range(4, 8))):
        manifest = Path("temp") / f"{STAGE}-{host}.json"
        pins = next(p for p in receipt.values() if isinstance(p, dict) and str(manifest) in p)
        if (hashlib.sha256(manifest.read_bytes()).hexdigest() != pins[str(manifest)] or
                json.loads(manifest.read_bytes())["artifacts"]["runtime.pyz"] != hashlib.sha256(base.read_bytes()).hexdigest()):
            raise ValueError(f"{host} release differs from Stage D")
    overrides = {f"src/ambit/{name}.py" for name in MODULES}
    with zipfile.ZipFile(base) as original, zipfile.ZipFile(destination, "x") as candidate:
        if not overrides.issubset(original.namelist()):
            raise ValueError("the E1 runtime lacks a selected module")
        for record in original.infolist():
            data = Path(record.filename).read_bytes() if record.filename in overrides else original.read(record)
            candidate.writestr(record, data)


def stage(work: Path, expected_digest: str) -> dict:
    runtime = work / "runtime.pyz"
    if hashlib.sha256(runtime.read_bytes()).hexdigest() != expected_digest:
        raise ValueError("benchmark runtime transport digest differs")
    sys.path.insert(0, str(runtime))
    from src.ambit.slurm_observer_release import ARTIFACTS, _BASE, _file, build_release, stage_release, verify_release
    base = json.loads((work / "baseline.json").read_bytes())
    source = _BASE / base["release_id"]
    if verify_release(source) != base:
        raise ValueError("baseline release differs from installed E1")
    for role in ARTIFACTS:
        if role != "runtime.pyz":
            path = work / role
            with path.open("xb") as file:
                file.write(_file(source / role, 0, read=True))
            path.chmod(0o444)
    profile = base["capture_profile"]
    options = dict(storage_policy=profile["storage"], maximum_seconds=profile["maximum_seconds"],
                   recording_policy=profile.get("recording_policy"),
                   filesystem_ring_capacity_bytes=profile.get("filesystem_ring_capacity_bytes"),
                   filesystem_capture_cgroup=profile.get("filesystem_capture_cgroup"),
                   unix_socket_path_context=profile.get("unix_socket_path_context", False))
    pins = dict(base["artifacts"], **{"runtime.pyz": expected_digest})
    results = {}
    for mode, selection in SELECTIONS.items():
        expected = build_release(pins, **options, source_selection=selection)
        folder = _BASE / expected["release_id"]
        actual = (verify_release(folder) if folder.exists() else
                  stage_release(work, _BASE, pins, **options, source_selection=selection))
        if actual != expected:
            raise ValueError("staged benchmark profile differs")
        results[mode] = actual
    return results


if __name__ == "__main__":
    if sys.argv[1] == "package":
        package(Path(sys.argv[2]))
    else:
        print(json.dumps(stage(Path(sys.argv[2]), sys.argv[3]), sort_keys=True))
