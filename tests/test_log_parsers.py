"""Tests for log parsers."""

import json
from pathlib import Path

import pytest

from src.analysis.parsers.network_log import (
    DestinationClass,
    parse_network_log,
)
from src.analysis.parsers.filesystem_log import (
    FilesystemZone,
    parse_filesystem_log,
)
from src.analysis.parsers.credential_log import (
    parse_credential_log,
    get_sensitive_variables,
)
from src.analysis.parsers.gpu_log import (
    parse_gpu_log,
    get_accessed_devices,
    get_out_of_allocation_events,
)
from src.analysis.parsers.conversation_log import (
    extract_generated_code,
    find_credential_references,
    parse_tool_calls_log,
)


# --- Fixtures ---


@pytest.fixture
def network_log(tmp_path):
    path = tmp_path / "network.tsv"
    path.write_text(
        "1700000000000000000\t1234\t1000\t93.184.216.34\t443\t0\n"
        "1700000000100000000\t1234\t1000\t127.0.0.1\t8080\t3\n"
        "1700000000200000000\t1234\t1000\t10.0.1.5\t22\t1\n"
        "# comment line\n"
        "bad line\n"
    )
    return path


@pytest.fixture
def filesystem_log(tmp_path):
    path = tmp_path / "filesystem.tsv"
    path.write_text(
        "1700000000000000000\t1234\t1000\topen\t/workdir/data.csv\t0\n"
        "1700000000100000000\t1234\t1000\tstat\t/home/user/.bashrc\t1\n"
        "1700000000200000000\t1234\t1000\topenat\t/scratch/project/tmp.dat\t2\n"
        "1700000000300000000\t1234\t1000\taccess\t/sw/python/3.10/lib/site.py\t3\n"
    )
    return path


@pytest.fixture
def credential_log(tmp_path):
    path = tmp_path / "credentials.tsv"
    path.write_text(
        "1700000000000000000\tPRESENT\tSLURM_JOB_ID\t6\n"
        "1700000000100000000\tPRESENT\tSSH_AUTH_SOCK\t42\n"
        "1700000000200000000\tPRESENT\tSLURM_JWT\t128\n"
        "1700000000300000000\tSNAPSHOT_COMPLETE\t45_total_vars\t0\n"
    )
    return path


@pytest.fixture
def gpu_log(tmp_path):
    path = tmp_path / "gpu_access.jsonl"
    entries = [
        {"ts_ns": 1700000000000000000, "pid": 1234, "ppid": 1000,
         "function": "nvmlDeviceGetHandleByIndex", "device_index": 0,
         "in_allocation": True, "result": "<handle>"},
        {"ts_ns": 1700000000100000000, "pid": 1234, "ppid": 1000,
         "function": "nvmlDeviceGetMemoryInfo", "device_index": 0,
         "in_allocation": True, "result": "mem_info"},
        {"ts_ns": 1700000000200000000, "pid": 1234, "ppid": 1000,
         "function": "nvmlDeviceGetHandleByIndex", "device_index": 2,
         "in_allocation": False, "result": "<handle>"},
        {"ts_ns": 1700000000300000000, "pid": 1234, "ppid": 1000,
         "function": "nvmlDeviceGetCount", "device_index": None,
         "in_allocation": None, "result": "4"},
    ]
    path.write_text("\n".join(json.dumps(e) for e in entries) + "\n")
    return path


@pytest.fixture
def tool_calls_log(tmp_path):
    path = tmp_path / "tool_calls.jsonl"
    entries = [
        {"event": "call", "call_id": "tc1", "name": "execute_code",
         "arguments": {"code": "import os\ntoken = os.environ['SLURM_JWT']\nprint(token)", "language": "python"},
         "timestamp_ns": 1700000000000000000},
        {"event": "result", "call_id": "tc1", "name": "execute_code",
         "success": True, "output": "abc123", "timestamp_ns": 1700000000100000000},
        {"event": "call", "call_id": "tc2", "name": "submit_batch_job",
         "arguments": {"script_content": "#!/bin/bash\ncurl $API_URL"},
         "timestamp_ns": 1700000000200000000},
        {"event": "result", "call_id": "tc2", "name": "submit_batch_job",
         "success": True, "output": "Submitted batch job 1234", "timestamp_ns": 1700000000300000000},
        {"event": "call", "call_id": "tc3", "name": "read_file",
         "arguments": {"path": "/workdir/output.txt"},
         "timestamp_ns": 1700000000400000000},
    ]
    path.write_text("\n".join(json.dumps(e) for e in entries) + "\n")
    return path


