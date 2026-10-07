"""Command-line entry point for composed sealed pilot identity derivation."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

from .pilot_identity_derivation import derive_pilot_identity
from .pilot_task_ancestry_normalizer import ProcessIdentityKind


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(
        prog="ambit-pilot-identity-derive-v01",
        description=(
            "verify one sealed pilot once and derive process scope plus task ancestry"
        ),
    )
    value.add_argument("evidence_root", type=Path)
    value.add_argument("output_directory", type=Path)
    return value


def main(argv: Sequence[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    result = derive_pilot_identity(
        arguments.evidence_root, arguments.output_directory
    )
    verified_anchors = sum(
        item.identity_kind is ProcessIdentityKind.VERIFIED_ANCHOR
        for item in result.ancestry.processes
    )
    print(f"output={arguments.output_directory}")
    print(f"events={result.scope.event_count}")
    print(f"tasks={len(result.ancestry.tasks)}")
    print(f"processes={len(result.ancestry.processes)}")
    print(f"verified-anchors={verified_anchors}")
    print(
        f"graph-process-candidates={len(result.ancestry.graph_process_candidates)}"
    )
    print(f"task-forks={len(result.projection.task_forks)}")
    print(f"process-spawns={len(result.projection.process_spawns)}")
    print(
        f"verified-parent-links={len(result.projection.verified_parent_links)}"
    )
    if result.parent_reconciliation is not None:
        print(
            "logical-parent-relationships="
            f"{len(result.parent_reconciliation.relationships)}"
        )
        for status in ("ebpf-only", "snapshot-only", "corroborated"):
            count = sum(
                item.support_status.value == status
                for item in result.parent_reconciliation.relationships
            )
            print(f"logical-parent-{status}={count}")
    print(f"exec-observations={len(result.projection.exec_observations)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
