"""Build/replay the actual complete archive rather than a fixture entry point."""
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

from src.ambit.slurm_observer_zipapp import build_slurm_observer_zipapp


ROOT = Path(__file__).resolve().parents[2]


def test_service_archive_is_reproducible_complete_and_importable(tmp_path):
    first, second = tmp_path / 'first.pyz', tmp_path / 'second.pyz'
    assert build_slurm_observer_zipapp(ROOT, first) == build_slurm_observer_zipapp(ROOT, second)
    assert first.read_bytes() == second.read_bytes()
    with zipfile.ZipFile(first) as archive:
        assert 'src/ambit/slurm_observer_notice.py' in archive.namelist()
        assert 'src/ambit/slurm_observer_service.py' in archive.namelist()
        assert 'src/ambit/slurm_observer_capture.py' in archive.namelist()
    result = subprocess.run([sys.executable, '-I', '-S', str(first), '--help'],
                            cwd=tmp_path, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    assert '--socket' in result.stdout and '--maximum-bytes' in result.stdout
    capture = subprocess.run([sys.executable, '-I', '-S', '-c',
        'import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); '
        'runpy.run_module("src.ambit.slurm_observer_capture",run_name="__main__")',
        str(first), '--help'], cwd=tmp_path, capture_output=True, text=True, timeout=15)
    assert capture.returncode == 0, capture.stderr
    assert '--profile-sha256' in capture.stdout and '--ready-fd' in capture.stdout
    before = first.read_bytes()
    with pytest.raises((FileExistsError, RuntimeError)):
        build_slurm_observer_zipapp(ROOT, first)
    assert first.read_bytes() == before
