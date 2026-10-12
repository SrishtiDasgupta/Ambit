from __future__ import annotations

from src.ambit.network_connect_qualification_linux_cli import parser


def test_cli_freezes_the_complete_privileged_input_boundary() -> None:
    arguments = parser().parse_args(
        [
            "/tmp/evidence", "--collector", "/tmp/collector", "--bpf-object",
            "/tmp/object", "--workload", "/tmp/workload", "--cgroup-probe",
            "/tmp/probe", "--cgroup-parent", "/sys/fs/cgroup", "--cluster-name",
            "white-lion",
        ]
    )
    assert str(arguments.output_directory) == "/tmp/evidence"
    assert arguments.cluster_name == "white-lion"
