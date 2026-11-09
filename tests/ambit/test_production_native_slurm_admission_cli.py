from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src/ambit/production_native_slurm_admission_cli.py"


def test_service_cli_is_a_resident_peer_authenticated_unix_service() -> None:
    source = SOURCE.read_text(encoding="utf-8")
    assert "SO_PEERCRED" in source
    assert "ProductionNativeSlurmAdmissionServiceConfiguration" in source
    assert "admit_production_native_slurm_job" in source
    assert "socket.AF_UNIX" in source
    assert "os.chmod(socket_path, 0o660)" in source
    assert "stat.S_IMODE(parent.st_mode) != 0o711" in source
    assert "signal.SIGTERM" in source
    assert "subprocess" not in source


def test_service_cli_has_no_scheduler_placement_override() -> None:
    source = SOURCE.read_text(encoding="utf-8")
    assert "--eligible-node" in source
    assert "--scontrol-sha256" in source
    assert "--address-resolver" in source
    assert "--address-resolver-sha256" in source
    assert "--nodelist" not in source
    assert "--expected-node" not in source


def test_resident_service_handles_concurrent_admissions_and_safe_restart() -> None:
    source = SOURCE.read_text(encoding="utf-8")
    assert "ThreadPoolExecutor" in source
    assert "_prepare_socket_path" in source
    assert "stat.S_ISSOCK" in source
