"""Render the existing S1 and S2b workloads with a rank-local Darshan log."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sys

NODES = tuple(f"white-lion-node{n}" for n in range(6, 10))
LIBRARY = "/opt/ambit/darshan-3.4.7/lib/libdarshan.so.0.0.0"
RETENTION = Path("temp/isc-scope/contain")
ENROLL = ('export APPTAINERENV_DARSHAN_LOGFILE="/work/e4-${SLURM_PROCID}.darshan"\n'
          'exec "$@"')
ENV_ARGS = ("'/usr/bin/env', 'LD_PRELOAD=/e4-libdarshan.so', 'DARSHAN_ENABLE_NONMPI=1', "
            "'DARSHAN_JOBID=SLURM_JOB_ID', ")


def once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise ValueError(f"Unexpected retained source for {old!r}")
    return source.replace(old, new)


def move(source: str, baseline: str, label: str) -> str:
    source = source.replace(baseline, label)
    return re.sub(r"white-lion-node([1-4])(?!\d)", lambda m: NODES[int(m[1]) - 1], source)


def prepare(route: str, member: int, export: Path) -> dict:
    if route not in ("noaa-s1", "gr4j-s2b") or member not in range(1, 5):
        raise ValueError("unexpected E4 assignment")
    family = route.split("-")[1]
    case = f"{family}-{member:02d}"
    label = f"ambit-worker-profiles-isc-{family}-scoped-{case}-e4"
    baseline = label.removesuffix("-e4")
    input_dir = RETENTION / f"{'s1' if family == 's1' else 's2'}-inputs" / case
    source_path, input_path = sorted(input_dir.glob("*"), key=lambda p: p.suffix, reverse=True)
    original = source_path.read_bytes()
    original_inputs = input_path.read_bytes()
    control = move(original.decode(), baseline, label)
    payload = json.loads(original_inputs)
    if family == "s1":
        driver = move(payload["fixed_driver"], baseline, label)
        driver = once(driver, "    for bind in binds:", f"    binds += ('{LIBRARY}:/e4-libdarshan.so:ro',)\n    for bind in binds:")
        driver = once(driver, "IMAGE, '/usr/bin/python3'", f"IMAGE, {ENV_ARGS}'/usr/bin/python3'")
        payload["fixed_driver"] = once(driver, 'exec "$@"', ENROLL)
    else:
        control = once(control, "            for mount in mounts:", f"            mounts += ('{LIBRARY}:/e4-libdarshan.so:ro',)\n            for mount in mounts:")
        control = once(control, 'worker_argv=["/usr/bin/python3"', f'worker_argv=[{ENV_ARGS}"/usr/bin/python3"')
        control = once(control, 'exec "$@"', ENROLL)
        worker_source = payload["sources"]["worker.py"]
        if worker_source != original.decode():
            raise ValueError("S2b controller source differs from the retained rank script")
        payload["sources"]["worker.py"] = control
    for name in ("worker.py",):
        compile(payload["sources"][name], name, "exec")
    compile(control, "control.py", "exec")
    export.mkdir(parents=True, exist_ok=False)
    (export / "control.py").write_text(control)
    (export / "control-input.json").write_text(json.dumps(payload, sort_keys=True))
    inputs = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in export.iterdir()}
    plan = dict(route=route, case=case, label=label, nodes=NODES, darshan_library=LIBRARY,
                smoke=member == 1, baseline_sha256={source_path.name: hashlib.sha256(original).hexdigest(),
                input_path.name: hashlib.sha256(original_inputs).hexdigest()}, inputs_sha256=inputs)
    (export / "plan.json").write_text(json.dumps(plan, sort_keys=True))
    return plan


if __name__ == "__main__":
    print(json.dumps(prepare(sys.argv[1], int(sys.argv[2]), Path(sys.argv[3]))))
