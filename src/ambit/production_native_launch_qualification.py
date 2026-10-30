"""Read-only qualification replay for one scheduler-native allocation."""

from __future__ import annotations

import json
from pathlib import Path

from .production_native_evidence_transfer import (
    ProductionNativeEvidenceTransferStore,
)
from .production_native_launch_evidence import ProductionNativeLaunchEvidenceStore


class ProductionNativeLaunchQualificationError(RuntimeError):
    """Raised when a native allocation is incomplete or internally inconsistent."""


def verify_production_native_launch_qualification(
    *, evidence_root: Path, job_id: int, step_number: int, trusted_uid: int = 0
) -> bytes:
    """Replay launch control and every committed node package without mutation."""

    evidence = ProductionNativeLaunchEvidenceStore(
        root=evidence_root, trusted_uid=trusted_uid
    )
    admission = evidence.load_admission(job_id=job_id, step_number=step_number)
    report_payload = evidence.verify_report(admission)
    try:
        report = json.loads(report_payload)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ProductionNativeLaunchQualificationError(
            "native launch report is invalid"
        ) from exc
    if (
        not isinstance(report, dict)
        or report.get("verification") != "pass"
        or report.get("launch_authorized") is not True
        or report.get("capture_qualified") is not True
        or report.get("missing_task_ids") != []
        or report.get("missing_authorization_task_ids") != []
        or report.get("missing_release_task_ids") != []
        or report.get("missing_ready_nodes") != []
        or report.get("missing_terminal_nodes") != []
        or report.get("unqualified_terminal_nodes") != []
    ):
        raise ProductionNativeLaunchQualificationError(
            "native allocation is not completely qualified"
        )
    timings = report.get("rank_timings")
    if (
        not isinstance(timings, list)
        or len(timings) != admission.expected_task_count
        or any(
            not isinstance(item, dict)
            or isinstance(item.get("gate_duration_ns"), bool)
            or not isinstance(item.get("gate_duration_ns"), int)
            or item["gate_duration_ns"] < 0
            for item in timings
        )
    ):
        raise ProductionNativeLaunchQualificationError(
            "native launch timing is incomplete"
        )
    transfer = ProductionNativeEvidenceTransferStore(
        root=evidence_root, trusted_uid=trusted_uid
    ).allocation_metrics(
        run_id=admission.run_id,
        job_id=admission.job_id,
        step_number=admission.step_number,
        expected_nodes=admission.allocated_nodes,
    )
    return (
        json.dumps(
            {
                "schema_version": (
                    "ambit.production-native-launch-qualification/v0.1"
                ),
                "run_id": admission.run_id,
                "cluster_name": admission.cluster_name,
                "job_id": admission.job_id,
                "step_number": admission.step_number,
                "node_count": len(admission.allocated_nodes),
                "rank_count": admission.expected_task_count,
                "ranks_per_node": (
                    admission.expected_task_count
                    // len(admission.allocated_nodes)
                ),
                "max_launch_gate_duration_ns": max(
                    item["gate_duration_ns"] for item in timings
                ),
                "evidence_file_count": transfer["file_count"],
                "evidence_total_bytes": transfer["total_bytes"],
                "max_transfer_duration_ns": transfer[
                    "max_transfer_duration_ns"
                ],
                "node_transfers": transfer["node_transfers"],
                "launch_authorized": True,
                "capture_qualified": True,
                "verification": "pass",
            },
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")
