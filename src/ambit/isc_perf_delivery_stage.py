"""Stage the two delivery profiles over the Stage D kernel objects."""
import hashlib
import json
from pathlib import Path
import sys


def build_pins(build: Path, runtime: Path) -> dict:
    receipt = json.loads(Path("review/isc27_v4/stage_d/receipt.json").read_bytes())["inputs_sha256"]
    checks = {name: pin for pin, name in (line.split() for line in (build / "SHA256SUMS").read_text().splitlines())}
    result = {"baselines": {}}
    for host in ("white-lion-login", "white-lion-node4"):
        manifest = Path("temp") / f"obs-stage-isc-e1-native-001-{host}.json"
        base = hashlib.sha256(manifest.read_bytes()).hexdigest()
        if receipt[str(manifest)] != base:
            raise ValueError("unverified Stage D manifest")
        result["baselines"][host] = base
        roles = {"runtime.pyz": hashlib.sha256(runtime.read_bytes()).hexdigest()}
        for name in json.loads(manifest.read_bytes())["artifacts"]:
            if not name.endswith("_collector"):
                continue
            artifact = name
            if name == "filesystem_collector":
                artifact = "filesystem_async" if host == "white-lion-login" else "filesystem_synchronous"
            pin = hashlib.sha256((build / artifact).read_bytes()).hexdigest()
            if checks[artifact] != pin:
                raise ValueError(f"{artifact} differs from the native build")
            roles[name] = pin
        result[host] = roles
    return result


def stage(work: Path, cpu: int, expected: dict) -> dict:
    runtime = work / "runtime.pyz"
    if hashlib.sha256(runtime.read_bytes()).hexdigest() != expected["runtime.pyz"]:
        raise ValueError("unexpected capture runtime")
    sys.path.insert(0, str(runtime))
    from src.ambit.slurm_observer_release import ARTIFACTS, _BASE, _file, build_release, stage_release, verify_release
    from src.ambit.observer_pipe_buffer import DEFAULT_PREFETCH_BYTES

    old = json.loads((work / "baseline.json").read_bytes())
    original = _BASE / old["release_id"]
    if verify_release(original) != old:
        raise ValueError("installed release differs from sealed Stage D source")
    for role in ARTIFACTS:
        target = work / role
        if role not in expected:
            with target.open("xb") as out:
                out.write(_file(original / role, 0, read=True))
            target.chmod(0o444)
    if {r for r in expected if not r.endswith("_collector")} != {"runtime.pyz"}:
        raise ValueError("unexpected replacement outside the delivery boundary")
    pins = dict(old["artifacts"], **expected)
    original_profile = old["capture_profile"]
    policy = dict(original_profile.get("recording_policy", dict(schema_version="ambit.observer-recording-policy/v0.1",
                  filesystem_output_mode="synchronous-v0.1", filesystem_prefetch_bytes=DEFAULT_PREFETCH_BYTES)),
                  cpu_affinity=[cpu])
    options = dict(recording_policy=policy, storage_policy=original_profile["storage"],
                   filesystem_ring_capacity_bytes=original_profile["filesystem_ring_capacity_bytes"],
                   filesystem_capture_cgroup=original_profile["filesystem_capture_cgroup"],
                   maximum_seconds=original_profile["maximum_seconds"],
                   unix_socket_path_context=original_profile.get("unix_socket_path_context", False))
    result = {}
    for mode, selection in (("full", None), ("default", "benchmark-minus-transfer-v1")):
        desired = build_release(pins, **options, source_selection=selection)
        folder = _BASE / desired["release_id"]
        actual = verify_release(folder) if folder.exists() else stage_release(
            work, _BASE, pins, **options, source_selection=selection)
        if actual != desired:
            raise ValueError("staged candidate differs from the intended manifest")
        result[mode] = actual
    return result


if __name__ == "__main__":
    if sys.argv[1] == "pins":
        print(json.dumps(build_pins(Path(sys.argv[2]), Path(sys.argv[3])), indent=2, sort_keys=True))
    else:
        print(json.dumps(stage(Path(sys.argv[1]), int(sys.argv[2]), json.loads(sys.argv[3]))))
