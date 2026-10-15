"""Cross-channel terminal assembly for one production runtime subject."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from .production_workload_barrier import (
    ProductionWorkloadBarrierChainError,
    validate_production_workload_release,
)
from .schemas.compatibility_manifest import CompatibilityManifest
from .schemas.production_workload_barrier import (
    ProductionWorkloadReady,
    ProductionWorkloadRelease,
)
from .schemas.sensor_bundle import (
    SensorBundleOutcome,
    SensorBundlePlan,
    SensorBundleQualification,
    SensorBundleValidationError,
    SensorChannel,
    SensorChannelOutcome,
    qualify_sensor_bundle_outcome,
)
from .storage.json_compatibility_manifest import encode_compatibility_manifest
from .storage.json_sensor_bundle import (
    sensor_bundle_outcome_sha256,
    sensor_bundle_plan_sha256,
)


_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class ProductionSensorBundleTerminalError(ValueError):
    """Raised when seven terminal channels do not share one strong identity."""


@dataclass(frozen=True)
class ProductionSensorBundleTerminal:
    """Canonical outcome and qualification for one joined production lifecycle."""

    run_id: str
    compatibility_epoch_id: str
    compatibility_manifest_sha256: str
    plan_sha256: str
    outcome: SensorBundleOutcome
    qualification: SensorBundleQualification


def _utc(value: object) -> bool:
    return (
        isinstance(value, datetime)
        and value.tzinfo is not None
        and value.utcoffset() == timezone.utc.utcoffset(value)
    )


def assemble_production_sensor_bundle_terminal(
    *,
    run_id: str,
    plan: SensorBundlePlan,
    compatibility_manifest: CompatibilityManifest,
    compatibility_manifest_sha256: str,
    ready: ProductionWorkloadReady,
    release: ProductionWorkloadRelease,
    channel_outcomes: tuple[SensorChannelOutcome, ...],
    finished_at_utc: datetime,
) -> ProductionSensorBundleTerminal:
    """Join seven independently derived outcomes without weak identity inference."""

    if (
        not isinstance(run_id, str)
        or _RUN_ID.fullmatch(run_id) is None
        or not isinstance(plan, SensorBundlePlan)
        or not isinstance(compatibility_manifest, CompatibilityManifest)
        or not isinstance(ready, ProductionWorkloadReady)
        or not isinstance(release, ProductionWorkloadRelease)
        or not isinstance(channel_outcomes, tuple)
        or not all(isinstance(item, SensorChannelOutcome) for item in channel_outcomes)
        or not _utc(finished_at_utc)
        or not isinstance(compatibility_manifest_sha256, str)
        or _SHA256.fullmatch(compatibility_manifest_sha256) is None
    ):
        raise ProductionSensorBundleTerminalError(
            "production terminal inputs are invalid"
        )

    try:
        validate_production_workload_release(ready, release)
    except (TypeError, ProductionWorkloadBarrierChainError) as exc:
        raise ProductionSensorBundleTerminalError(
            "production ready/release chain disagrees"
        ) from exc
    if ready.run_id != run_id or release.run_id != run_id:
        raise ProductionSensorBundleTerminalError(
            "production ready/release run identity disagrees"
        )

    observed_manifest_sha256 = hashlib.sha256(
        encode_compatibility_manifest(compatibility_manifest)
    ).hexdigest()
    if (
        observed_manifest_sha256 != compatibility_manifest_sha256
        or release.compatibility_manifest_sha256
        != compatibility_manifest_sha256
        or release.compatibility_epoch_id
        != compatibility_manifest.compatibility_epoch_id
    ):
        raise ProductionSensorBundleTerminalError(
            "production compatibility identity disagrees"
        )

    plan_sha256 = sensor_bundle_plan_sha256(plan)
    if (
        compatibility_manifest.bundle != plan.bundle
        or compatibility_manifest.sensor_bundle_plan_sha256 != plan_sha256
    ):
        raise ProductionSensorBundleTerminalError(
            "production compatibility plan disagrees"
        )

    subject = ready.subject
    if (
        compatibility_manifest.cluster_name != subject.cluster_name
        or not any(
            node.node_name == subject.node_name
            and node.boot_id == subject.boot_id
            for node in compatibility_manifest.nodes
        )
    ):
        raise ProductionSensorBundleTerminalError(
            "production compatibility node identity disagrees"
        )

    planned = {item.channel: item for item in plan.channels}
    admitted = compatibility_manifest.channel_by_name
    for channel in SensorChannel:
        declared = planned[channel]
        compatible = admitted[channel]
        if (
            declared.producer != compatible.producer
            or declared.configuration_sha256 != compatible.configuration_sha256
            or declared.scope != compatible.scope
        ):
            raise ProductionSensorBundleTerminalError(
                f"{channel.value} channel plan disagrees with compatibility identity"
            )

    try:
        outcome = SensorBundleOutcome(
            run_id=run_id,
            sensor_bundle_plan_sha256=plan_sha256,
            finished_at_utc=finished_at_utc,
            channels=channel_outcomes,
        )
        outcome_sha256 = sensor_bundle_outcome_sha256(outcome)
        qualification = qualify_sensor_bundle_outcome(
            plan,
            plan_sha256,
            outcome,
            outcome_sha256,
        )
    except SensorBundleValidationError as exc:
        raise ProductionSensorBundleTerminalError(
            f"production terminal artifact accounting disagrees: {exc}"
        ) from exc
    return ProductionSensorBundleTerminal(
        run_id=run_id,
        compatibility_epoch_id=compatibility_manifest.compatibility_epoch_id,
        compatibility_manifest_sha256=compatibility_manifest_sha256,
        plan_sha256=plan_sha256,
        outcome=outcome,
        qualification=qualification,
    )
