"""Build/replay the actual complete archive rather than a fixture entry point."""
from pathlib import Path
import json
import os
import subprocess
import sys
import zipfile

import pytest

from src.ambit.slurm_observer_zipapp import build_slurm_observer_zipapp


ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize('overflow', [False, True])
def test_complete_archive_audits_policy_bound_native_files_not_just_help(tmp_path, overflow):
    from tests.ambit.test_observer_reconstructed_audit import recording_reconstruction, CAPTURE_PIN
    root, pin = recording_reconstruction(tmp_path, overflow=overflow)
    archive = tmp_path / 'analysis.pyz'
    build_slurm_observer_zipapp(ROOT, archive)
    output = tmp_path / 'source-health.json'
    result = subprocess.run([sys.executable, '-I', '-S', '-c',
        'import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); '
        'runpy.run_module("src.ambit.observer_reconstructed_audit",run_name="__main__")',
        str(archive), '--replay', str(root), '--replay-manifest-sha256', pin,
        '--capture-manifest-sha256', CAPTURE_PIN, '--output', str(output),
        '--trusted-uid', str(os.geteuid())], cwd=tmp_path, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    report = json.loads(output.read_bytes())
    assert report['all_sources_replayed'] is True
    assert report['all_sources_clean'] is (not overflow)
    assert report['filesystem_output_health']['clean'] is (not overflow)
    assert report['measurement_complete'] is False


def test_service_archive_is_reproducible_complete_and_importable(tmp_path):
    first, second = tmp_path / 'first.pyz', tmp_path / 'second.pyz'
    assert build_slurm_observer_zipapp(ROOT, first) == build_slurm_observer_zipapp(ROOT, second)
    assert first.read_bytes() == second.read_bytes()
    with zipfile.ZipFile(first) as archive:
        assert 'src/ambit/slurm_observer_notice.py' in archive.namelist()
        assert 'src/ambit/slurm_observer_service.py' in archive.namelist()
        assert 'src/ambit/slurm_observer_capture.py' in archive.namelist()
        for name in ('observer_capture_storage', 'observer_recording_worker', 'observer_delivery_worker',
                     'observer_capture_replay', 'observer_source_health', 'observer_reconstructed_audit',
                     'observer_storage_probe', 'observer_archive_publication'):
            assert 'src/ambit/' + name + '.py' in archive.namelist()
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
    interfaces = {
        'src.ambit.observer_recording_worker': ('--configuration', '--configuration-sha256', '--record-fd', '--ready-fd'),
        'src.ambit.observer_delivery_worker': ('--configuration', '--configuration-sha256', '--report'),
        'src.ambit.observer_capture_replay': ('--capture', '--capture-manifest-sha256', '--archive', '--output'),
        'src.ambit.observer_reconstructed_audit': ('--replay', '--replay-manifest-sha256', '--capture-manifest-sha256', '--output'),
        'src.ambit.observer_storage_probe': ('--local-parent', '--archive-parent', '--probe-id'),
    }
    for module, required_options in interfaces.items():
        # Execute the same subprocess command factory from inside the .pyz,
        # with the source checkout absent from the isolated child's path.
        result = subprocess.run([sys.executable, '-I', '-S', '-c',
            'import os,sys; sys.path.insert(0,sys.argv.pop(1)); '
            'from src.ambit.observer_capture_storage import module_command; '
            'command=module_command(sys.argv.pop(1)); os.execv(command[0],command+sys.argv[1:])',
            str(first), module, '--help'], cwd=tmp_path, capture_output=True, text=True, timeout=15)
        assert result.returncode == 0, result.stderr
        assert all(option in result.stdout for option in required_options)
        if module == 'src.ambit.observer_delivery_worker':
            assert '--ready-fd' in result.stdout
        missing = subprocess.run(result.args[:-1], cwd=tmp_path, capture_output=True, text=True, timeout=15)
        assert missing.returncode == 2, missing.stderr
        assert all(option in missing.stderr for option in required_options)
    before = first.read_bytes()
    with pytest.raises((FileExistsError, RuntimeError)):
        build_slurm_observer_zipapp(ROOT, first)
    assert first.read_bytes() == before
