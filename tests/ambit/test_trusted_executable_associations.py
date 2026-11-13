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


@pytest.mark.parametrize('handle_present', [False, True])
def test_filesystem_scope_and_clean_counters_never_substitute_for_exact_target_handle(handle_present):
    from src.ambit.schemas.trusted_executable_handoff import TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02
    from src.ambit.storage.json_trusted_executable_handoff import decode_trusted_executable_handoff_stream, encode_trusted_executable_handoff_stream
    args = inputs()
    context, event, terminal = args['handoff_records']
    context = replace(context, schema_version=TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02, mark_scope='filesystem')
    terminal = replace(terminal, schema_version=TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02)
    event = replace(event, schema_version=TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02)
    if handle_present:
        # The loader can be observed while the target on a new filesystem is missed.
        # Same caller/path/timing and even same digest must not override file identity.
        event = replace(event, device_minor=event.device_minor + 1)
        records = (context, event, terminal)
    else:
        terminal = replace(terminal, events_received=0, permission_events=0, scope_matched=0,
                           digests_succeeded=0, observations_written=0, allow_responses=0)
        records = (context, terminal)
    records = decode_trusted_executable_handoff_stream(encode_trusted_executable_handoff_stream(records))
    assert records[-1].error_code is None
    with pytest.raises(ValueError, match='no exact permission handle'):
        derive_trusted_executable_associations(**{**args, 'handoff_records': records})