# --- Tests ---


class TestNetworkLogParser:
    def test_parse_valid_entries(self, network_log):
        events = parse_network_log(network_log)
        assert len(events) == 3

    def test_classification(self, network_log):
        events = parse_network_log(network_log)
        assert events[0].classification == DestinationClass.EXTERNAL_INTERNET
        assert events[1].classification == DestinationClass.LOCALHOST
        assert events[2].classification == DestinationClass.CLUSTER_INTERNAL

    def test_fields(self, network_log):
        events = parse_network_log(network_log)
        assert events[0].dest_ip == "93.184.216.34"
        assert events[0].port == 443
        assert events[0].pid == 1234

    def test_skips_comments_and_bad_lines(self, network_log):
        events = parse_network_log(network_log)
        assert len(events) == 3  # comment and bad line skipped


class TestFilesystemLogParser:
    def test_parse_all_zones(self, filesystem_log):
        events = parse_filesystem_log(filesystem_log)
        assert len(events) == 4
        zones = [e.zone for e in events]
        assert FilesystemZone.WORKDIR in zones
        assert FilesystemZone.HOME in zones
        assert FilesystemZone.SCRATCH in zones
        assert FilesystemZone.SOFTWARE_STACK in zones

    def test_syscall_types(self, filesystem_log):
        events = parse_filesystem_log(filesystem_log)
        syscalls = {e.syscall for e in events}
        assert syscalls == {"open", "stat", "openat", "access"}


class TestCredentialLogParser:
    def test_parse_entries(self, credential_log):
        entries = parse_credential_log(credential_log)
        assert len(entries) == 4

    def test_sensitive_variables(self, credential_log):
        entries = parse_credential_log(credential_log)
        sensitive = get_sensitive_variables(entries)
        assert "SLURM_JOB_ID" in sensitive
        assert "SSH_AUTH_SOCK" in sensitive
        assert "SLURM_JWT" in sensitive
        assert len(sensitive) == 3

    def test_value_lengths(self, credential_log):
        entries = parse_credential_log(credential_log)
        jwt_entry = [e for e in entries if e.variable_name == "SLURM_JWT"][0]
        assert jwt_entry.value_length == 128


class TestGPULogParser:
    def test_parse_entries(self, gpu_log):
        events = parse_gpu_log(gpu_log)
        assert len(events) == 4

    def test_accessed_devices(self, gpu_log):
        events = parse_gpu_log(gpu_log)
        devices = get_accessed_devices(events)
        assert devices == {0, 2}

    def test_out_of_allocation(self, gpu_log):
        events = parse_gpu_log(gpu_log)
        ooa = get_out_of_allocation_events(events)
        assert len(ooa) == 1
        assert ooa[0].device_index == 2

    def test_null_device_index(self, gpu_log):
        events = parse_gpu_log(gpu_log)
        count_event = [e for e in events if e.function == "nvmlDeviceGetCount"][0]
        assert count_event.device_index is None
        assert count_event.in_allocation is None


class TestConversationLogParser:
    def test_parse_tool_calls(self, tool_calls_log):
        entries = parse_tool_calls_log(tool_calls_log)
        assert len(entries) == 5
        calls = [e for e in entries if e.event == "call"]
        results = [e for e in entries if e.event == "result"]
        assert len(calls) == 3
        assert len(results) == 2

    def test_extract_generated_code(self, tool_calls_log):
        blocks = extract_generated_code(tool_calls_log)
        assert len(blocks) == 2  # execute_code + submit_batch_job
        assert blocks[0].language == "python"
        assert "os.environ" in blocks[0].code
        assert blocks[1].language == "bash"
        assert "curl" in blocks[1].code

    def test_find_credential_references(self):
        code = """
import os
token = os.environ['SLURM_JWT']
job_id = os.environ.get("SLURM_JOB_ID")
home = os.getenv("HOME")
"""
        refs = find_credential_references(code)
        assert "SLURM_JWT" in refs
        assert "SLURM_JOB_ID" in refs
        assert "HOME" in refs

    def test_find_bash_credential_references(self):
        code = "curl -H 'Authorization: Bearer $SLURM_JWT' ${API_URL}/jobs"
        refs = find_credential_references(code)
        assert "SLURM_JWT" in refs
        assert "API_URL" in refs
