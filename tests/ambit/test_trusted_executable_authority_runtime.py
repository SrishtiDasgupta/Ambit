from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.schemas.trusted_executable_handoff import (
    TrustedExecutableHandoffContext,
    TrustedExecutableHandoffStatus,
    TrustedExecutableHandoffTerminal,
)
from src.ambit.schemas.trusted_successful_exec import (
    TrustedSuccessfulExecContext,
    TrustedSuccessfulExecStatus,
    TrustedSuccessfulExecTerminal,
)
from src.ambit.storage.json_trusted_executable_handoff import (
    encode_trusted_executable_handoff_stream,
)
from src.ambit.storage.json_trusted_successful_exec import (
    encode_trusted_successful_exec_stream,
)
from src.ambit.trusted_executable_authority_runtime import (
    TRUSTED_EXECUTABLE_AUTHORITY_CAPTURE_SCHEMA_V01,
    TrustedExecutableAuthorityRuntimeConfiguration,
    TrustedExecutableAuthorityRuntimeError,
    activate_trusted_executable_authority_runtime,
)
from src.ambit.trusted_executable_authority_runtime_linux import (
    handoff_command,
    successful_exec_command,
)


class _System:
    def cgroup_id(self, _path: Path) -> int:
        return 99

    def start(self, request):
        from src.ambit.schemas.trusted_executable_handoff import TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V01, TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02
        schema = (TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02 if request.configuration.mark_scope == 'filesystem'
                  else TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V01)
        context = TrustedExecutableHandoffContext(
            schema_version=schema,
            mark_scope=request.configuration.mark_scope,
            run_id=request.configuration.run_id,
            source_host=request.configuration.source_host,
            boot_id=request.configuration.boot_id,
            producer_instance_id=request.producer_instance_id,
            target_cgroup_path=str(request.configuration.target_cgroup),
            scope_match="target_and_descendants",
            watched_mounts=tuple(
                str(path) for path in request.configuration.watched_mounts
            ),
            trust_domain=request.configuration.trust_domain,
        )
        handoff_terminal = TrustedExecutableHandoffTerminal(
            schema_version=schema,
            producer_instance_id=request.producer_instance_id,
            status=TrustedExecutableHandoffStatus.STOPPED,
            events_received=0,
            permission_events=0,
            queue_overflows=0,
            unexpected_events=0,
            scope_matched=0,
            scope_unmatched=0,
            scope_failures=0,
            digests_succeeded=0,
            observations_written=0,
            observation_failures=0,
            allow_responses=0,
            deny_responses=0,
            response_failures=0,
            runtime_failures=0,
            error_code=None,
        )
        success_context = TrustedSuccessfulExecContext(
            run_id=request.configuration.run_id,
            source_host=request.configuration.source_host,
            boot_id=request.configuration.boot_id,
            producer_instance_id=request.producer_instance_id,
            target_cgroup_path=str(request.configuration.target_cgroup),
            target_cgroup_id=99,
            scope_match="target_and_descendants",
        )
        success_terminal = TrustedSuccessfulExecTerminal(
            producer_instance_id=request.producer_instance_id,
            status=TrustedSuccessfulExecStatus.STOPPED,
            kernel_events_observed=0,
            ring_events_submitted=0,
            ring_reservation_failures=0,
            identity_read_failures=0,
            userspace_events_received=0,
            observations_written=0,
            abi_records_rejected=0,
            userspace_write_failures=0,
            runtime_failures=0,
            error_code=None,
        )
        request.handoff_stderr.write_bytes(b"")
        request.successful_exec_stderr.write_bytes(b"")
        request.handoff_final.write_bytes(
            encode_trusted_executable_handoff_stream(
                (context, handoff_terminal)
            )
        )
        (request.successful_exec_stderr.parent / request.successful_exec_final_name).write_bytes(
            encode_trusted_successful_exec_stream(
                (success_context, success_terminal)
            )
        )
        return object()

    def wait_ready(self, _handle, _timeout_seconds: int) -> None:
        return None

    def request_stop(self, _handle) -> None:
        return None

    def wait_stopped(self, _handle, _timeout_seconds: int):
        return (0, 0)


