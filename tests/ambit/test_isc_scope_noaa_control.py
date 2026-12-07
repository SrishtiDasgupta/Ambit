import ast
from pathlib import Path
import subprocess

from src.ambit.isc_scope_noaa_control import fixed_driver


def test_gate_wraps_the_existing_batch_step(tmp_path):
    source = Path("deploy/ansible/files/noaa_oisst_worker_profiles_fixed_v01.py").read_text()
    hosts = tuple(f"white-lion-node{i}" for i in range(1, 5))
    old, new = ast.parse(source), ast.parse(fixed_driver(source, str(tmp_path), hosts))
    literals = lambda tree: [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)]
    changed = set(v for v in literals(new) if isinstance(v, str)) - set(v for v in literals(old) if isinstance(v, str))
    gate, = [v for v in changed if v.startswith("#!/usr/bin/bash\n")]
    assert "srun" not in gate
    assert gate.endswith("exec ")
    (tmp_path / "42").mkdir()
    for host in hosts:
        (tmp_path / "42" / host).write_text("42\n")
    result = subprocess.run(["bash", "-n"], input=gate + "true\n", text=True, check=True)
    assert result.returncode == 0
