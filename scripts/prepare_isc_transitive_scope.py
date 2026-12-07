"""Repack the pinned scoped capture runtime with Stage F admission and E1 replay."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import zipfile


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(predecessor: Path, destination: Path, receipt: Path) -> None:
    base = Path(__file__).resolve().parents[1]
    modules = (
        "isc_e1_native.py", "isc_scope_admission.py", "isc_transitive_scope.py",
    )
    launchers = ("isc_scope_e1_live.py", "isc_scope_s1_live.py", "isc_scope_s2_live.py",
                 "isc_transitive_qualification.py")
    overlay = {f"src/ambit/{module}": (base / "src/ambit" / module).read_bytes() for module in modules}
    with zipfile.ZipFile(predecessor) as incoming, zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as outgoing:
        for name in sorted(set(incoming.namelist()) | set(overlay)):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            outgoing.writestr(info, overlay[name] if name in overlay else incoming.read(name))
    configuration = dict(poll_ms=100, filesystem_ring_bytes=128 << 20, placement="shared",
                         collector_nice=-5, profile="DEFAULT", admission="transitive-native-sbatch",
                         slurm_prolog_flags="Contain")
    manifest = dict(predecessor_runtime_sha256=digest(predecessor), runtime_sha256=digest(destination),
                    launchers_sha256={name: digest(base / "src/ambit" / name) for name in launchers},
                    configuration=configuration)
    receipt.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def prepare_scenarios(root: Path, receipt: Path) -> None:
    """Relocate the fixed inputs and preserve the child dependency before the parent exits."""
    rows = []
    for family, prefix in (("s3", "s2"), ("s4", "s1")):
        inputs = root / f"{prefix}-inputs"
        for index in range(1, 6):
            slot = f"{family}-{index:02}"
            label = f"ambit-worker-profiles-isc-{family}-scoped-{slot}".encode()
            target = inputs / f"{slot}-f1"
            target.mkdir(exist_ok=True)
            pins = {}
            for source in sorted((inputs / slot).iterdir()):
                original = source.read_bytes()
                raw = original.replace(label, label + b"-f1")
                if family == "s3" and source.name == "s2-control.py":
                    before = b' + "\\nexec " + shlex.join(nested) + "\\n")'
                    after = b' + "\\n" + shlex.join(nested) + "\\n/usr/bin/sleep 10\\n")'
                    if raw.count(before) != 1:
                        raise ValueError(f"{slot}: the pinned parent batch body changed")
                    raw = raw.replace(before, after)
                output = target / source.name
                if output.is_file() and output.read_bytes() != raw:
                    raise ValueError(f"{output}: existing prepared input differs")
                if not output.is_file():
                    output.write_bytes(raw)
                pins[source.name] = {"before": digest(source), "stage_f": digest(output)}
            rows.append({"slot": slot, "inputs_sha256": pins})
    receipt.write_text(json.dumps({"rows": rows, "dependency_snapshot_wait_seconds": 10},
                                  indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    if sys.argv[1] == "scenarios":
        prepare_scenarios(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        prepare(*(Path(value) for value in sys.argv[1:]))
