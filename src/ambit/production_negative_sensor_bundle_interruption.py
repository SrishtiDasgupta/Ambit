"""Qualification-only fail-stop injection for sensor-bundle publication."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Callable, NoReturn

from .production_sensor_bundle_package import (
    PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01,
    ProductionSensorBundlePackageSources,
    materialize_production_sensor_bundle_package,
)


PRODUCTION_NEGATIVE_INTERRUPTION_EXIT_CODE_V01 = 75


class ProductionNegativeSensorBundleInterruptionError(RuntimeError):
    """Raised when the qualification-only fail-stop cannot be made exact."""


Materializer = Callable[..., object]
Terminator = Callable[[int], NoReturn]


def interrupt_production_sensor_bundle_publication(
    *,
    milestone: str,
    destination: Path,
    run_id: str,
    sources: ProductionSensorBundlePackageSources | object,
    finished_at_utc: datetime,
    materializer: Materializer = materialize_production_sensor_bundle_package,
    terminator: Terminator = os._exit,
) -> NoReturn:
    """Stop the current process immediately after one fsynced milestone.

    This entry point exists only for N08 qualification. The ordinary production
    package CLI cannot select an interruption. ``os._exit`` intentionally bypasses
    the publisher's exception cleanup so its UUID-named staging tree remains
    available for read-only recovery inspection.
    """

    if (
        milestone not in PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01
        or not callable(materializer)
        or not callable(terminator)
    ):
        raise ProductionNegativeSensorBundleInterruptionError(
            "interruption milestone or dependency is invalid"
        )

    def stop(observed: str, staging: Path) -> None:
        if observed != milestone:
            return
        if (
            not isinstance(staging, Path)
            or not staging.is_absolute()
            or not staging.name.startswith(f".{Path(destination).name}.")
            or not staging.name.endswith(".partial")
        ):
            raise ProductionNegativeSensorBundleInterruptionError(
                "interrupted staging identity is invalid"
            )
        terminator(PRODUCTION_NEGATIVE_INTERRUPTION_EXIT_CODE_V01)
        raise ProductionNegativeSensorBundleInterruptionError(
            "interruption terminator returned"
        )

    materializer(
        destination=destination,
        run_id=run_id,
        sources=sources,
        finished_at_utc=finished_at_utc,
        milestone_observer=stop,
    )
    raise ProductionNegativeSensorBundleInterruptionError(
        "bundle publication completed without the requested interruption"
    )
