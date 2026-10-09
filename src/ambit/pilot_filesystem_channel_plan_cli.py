"""Create one source-bound filesystem plan for an already prepared pilot."""

from __future__ import annotations

import argparse
import hashlib
import os
import stat
import sys
from pathlib import Path
from typing import Sequence

from .filesystem_channel_bundle_adapter import FilesystemChannelBundleAdapterError
from .pilot_filesystem_channel_plan import (
    PilotFilesystemChannelPlanError,
    build_pilot_filesystem_channel_plan,
    pilot_filesystem_channel_plan_sha256,
    write_pilot_filesystem_channel_plan,
)
from .pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from .storage.json_pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlanDecodeError,
    decode_pilot_harness_deployment_plan,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-plan-pilot-filesystem-v01")
    parser.add_argument("--deployment-plan", required=True, type=Path)
    parser.add_argument("--deployment-plan-sha256", required=True)
    parser.add_argument("--qualification-binding", required=True, type=Path)
    parser.add_argument("--harness-source", required=True, type=Path)
    parser.add_argument("--collector-source", required=True, type=Path)
    parser.add_argument("--bpf-object-source", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser


def _load_prepared_deployment_plan(
    source: Path,
    expected_sha256: str,
) -> PilotHarnessDeploymentPlan:
    """Load the ordinary-user-owned sealed plan before privileged staging."""

    if not source.is_absolute():
        raise PilotFilesystemChannelPlanError(
            "deployment plan path must be absolute"
        )
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    descriptor = -1
    try:
        descriptor = os.open(source, flags)
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or stat.S_IMODE(before.st_mode) != 0o400
            or before.st_uid != os.geteuid()
            or before.st_size <= 0
            or before.st_size > 1_048_576
        ):
            raise PilotFilesystemChannelPlanError(
                "prepared deployment plan file is unsafe"
            )
        payload = b"".join(iter(lambda: os.read(descriptor, 65_536), b""))
        after = os.fstat(descriptor)
    except PilotFilesystemChannelPlanError:
        raise
    except OSError as exc:
        raise PilotFilesystemChannelPlanError(
            "prepared deployment plan cannot be read"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity_before = (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    )
    identity_after = (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    )
    if (
        identity_before != identity_after
        or len(payload) != before.st_size
        or hashlib.sha256(payload).hexdigest() != expected_sha256
    ):
        raise PilotFilesystemChannelPlanError(
            "prepared deployment plan changed or has the wrong digest"
        )
    try:
        value = decode_pilot_harness_deployment_plan(payload)
    except PilotHarnessDeploymentPlanDecodeError as exc:
        raise PilotFilesystemChannelPlanError(
            "prepared deployment plan is invalid"
        ) from exc
    if pilot_harness_deployment_plan_sha256(value) != expected_sha256:
        raise PilotFilesystemChannelPlanError(
            "prepared deployment plan digest does not match"
        )
    return value


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        deployment = _load_prepared_deployment_plan(
            arguments.deployment_plan,
            arguments.deployment_plan_sha256,
        )
        plan = build_pilot_filesystem_channel_plan(
            deployment,
            binding_root=arguments.qualification_binding,
            harness_source=arguments.harness_source,
            collector_source=arguments.collector_source,
            bpf_object_source=arguments.bpf_object_source,
        )
        write_pilot_filesystem_channel_plan(arguments.output, plan)
    except (
        FilesystemChannelBundleAdapterError,
        PilotFilesystemChannelPlanError,
    ) as exc:
        print(f"ambit-plan-pilot-filesystem-v01: {exc}", file=sys.stderr)
        return 1
    print(f"filesystem_plan={arguments.output}")
    print(f"filesystem_plan_sha256={pilot_filesystem_channel_plan_sha256(plan)}")
    print("verification=pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
