from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src/ambit/production_native_slurm_admission_zipapp.py"
BUILD = ROOT / "scripts/prepare_distributed_slurm_launch_spank_v01.sh"


def test_admission_service_zipapp_is_reproducible_and_built_with_release() -> None:
    source = SOURCE.read_text(encoding="utf-8")
    build = BUILD.read_text(encoding="utf-8")
    assert "production_native_slurm_admission_cli import main" in source
    assert "strict_timestamps=True" in source
    assert "O_EXCL" in source
    assert "admission-first.pyz" in build
    assert "admission-second.pyz" in build
    assert "ambit-native-slurm-admission-service-v01.pyz" in build
    assert "admission_sha256=" in build
