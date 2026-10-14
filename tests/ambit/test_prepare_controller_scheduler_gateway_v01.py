from pathlib import Path


SCRIPT = Path("scripts/prepare_controller_scheduler_gateway_v01.sh")


def test_gateway_build_is_reproducible_source_bound_and_non_overwriting() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert "set -eu" in text
    assert "controller scheduler gateway preparation requires Linux" in text
    assert "refusing to replace existing staging directory" in text
    assert "controller_scheduler_operation_zipapp" in text
    assert "cmp" in text
    assert "reproducible gateway build disagrees" in text
    assert "ambit-controller-scheduler-operation-v01.pyz" in text
    assert "controller_scheduler_operation_normalizer.py" in text
    assert "runtime-source-SHA256SUMS" in text
    assert "build-provenance.txt" in text
    assert 'mv "$temporary_directory" "$staging_directory"' in text


def test_gateway_build_uses_fixed_python_and_read_only_outputs() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert "AMBIT_PYTHON:-/usr/bin/python3.10" in text
    assert 'chmod 0555 "$gateway"' in text
    assert 'chmod 0444 "$normalizer" "$source_manifest" "$provenance"' in text
    assert '"$gateway" --help' in text
