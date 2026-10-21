from __future__ import annotations

import json
from dataclasses import replace

import pytest

from src.ambit.schemas.production_negative_cancellation import (
    PRODUCTION_NEGATIVE_CANCELLATION_OWNER_ORDER_V01,
    ProductionNegativeCancellationEvidence,
    ProductionNegativeCancellationValidationError,
)
from src.ambit.storage.json_production_negative_cancellation import (
    ProductionNegativeCancellationDecodeError,
    decode_production_negative_cancellation_evidence,
    encode_production_negative_cancellation_evidence,
)


def evidence() -> ProductionNegativeCancellationEvidence:
    return ProductionNegativeCancellationEvidence(
        run_id="production-negative-cancellation-001",
        job_id=14210,
        step_id="14210.0",
        workload_ready_sha256="1" * 64,
        cleanup_reason="seven-channel-pre-release-cancelled",
        owner_order=PRODUCTION_NEGATIVE_CANCELLATION_OWNER_ORDER_V01,
        stopped_owners=PRODUCTION_NEGATIVE_CANCELLATION_OWNER_ORDER_V01,
        already_inactive_owners=(),
        failed_owners=(),
        trusted_release_absent=True,
        barrier_release_absent=True,
        scancel_path="/usr/bin/scancel",
        scancel_sha256="2" * 64,
        scancel_argv=("/usr/bin/scancel", "14210"),
        scancel_exit_code=0,
        scancel_stdout_sha256="3" * 64,
        scancel_stdout_size_bytes=0,
        scancel_stderr_sha256="4" * 64,
        scancel_stderr_size_bytes=0,
        terminal_accounting_sha256="5" * 64,
        terminal_native_states=("CANCELLED",),
    )


def test_cancellation_evidence_round_trips_canonically() -> None:
    frozen = evidence()

    assert decode_production_negative_cancellation_evidence(
        encode_production_negative_cancellation_evidence(frozen)
    ) == frozen


@pytest.mark.parametrize(
    "changed",
    (
        {
            "failed_owners": ("network",),
            "stopped_owners": ("filesystem", "process", "apptainer"),
        },
        {"trusted_release_absent": False},
        {"barrier_release_absent": False},
        {"scancel_argv": ("/usr/bin/scancel", "14211")},
        {"scancel_exit_code": 1},
        {"terminal_native_states": ("COMPLETED",)},
    ),
)
def test_cancellation_evidence_rejects_unproved_success(
    changed: dict[str, object],
) -> None:
    with pytest.raises(ProductionNegativeCancellationValidationError):
        replace(evidence(), **changed)


def test_cancellation_evidence_rejects_noncanonical_or_extended_json() -> None:
    payload = encode_production_negative_cancellation_evidence(evidence())
    document = json.loads(payload)

    with pytest.raises(
        ProductionNegativeCancellationDecodeError, match="noncanonical"
    ):
        decode_production_negative_cancellation_evidence(
            (json.dumps(document, indent=2) + "\n").encode()
        )

    document["invented"] = True
    with pytest.raises(ProductionNegativeCancellationDecodeError, match="invalid"):
        decode_production_negative_cancellation_evidence(
            (
                json.dumps(document, sort_keys=True, separators=(",", ":"))
                + "\n"
            ).encode()
        )