def _configuration(tmp_path: Path) -> TrustedExecutableAuthorityRuntimeConfiguration:
    cgroup = tmp_path / "cgroup"
    cgroup.mkdir()
    inputs = []
    for name in ("handoff.pyz", "successful-exec", "successful-exec.bpf.o"):
        path = tmp_path / name
        path.write_bytes(name.encode())
        inputs.append(path)
    return TrustedExecutableAuthorityRuntimeConfiguration(
        run_id="authority-runtime-001",
        output_directory=tmp_path / "authority",
        source_host="white-lion-node3",
        boot_id="11111111-1111-4111-8111-111111111111",
        target_cgroup=cgroup,
        target_cgroup_id=99,
        handoff_collector=inputs[0],
        successful_exec_collector=inputs[1],
        successful_exec_bpf=inputs[2],
        watched_mounts=(Path("/"),),
        trust_domain="white-lion-production",
        readiness_timeout_seconds=30,
        stop_timeout_seconds=30,
    )


def test_runtime_publishes_one_digest_bound_paired_package(tmp_path: Path) -> None:
    session = activate_trusted_executable_authority_runtime(
        _configuration(tmp_path), system=_System()
    )

    result = session.stop()

    assert result.collector_exit_codes == (0, 0)
    assert result.handoff_observations == 0
    assert result.successful_exec_observations == 0
    assert (result.output_directory / "manifest.json").read_text().startswith(
        '{"files":'
    )
    assert TRUSTED_EXECUTABLE_AUTHORITY_CAPTURE_SCHEMA_V01 in (
        result.output_directory / "manifest.json"
    ).read_text()


