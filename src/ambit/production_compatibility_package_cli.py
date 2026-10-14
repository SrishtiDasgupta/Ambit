"""CLI for one independently replayed production compatibility package."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

from .compatibility_manifest_materializer import NormalizerMaterializationSource
from .production_compatibility_package import (
    ProductionCompatibilityContext,
    ProductionCompatibilityPackageError,
    materialize_production_compatibility_package,
    verify_production_compatibility_package,
)
from .production_sensor_bundle_admission import (
    ProductionChannelBindingRoots,
    ProductionSensorBundleAdmissionError,
    load_qualified_production_sensor_bundle,
)
from .schemas.compatibility_manifest import NodePlatformIdentity
from .schemas.run_artifacts import VersionedReference
from .storage.json_compatibility_manifest import encode_compatibility_manifest


def _utc(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("created-at must be ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("created-at must include a timezone")
    if parsed.utcoffset() != timedelta(0):
        raise argparse.ArgumentTypeError("created-at must be UTC")
    return parsed


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-package-production-compatibility-v01")
    parser.add_argument("destination", type=Path)
    parser.add_argument(
        "--verify-existing",
        action="store_true",
        help="replay an existing package without creating or changing it",
    )
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--created-at", required=True, type=_utc)
    parser.add_argument("--code-commit", required=True)
    parser.add_argument("--cluster-name", required=True)
    parser.add_argument("--slurm-version", required=True)
    parser.add_argument("--apptainer-version", required=True)
    parser.add_argument(
        "--node",
        action="append",
        nargs=4,
        required=True,
        metavar=("NAME", "KERNEL", "BOOT_ID", "BTF_SHA256"),
    )
    parser.add_argument(
        "--normalizer",
        action="append",
        nargs=5,
        required=True,
        metavar=("IDENTIFIER", "VERSION", "PATH", "SOURCE_SCHEMA", "TARGET_SCHEMA"),
    )
    parser.add_argument("--graph-builder-id", required=True)
    parser.add_argument("--graph-builder-version", required=True)
    parser.add_argument("--graph-builder-path", required=True, type=Path)
    parser.add_argument("--graph-schema", required=True)
    parser.add_argument(
        "--contract-evaluator",
        nargs=4,
        metavar=("IDENTIFIER", "VERSION", "PATH", "SCHEMA"),
    )
    parser.add_argument("--process-binding", required=True, type=Path)
    parser.add_argument("--filesystem-binding", required=True, type=Path)
    parser.add_argument("--network-binding", required=True, type=Path)
    parser.add_argument("--credential-binding", required=True, type=Path)
    parser.add_argument("--slurm-binding", required=True, type=Path)
    parser.add_argument("--apptainer-binding", required=True, type=Path)
    parser.add_argument("--device-binding", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    contract = arguments.contract_evaluator
    try:
        admitted = load_qualified_production_sensor_bundle(
            roots=ProductionChannelBindingRoots(
                process_lifecycle=arguments.process_binding,
                filesystem=arguments.filesystem_binding,
                network_service=arguments.network_binding,
                credential_context=arguments.credential_binding,
                slurm=arguments.slurm_binding,
                apptainer=arguments.apptainer_binding,
                device_accelerator=arguments.device_binding,
            ),
            created_at_utc=arguments.created_at,
        )
        context = ProductionCompatibilityContext(
            run_id=arguments.run_id,
            created_at_utc=arguments.created_at,
            code_commit=arguments.code_commit,
            cluster_name=arguments.cluster_name,
            nodes=tuple(
                NodePlatformIdentity(name, kernel, boot_id, btf_sha256)
                for name, kernel, boot_id, btf_sha256 in arguments.node
            ),
            slurm_version=arguments.slurm_version,
            apptainer_version=arguments.apptainer_version,
            normalizers=tuple(
                NormalizerMaterializationSource(
                    normalizer=VersionedReference(identifier, version),
                    implementation_path=Path(path),
                    source_schema=source_schema,
                    target_schema=target_schema,
                )
                for identifier, version, path, source_schema, target_schema in (
                    arguments.normalizer
                )
            ),
            graph_builder=VersionedReference(
                arguments.graph_builder_id,
                arguments.graph_builder_version,
            ),
            graph_builder_path=arguments.graph_builder_path,
            graph_schema=arguments.graph_schema,
            contract_evaluator=(
                None
                if contract is None
                else VersionedReference(contract[0], contract[1])
            ),
            contract_evaluator_path=(None if contract is None else Path(contract[2])),
            contract_schema=(None if contract is None else contract[3]),
        )
        created = None
        if not arguments.verify_existing:
            created = materialize_production_compatibility_package(
                admitted=admitted,
                context=context,
                destination=arguments.destination,
            )
        verified = verify_production_compatibility_package(
            directory=arguments.destination,
            admitted=admitted,
            context=context,
        )
    except (
        FileExistsError,
        OSError,
        TypeError,
        ValueError,
        ProductionCompatibilityPackageError,
        ProductionSensorBundleAdmissionError,
    ) as exc:
        print(f"ambit-package-production-compatibility-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "destination": str(verified.directory),
                "run_id": verified.compatibility_manifest.run_id,
                "channels": len(verified.compatibility_manifest.channels),
                "compatibility_epoch_id": (
                    verified.compatibility_manifest.compatibility_epoch_id
                ),
                "manifest_sha256": hashlib.sha256(
                    encode_compatibility_manifest(verified.compatibility_manifest)
                ).hexdigest(),
                "verification": "pass",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    if (
        created is not None
        and created.compatibility_manifest != verified.compatibility_manifest
    ):
        return 65
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
