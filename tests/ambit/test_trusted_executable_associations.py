from dataclasses import replace

import pytest

from src.ambit.trusted_executable_success_join import derive_trusted_executable_associations, derive_trusted_executable_bindings
from tests.ambit.test_successful_exec_arguments import stream
from tests.ambit.test_trusted_successful_exec import _sources
from tests.ambit.test_production_operation_normalizer import process_stream, projection


def inputs():
    handoff, _ = _sources()
    return dict(run_id=projection().run_id, process_records=process_stream(),
        process_projection=projection(), handoff_records=handoff, successful_exec_records=stream())


def test_argument_record_is_returned_by_the_same_validated_native_identity_join():
    args = inputs()
    association, = derive_trusted_executable_associations(**args)
    assert association.identity.source_sequence == 4
    assert association.successful_exec == args['successful_exec_records'][1]
    assert association.identity.executable_sha256 == derive_trusted_executable_bindings(**args)[4]


@pytest.mark.parametrize('change', ['context', 'old_pid', 'inode', 'sequence'])
def test_matching_argument_text_cannot_override_foreign_or_mismatched_native_evidence(change):
    args = inputs()
    records = list(args['successful_exec_records'])
    if change == 'context':
        records[0] = replace(records[0], run_id='foreign-run')
    else:
        records[1] = replace(records[1], **{change: getattr(records[1], change) + 1})
    with pytest.raises(ValueError):
        derive_trusted_executable_associations(**{**args, 'successful_exec_records': tuple(records)})
