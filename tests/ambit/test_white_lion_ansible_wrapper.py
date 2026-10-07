from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
WRAPPER = REPOSITORY_ROOT / "deploy/ansible/run_white_lion_ansible.sh"


def test_wrapper_uses_one_validated_flexcluster_environment(tmp_path: Path) -> None:
    flexcluster = tmp_path / "flexcluster"
    inventory = flexcluster / "ansible/inventory/inventory.py"
    venv = tmp_path / "venv/bin"
    inventory.parent.mkdir(parents=True)
    venv.mkdir(parents=True)
    (flexcluster / "cluster.yml").write_text("cluster: {}\n", encoding="utf-8")
    (flexcluster / "ansible.cfg").write_text("[defaults]\n", encoding="utf-8")
    inventory.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    inventory.chmod(0o755)
    log = tmp_path / "environment.txt"
    python = venv / "python3"
    python.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    python.chmod(0o755)
    ansible = venv / "ansible-playbook"
    ansible.write_text(
        "#!/bin/sh\n"
        f"printf '%s\\n' \"$PATH\" \"$FLEXCLUSTER_CONFIG\" \"$ANSIBLE_CONFIG\" \"$ANSIBLE_LOCAL_TEMP\" \"$*\" > {log}\n",
        encoding="utf-8",
    )
    ansible.chmod(0o755)

    completed = subprocess.run(
        [str(WRAPPER), "/tmp/pilot.yml", "-e", "@/tmp/run.yml"],
        check=False,
        capture_output=True,
        text=True,
        env={
            **os.environ,
            "FLEXCLUSTER_ROOT": str(flexcluster),
            "FLEXCLUSTER_VENV_BIN": str(venv),
            "AMBIT_ANSIBLE_LOCAL_TEMP": str(tmp_path / "ansible-tmp"),
        },
    )

    assert completed.returncode == 0, completed.stderr
    lines = log.read_text(encoding="utf-8").splitlines()
    assert lines[0].split(":")[0] == str(venv)
    assert lines[1] == str(flexcluster / "cluster.yml")
    assert lines[2] == str(flexcluster / "ansible.cfg")
    assert lines[3] == str(tmp_path / "ansible-tmp")
    assert stat.S_IMODE((tmp_path / "ansible-tmp").stat().st_mode) == 0o700
    assert lines[4] == (
        f"-i {inventory} --limit compute:!white-lion-node-small "
        "/tmp/pilot.yml -e @/tmp/run.yml"
    )
    assert stat.S_IMODE(WRAPPER.stat().st_mode) == 0o755
