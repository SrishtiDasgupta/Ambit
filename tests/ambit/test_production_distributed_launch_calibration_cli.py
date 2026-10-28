from __future__ import annotations

import json
from types import SimpleNamespace

import src.ambit.production_distributed_launch_calibration_cli as cli


def test_cli_materializes_explicit_design(monkeypatch, capsys) -> None:
    observed = {}
    monkeypatch.setattr(
        cli, "materialize_production_distributed_launch_calibration",
        lambda **kwargs: (
            observed.update(kwargs),
            {
                "calibration_id": "distributed-calibration-001",
                "qualified": False,
                "recommendations": {
                    "readiness_timeout_seconds": 30,
                    "authorization_timeout_seconds": 30,
                },
                "status": "calibrated-not-validated",
            },
            "f" * 64,
        )[1:],
    )
    assert cli.main([
        "create", "distributed-calibration-001", "/var/lib/ambit/calibration",
        "--trusted-uid", "0", "--implementation-sha256", "a" * 64,
        "--expected-topology", "1", "--expected-topology", "2",
        "--minimum-repetitions", "2",
        "--sample", "1", "calibration", "1",
        "/var/lib/ambit/timing-1.json", "b" * 64,
        "--sample", "2", "calibration", "1",
        "/var/lib/ambit/timing-2.json", "c" * 64,
    ]) == 0
    assert observed["expected_topologies"] == (1, 2)
    assert observed["samples"][1].topology_nodes == 2
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "calibrated-not-validated"
    assert report["verification"] == "pass"
