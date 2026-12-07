"""Diagnostic controls: do not freeze the current AF_UNSPEC rejection as correct.

The local C comparison executes the extracted production function with modeled
memory reads. The Linux-only control executes actual socket syscalls, without
loading BPF. Neither substitutes for subsequent attached-sensor qualification.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'src/ambit/sensors/network/network_socket_listen_accept_v03.bpf.c'


def header_template():
    import yaml
    tasks = yaml.safe_load((ROOT / 'deploy/ansible/network_disconnect_diagnostic_v01.yml').read_text())[0]['tasks']
    return next(task['ansible.builtin.set_fact']['network_diagnostic_header']
                for task in tasks if 'network_diagnostic_header' in task.get('ansible.builtin.set_fact', {}))


def compile_header(tmp_path, header):
    compiler = shutil.which('cc')
    if compiler is None:
        pytest.skip('C compiler required')
    assert '\\n' not in header
    assert '};\nstatic __always_inline int endpoint_from_user(' in header
    (tmp_path / 'production_endpoint.h').write_text(header)
    shutil.copyfile(SOURCE.parent / 'network_socket_operation_abi_v03.h', tmp_path / 'network_socket_operation_abi_v03.h')
    shutil.copyfile(ROOT / 'deploy/ansible/files/network_disconnect_diagnostic_v01.c', tmp_path / 'diagnostic.c')
    binary = tmp_path / 'diagnostic'
    subprocess.run([compiler, '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-pedantic',
                    str(tmp_path / 'diagnostic.c'), '-o', str(binary)], check=True, timeout=30)
    return binary


@pytest.fixture
def diagnostic(tmp_path):
    from jinja2.nativetypes import NativeEnvironment
    header = NativeEnvironment().from_string(header_template()).render(network_diagnostic_source=SOURCE.read_text())
    return compile_header(tmp_path, header)


@pytest.mark.environment_dependent
def test_deployment_ansible_environment_renders_a_compilable_header(tmp_path):
    # Plain Jinja does not reproduce Ansible's default escape_backslashes=True.
    # Exercise the actual wrapper environment when installed, without inventory,
    # SSH, escalation, services or jobs. Native deployment still runs separately.
    bin_path = Path(os.environ.get('FLEXCLUSTER_VENV_BIN', str(Path.home() / '.venv/flexcluster/bin')))
    python = bin_path / 'python3'
    if not python.is_file():
        pytest.skip('documented FlexCluster Ansible environment unavailable')
    code = '''import json,sys
from ansible.template import Templar,trust_as_template
value=json.load(sys.stdin)
sys.stdout.write(Templar(variables=value['variables']).template(trust_as_template(value['template'])))
'''
    result = subprocess.run([str(python), '-c', code], text=True, capture_output=True,
        input=json.dumps({'template': header_template(), 'variables': {'network_diagnostic_source': SOURCE.read_text()}}), timeout=30)
    assert result.returncode == 0, result.stderr
    binary = compile_header(tmp_path, result.stdout)
    executed = subprocess.run([str(binary), '--decode-only'], capture_output=True, text=True, timeout=10)
    assert executed.returncode == 0, executed.stderr
    assert json.loads(executed.stdout)['ipv4_control_return'] == 0


def test_production_parser_diagnostic_has_supported_and_error_controls(diagnostic):
    result = subprocess.run([str(diagnostic), '--decode-only'], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report['sockaddr_hex'] == '00' * 16 and report['sockaddr_length'] == 16
    assert report['ipv4_control_return'] == 0
    assert report['kernel_ipv4_control_return'] == 0
    assert report['truncated_control_return'] < 0
    assert report['read_failure_control_return'] < 0
    assert report['unsupported_control_return'] < 0
    # Diagnostic data, deliberately not a regression asserting that a valid
    # disconnect should forever fail the parser.
    assert type(report['production_decoder_return']) is int
    assert type(report['kernel_recovery_decoder_return']) is int
    assert 'native' not in report
    assert not report['bpf_attachment_qualified'] and not report['scientific_measurement']


@pytest.mark.skipif(sys.platform != 'linux' or os.getuid() == 0,
                    reason='actual Linux unprivileged socket control')
def test_linux_kernel_accepts_disconnect_and_peer_changes_after_reconnect(diagnostic):
    result = subprocess.run([str(diagnostic), '--native'], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    native = report['native']
    assert native['disconnect_return'] == 0 and native['disconnect_errno'] == 0
    assert native['peer_after_return'] == -1 and native['peer_after_errno'] != 0
    assert native['unsupported_family_return'] == -1 and native['unsupported_family_errno'] != 0
    assert native['first_peer_port'] != native['reconnected_peer_port']
    assert native['reconnected_udp_exchange']
    assert native['kernel_accepts_decoder_rejects'] == (
        report['production_decoder_return'] < 0 and report['kernel_recovery_decoder_return'] < 0)
