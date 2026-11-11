"""Bind generic native network capture to frozen launch and trusted enrollment."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_process_capture import _binding, _manifest
from .network_dynamic_runtime import (
    SCHEMA, ROLES, DynamicNetworkSession, DynamicNetworkSystem,
    activate_dynamic_network, decode_dynamic_network_configuration, verify_dynamic_network,
)
from .network_dynamic_runtime_linux import DynamicNetworkLinuxSystem
from .production_native_run_evidence import _file, _write
from .storage.jsonl_network_sensor_records import decode_network_sensor_record

PROFILE = 'ambit.controller-network-capture-profile/v0.1'
_FIELDS = {'schema_version', 'producers', 'dns_server_port', 'readiness_timeout_seconds', 'stop_timeout_seconds'}


def _configuration(profile: dict, *, run_id: str, cluster: str, launch_sha: str,
                   cgroup: Path, cgroup_id: int) -> dict:
    if not isinstance(profile, dict) or set(profile) != _FIELDS or profile['schema_version'] != PROFILE:
        raise ValueError('controller network profile is invalid')
    return decode_dynamic_network_configuration(_canonical({**profile, 'schema_version': SCHEMA,
        'run_id': run_id, 'cluster_name': cluster, 'launch_plan_sha256': launch_sha,
        'target_cgroup': str(cgroup), 'target_cgroup_id': cgroup_id}))


def _sources(store: ControllerCaptureStore, root: Path) -> tuple[dict, str, dict, str]:
    from .controller_capture_launcher_linux import decode_controller_launch_plan
    payload = store._read(root / 'launch-source.json')
    reference = json.loads(payload)
    if (not isinstance(reference, dict) or set(reference) != {'path', 'sha256'}
            or _canonical(reference) != payload or not isinstance(reference['path'], str)
            or not Path(reference['path']).is_absolute() or '..' in Path(reference['path']).parts):
        raise ValueError('controller network launch reference is invalid')
    launch_payload = store._read(Path(reference['path']))
    if hashlib.sha256(launch_payload).hexdigest() != reference['sha256']:
        raise ValueError('controller network launch digest disagrees')
    launch = decode_controller_launch_plan(launch_payload)
    profile_payload = store._read(root / 'profile.json')
    profile = json.loads(profile_payload)
    profile_sha = hashlib.sha256(profile_payload).hexdigest()
    if (launch['schema_version'] not in {'ambit.controller-launch-plan/v0.5', 'ambit.controller-launch-plan/v0.6'}
            or profile_payload != _canonical(profile)
            or launch['network_capture_profile_sha256'] != profile_sha
            or store._read(Path(launch['network_capture_profile'])) != profile_payload
            or root != Path(launch['output_directory']) / 'network-capture'):
        raise ValueError('controller network frozen profile or destination disagrees')
    return launch, reference['sha256'], profile, profile_sha


def _enrollment(store: ControllerCaptureStore, root: Path, cgroup_id: int) -> dict:
    launch, launch_sha, _, profile_sha = _sources(store, root)
    return _binding(store, launch['run_id'], profile_sha256=profile_sha,
        target_cgroup=Path(launch['cgroup_directory']), target_cgroup_id=cgroup_id,
        launch_plan_sha256=launch_sha)


def _replay(store: ControllerCaptureStore, root: Path) -> dict:
    launch, launch_sha, profile, profile_sha = _sources(store, root)
    channel_config = decode_dynamic_network_configuration(store._read(root / 'native/configuration.json'))
    expected = _configuration(profile, run_id=launch['run_id'],
        cluster=store.registry.load(launch['run_id']).cluster_name, launch_sha=launch_sha,
        cgroup=Path(launch['cgroup_directory']), cgroup_id=channel_config['target_cgroup_id'])
    if channel_config != expected:
        raise ValueError('controller network runtime configuration disagrees')
    binding = _enrollment(store, root, channel_config['target_cgroup_id'])
    if store._read(root / 'binding.json') != _canonical(binding):
        raise ValueError('controller network enrollment binding disagrees')
    channel = verify_dynamic_network(root / 'native',
        expected_manifest_sha256=_file(root / 'native/SHA256SUMS'),
        expected_configuration_sha256=hashlib.sha256(_canonical(expected)).hexdigest(), trusted_uid=store.trusted_uid)
    if not channel['ready'] <= binding['enrolled_boottime_ns'] <= binding['last_phase_boottime_ns'] <= channel['workload_finished']:
        raise ValueError('controller network enrollment interval disagrees')
    for role in ROLES:
        context = decode_network_sensor_record(store._read(root / 'native' / role / 'context.jsonl'))
        if context.node_name != binding['source_host'] or context.boot_id != binding['boot_id']:
            raise ValueError('controller network source host or boot disagrees')
    return {'schema_version': 'ambit.controller-network-capture/v0.1',
        'run_id': launch['run_id'], 'launch_plan_sha256': launch_sha, 'profile_sha256': profile_sha,
        'binding_sha256': _file(root / 'binding.json'), 'channel': channel,
        'network_channel_clean': channel['network_channel_clean'],
        'full_workflow_qualified': False, 'verification': 'pass'}


def verify_controller_network_capture(*, store: ControllerCaptureStore, directory: Path,
                                      expected_manifest_sha256: str) -> dict:
    if store.runtime_sha256 is None:
        raise ValueError('controller network replay requires pinned runtime')
    store._directory(directory)
    if {p.name for p in directory.iterdir()} != {'profile.json', 'launch-source.json', 'binding.json', 'native', 'summary.json', 'SHA256SUMS'}:
        raise ValueError('controller network package is not sealed')
    marker = store._read(directory / 'SHA256SUMS')
    if hashlib.sha256(marker).hexdigest() != expected_manifest_sha256 or marker != _manifest(directory, store.trusted_uid):
        raise ValueError('controller network manifest disagrees')
    report = _replay(store, directory)
    if store._read(directory / 'summary.json') != _canonical(report) or marker != _manifest(directory, store.trusted_uid):
        raise ValueError('controller network semantic replay disagrees')
    return {**report, 'manifest_sha256': expected_manifest_sha256}


@dataclass
class ControllerNetworkCaptureSession:
    store: ControllerCaptureStore
    root: Path
    runtime: DynamicNetworkSession

    @property
    def is_active(self) -> bool:
        return self.runtime.active

    def require_live(self) -> None:
        self.runtime.require_live()

    def require_enrollment(self) -> None:
        binding = _enrollment(self.store, self.root, self.runtime.config['target_cgroup_id'])
        self.runtime.require_ready_before(binding['enrolled_boottime_ns'])
        for role in ROLES:
            context = decode_network_sensor_record(self.store._read(self.root / 'native' / role / 'context.jsonl'))
            if context.node_name != binding['source_host'] or context.boot_id != binding['boot_id']:
                raise ValueError('controller network source host or boot disagrees')

    def abort(self, reason: str) -> None:
        self.runtime.abort(reason)

    def stop(self, *, controller_finished_boottime_ns: int) -> dict:
        try:
            self.require_enrollment()
            binding = _enrollment(self.store, self.root, self.runtime.config['target_cgroup_id'])
            if controller_finished_boottime_ns < binding['last_phase_boottime_ns']:
                raise ValueError('controller network completion interval disagrees')
            _write(self.root / 'binding.json', _canonical(binding))
            self.runtime.stop(workload_finished_boottime_ns=controller_finished_boottime_ns)
            report = _replay(self.store, self.root)
            _write(self.root / 'summary.json', _canonical(report))
            marker = _manifest(self.root, self.store.trusted_uid)
            _write(self.root / 'SHA256SUMS', marker)
            return {**report, 'manifest_sha256': hashlib.sha256(marker).hexdigest()}
        except BaseException:
            self.abort('controller network finalization failed')
            raise


def activate_controller_network_capture(*, store: ControllerCaptureStore, run_id: str,
        profile_path: Path, profile_sha256: str, launch_plan_path: Path, launch_plan_sha256: str,
        target_cgroup: Path, target_cgroup_id: int, output_directory: Path,
        system: DynamicNetworkSystem | None = None) -> ControllerNetworkCaptureSession:
    from .controller_capture_launcher_linux import decode_controller_launch_plan
    if store.runtime_sha256 is None:
        raise ValueError('controller network capture requires pinned runtime')
    payload, launch_payload = store._read(profile_path), store._read(launch_plan_path)
    if hashlib.sha256(payload).hexdigest() != profile_sha256 or hashlib.sha256(launch_payload).hexdigest() != launch_plan_sha256:
        raise ValueError('controller network profile or launch digest disagrees')
    profile, launch = json.loads(payload), decode_controller_launch_plan(launch_payload)
    if (payload != _canonical(profile) or launch['schema_version'] not in {'ambit.controller-launch-plan/v0.5', 'ambit.controller-launch-plan/v0.6'}
            or launch['run_id'] != run_id or launch['network_capture_profile'] != str(profile_path)
            or launch['network_capture_profile_sha256'] != profile_sha256
            or launch['cgroup_directory'] != str(target_cgroup)
            or output_directory != Path(launch['output_directory']) / 'network-capture'):
        raise ValueError('controller network frozen launch or scope disagrees')
    cluster = store.registry.load(run_id).cluster_name
    config = _configuration(profile, run_id=run_id, cluster=cluster, launch_sha=launch_plan_sha256,
        cgroup=target_cgroup, cgroup_id=target_cgroup_id)
    store._directory(output_directory.parent)
    output_directory.mkdir(mode=0o700)
    _write(output_directory / 'profile.json', payload)
    _write(output_directory / 'launch-source.json', _canonical({'path': str(launch_plan_path), 'sha256': launch_plan_sha256}))
    runtime = activate_dynamic_network(configuration=config, destination=output_directory / 'native',
        system=system if system is not None else DynamicNetworkLinuxSystem(cluster_name=cluster), trusted_uid=store.trusted_uid)
    return ControllerNetworkCaptureSession(store, output_directory, runtime)
