from dataclasses import replace

import pytest

from src.ambit.schemas.trusted_successful_exec import (
    TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02, TrustedSuccessfulExecValidationError,
)
from src.ambit.storage.json_trusted_successful_exec import (
    decode_trusted_successful_exec_stream, encode_trusted_successful_exec_stream,
)
from tests.ambit.test_trusted_successful_exec import _sources


def stream(data=b'apptainer\0exec\0image with spaces.sif\0/bin/true\0', status='complete', total=None):
    _, old = _sources()
    return (replace(old[0], schema_version=TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02),
            replace(old[1], schema_version=TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02,
                    argv=data, argv_status=status, argv_bytes_total=len(data) if total is None else total),
            replace(old[2], schema_version=TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02,
                    argv_read_failures=int(status == 'unavailable'), argv_truncations=int(status == 'truncated')))


@pytest.mark.parametrize('data', [b'apptainer\0exec\0image with spaces.sif\0/bin/true\0',
                                      b'program\0\0a\xffb\0', b'\0', b''])
def test_post_exec_arguments_preserve_exact_bytes_and_empty_arguments(data):
    records = stream(data)
    assert decode_trusted_successful_exec_stream(encode_trusted_successful_exec_stream(records)) == records
    assert records[1].observed_argv == (tuple(data[:-1].split(b'\0')) if data else ())


@pytest.mark.parametrize('status,data,total', [('truncated', b'x' * 1024, 1025), ('unavailable', b'', 0)])
def test_incomplete_arguments_cannot_be_consumed_as_a_complete_invocation(status, data, total):
    records = stream(data, status, total)
    assert decode_trusted_successful_exec_stream(encode_trusted_successful_exec_stream(records)) == records
    assert records[1].observed_argv is None


@pytest.mark.parametrize('changes', [dict(argv=b'missing terminator'), dict(argv_bytes_total=999),
    dict(argv=b'x' * 1025 + b'\0', argv_bytes_total=1026), dict(argv_status='invented'),
    dict(argv_status='unavailable'), dict(argv_status='truncated')])
def test_inconsistent_argument_evidence_is_rejected(changes):
    with pytest.raises(TrustedSuccessfulExecValidationError):
        replace(stream()[1], **changes)


def test_retained_v1_does_not_acquire_arguments_and_mixed_epochs_fail():
    _, old = _sources()
    assert old[1].observed_argv is None
    assert decode_trusted_successful_exec_stream(encode_trusted_successful_exec_stream(old)) == old
    with pytest.raises(TrustedSuccessfulExecValidationError):
        replace(old[1], argv=b'program\0', argv_status='complete', argv_bytes_total=8)
    with pytest.raises(ValueError):
        decode_trusted_successful_exec_stream(encode_trusted_successful_exec_stream((old[0], *stream()[1:])))


def test_terminal_cannot_hide_argument_truncation():
    records = stream(b'x' * 1024, 'truncated', 2048)
    with pytest.raises(ValueError):
        decode_trusted_successful_exec_stream(encode_trusted_successful_exec_stream(
            (*records[:2], replace(records[2], argv_truncations=0))))


def test_argument_enrichment_preserves_existing_file_identity_join():
    from src.ambit.trusted_executable_success_join import derive_trusted_executable_bindings
    from tests.ambit.test_production_operation_normalizer import process_stream, projection
    handoff, _ = _sources()
    assert derive_trusted_executable_bindings(run_id=projection().run_id,
        process_records=process_stream(), process_projection=projection(),
        handoff_records=handoff, successful_exec_records=stream()) == {4: 'a' * 64}


def test_native_argument_validator_enforces_the_same_completeness_boundary(tmp_path):
    import shutil
    import subprocess
    from pathlib import Path
    compiler = shutil.which('cc')
    if compiler is None:
        pytest.skip('C compiler unavailable')
    source = tmp_path / 'arguments.c'
    source.write_text('''#include "successful_exec_abi_v01.h"
int main(void) {
    struct ambit_successful_exec_record_v01 r = {0};
    r.argv_status = AMBIT_SUCCESSFUL_EXEC_ARGV_COMPLETE;
    r.argv_bytes_total = 2; r.argv_length = 2; r.argv[0] = 'x';
    if (!ambit_successful_exec_valid_arguments(&r)) return 1;
    r.argv[1] = 'x';
    if (ambit_successful_exec_valid_arguments(&r)) return 2;
    r.argv_status = AMBIT_SUCCESSFUL_EXEC_ARGV_TRUNCATED;
    r.argv_length = AMBIT_SUCCESSFUL_EXEC_ARGV_CAPACITY;
    r.argv_bytes_total = AMBIT_SUCCESSFUL_EXEC_ARGV_CAPACITY + 1;
    if (!ambit_successful_exec_valid_arguments(&r)) return 3;
    r.argv_bytes_total--;
    if (ambit_successful_exec_valid_arguments(&r)) return 4;
    r.argv_status = AMBIT_SUCCESSFUL_EXEC_ARGV_UNAVAILABLE;
    if (ambit_successful_exec_valid_arguments(&r)) return 5;
    r.argv_length = 0; r.argv_bytes_total = 0;
    if (!ambit_successful_exec_valid_arguments(&r)) return 6;
    r.argv_status = 99;
    if (ambit_successful_exec_valid_arguments(&r)) return 7;
    return 0;
}
''')
    root = Path(__file__).resolve().parents[2]
    binary = tmp_path / 'arguments'
    built = subprocess.run([compiler, '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic',
        '-I', str(root / 'src/ambit/sensors/process_lifecycle'), str(source), '-o', str(binary)],
        capture_output=True, text=True)
    assert built.returncode == 0, built.stderr
    checked = subprocess.run([str(binary)], capture_output=True)
    assert checked.returncode == 0