def test_native_pair_has_independent_replay_and_rejects_resealed_context_change(tmp_path):
    import json
    import hashlib
    from src.ambit.trusted_executable_authority_runtime import verify_trusted_executable_authority_capture, _binding
    configuration = _configuration(tmp_path)
    result = activate_trusted_executable_authority_runtime(configuration, system=_System()).stop()
    assert verify_trusted_executable_authority_capture(configuration, expected_manifest_sha256=result.manifest_sha256) == result
    path = result.output_directory / "handoff.jsonl"
    path.chmod(0o600)
    path.write_bytes(path.read_bytes().replace(b"white-lion-node3", b"another-node"))
    path.chmod(0o400)
    manifest_path = result.output_directory / "manifest.json"
    value = json.loads(manifest_path.read_bytes())
    value["files"] = [_binding(result.output_directory / item["name"]) for item in value["files"]]
    manifest_path.chmod(0o600)
    manifest_path.write_bytes((json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode())
    manifest_path.chmod(0o400)
    with pytest.raises(TrustedExecutableAuthorityRuntimeError, match="contexts"):
        verify_trusted_executable_authority_capture(configuration, expected_manifest_sha256=hashlib.sha256(manifest_path.read_bytes()).hexdigest())


def test_abort_retains_manifest_bound_prefix_without_success_publication(tmp_path):
    import json
    from src.ambit.trusted_executable_authority_runtime import _binding
    configuration = _configuration(tmp_path)
    session = activate_trusted_executable_authority_runtime(configuration, system=_System())
    session.abort("qualification interruption")
    root = configuration.output_directory
    assert not (root / "manifest.json").exists()
    failure = json.loads((root / "runtime-failure.json").read_bytes())
    assert failure["failure_code"] == "runtime-aborted"
    manifest = json.loads((root / "runtime-failure-manifest.json").read_bytes())
    assert manifest["schema_version"] == "ambit.trusted-executable-authority-failure-manifest/v0.1"
    assert manifest["files"] == [_binding(path) for path in sorted(root.iterdir()) if path.name != "runtime-failure-manifest.json"]


def test_activation_cleanup_failure_preserves_unsealed_raw_prefix(tmp_path):
    class FailedCleanup(_System):
        def wait_ready(self, handle, timeout): raise RuntimeError("readiness failed")
        def request_stop(self, handle): raise RuntimeError("cleanup failed")
    configuration = _configuration(tmp_path)
    with pytest.raises(TrustedExecutableAuthorityRuntimeError, match="prefix retained"):
        activate_trusted_executable_authority_runtime(configuration, system=FailedCleanup())
    prefixes = tuple(tmp_path.glob(".authority.*.partial"))
    assert len(prefixes) == 1
    assert (prefixes[0] / "runtime-provenance.json").exists()
    assert (prefixes[0] / "handoff.jsonl").exists()
    assert not (prefixes[0] / "manifest.json").exists()


@pytest.mark.parametrize('mark_scope', ['mount', 'filesystem'])
def test_linux_commands_bind_both_producers_to_one_identity(tmp_path: Path, mark_scope: str) -> None:
    from dataclasses import replace
    configuration = replace(_configuration(tmp_path), mark_scope=mark_scope)
    request = type(
        "Request",
        (),
        {
            "configuration": configuration,
            "producer_instance_id": "11111111-2222-4333-8444-555555555555",
            "handoff_partial": tmp_path / "handoff.partial",
            "handoff_final": tmp_path / "handoff.jsonl",
            "successful_exec_stderr": tmp_path / "successful.stderr",
            "successful_exec_partial_name": "successful.partial",
            "successful_exec_final_name": "successful.jsonl",
        },
    )()

    handoff = handoff_command(request, 7)
    successful = successful_exec_command(request, 8)

    assert "target_and_descendants" in handoff
    assert handoff[handoff.index('--mark-scope') + 1] == mark_scope
    assert "descendants" in successful
    assert request.producer_instance_id in handoff
    assert request.producer_instance_id in successful


def test_linux_readiness_errors_identify_the_stalled_producer() -> None:
    source = Path(
        "src/ambit/trusted_executable_authority_runtime_linux.py"
    ).read_text()

    assert '"handoff"' in source
    assert '"successful-exec"' in source
    assert "f\"{producer} collector readiness timed out\"" in source


def test_runtime_rejects_two_clean_streams_with_different_producers(
    tmp_path: Path,
) -> None:
    session = activate_trusted_executable_authority_runtime(
        _configuration(tmp_path), system=_System()
    )
    path = session.partial_directory / "handoff.jsonl"
    path.write_bytes(
        path.read_bytes().replace(
            session.producer_instance_id.encode("ascii"),
            b"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
        )
    )

    with pytest.raises(
        TrustedExecutableAuthorityRuntimeError,
        match="terminal is not clean",
    ):
        session.stop()


@pytest.mark.parametrize('mutation', [None, 'context', 'provenance', 'configuration'])
def test_filesystem_scope_is_bound_by_native_replay_even_after_resealing(tmp_path, mutation):
    import hashlib
    import json
    from dataclasses import replace
    from src.ambit.trusted_executable_authority_runtime import verify_trusted_executable_authority_capture, _binding, _canonical
    configuration = replace(_configuration(tmp_path), mark_scope='filesystem')
    result = activate_trusted_executable_authority_runtime(configuration, system=_System()).stop()
    root = result.output_directory
    provenance = json.loads((root / 'runtime-provenance.json').read_bytes())
    assert provenance['mark_scope'] == 'filesystem'
    assert provenance['schema_version'] == 'ambit.trusted-executable-authority-runtime-provenance/v0.2'
    assert verify_trusted_executable_authority_capture(configuration, expected_manifest_sha256=result.manifest_sha256) == result
    if mutation is None:
        return
    if mutation == 'configuration':
        configuration = replace(configuration, mark_scope='mount')
    else:
        path = root / ('handoff.jsonl' if mutation == 'context' else 'runtime-provenance.json')
        path.chmod(0o600)
        payload = path.read_bytes()
        assert b'"mark_scope":"filesystem"' in payload
        path.write_bytes(payload.replace(b'"mark_scope":"filesystem"', b'"mark_scope":"mount"'))
        path.chmod(0o400)
    marker = root / 'manifest.json'
    manifest = json.loads(marker.read_bytes())
    manifest['files'] = [_binding(root / item['name']) for item in manifest['files']]
    marker.chmod(0o600)
    marker.write_bytes(_canonical(manifest))
    marker.chmod(0o400)
    with pytest.raises(TrustedExecutableAuthorityRuntimeError, match='contexts|provenance'):
        verify_trusted_executable_authority_capture(configuration, expected_manifest_sha256=hashlib.sha256(marker.read_bytes()).hexdigest())


def test_filesystem_request_rejects_clean_mount_only_producer_before_publication(tmp_path):
    from dataclasses import replace
    from src.ambit.storage.json_trusted_executable_handoff import decode_trusted_executable_handoff_stream
    configuration = replace(_configuration(tmp_path), mark_scope='filesystem')
    session = activate_trusted_executable_authority_runtime(configuration, system=_System())
    path = session.partial_directory / 'handoff.jsonl'
    records = list(decode_trusted_executable_handoff_stream(path.read_bytes()))
    records[0] = replace(records[0], mark_scope='mount')
    path.write_bytes(encode_trusted_executable_handoff_stream(records))
    with pytest.raises(TrustedExecutableAuthorityRuntimeError, match='terminal is not clean'):
        session.stop()
    assert not (configuration.output_directory / 'manifest.json').exists()
    assert (configuration.output_directory / 'runtime-failure.json').exists()
