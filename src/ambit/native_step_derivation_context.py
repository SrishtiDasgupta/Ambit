"""Explicit replay inputs for the shared native operation derivation algorithms.

This value is internal to trusted derivation code. It is not an admission receipt:
the package reader must replay its sources before constructing it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class NativeStepDerivationContext:
    native_import: Path
    canonicalization: Path
    rank_process_binding: Path
    native: dict[str, object]
    canonical: dict[str, object]
    ranks: dict[str, object]

    def __post_init__(self) -> None:
        if (any(not path.is_absolute() for path in
                (self.native_import, self.canonicalization, self.rank_process_binding))
                or not isinstance(self.native.get("task_id"), str)
                or not self.native["task_id"]
                or not isinstance(self.native.get("run_id"), str) or not self.native["run_id"]
                or any(type(self.native.get(field)) is not int or self.native[field] < minimum
                       for field, minimum in (("job_id", 1), ("step_number", 0),
                                              ("node_count", 1), ("task_identity_count", 1)))
                or any(report.get(field) != self.native.get(field)
                       or type(report.get(field)) is not type(self.native.get(field))
                       for report in (self.canonical, self.ranks)
                       for field in ("run_id", "job_id", "step_number", "node_count", "task_id"))
                or self.ranks.get("rank_count") != self.native.get("task_identity_count")):
            raise ValueError("native derivation source identity disagrees")

    @property
    def task_id(self) -> str:
        return str(self.native["task_id"])

    def require_paths(self, canonicalization: Path, ranks: Path,
                      native: Path | None = None) -> None:
        if (canonicalization != self.canonicalization or ranks != self.rank_process_binding
                or (native is not None and native != self.native_import)):
            raise ValueError("native derivation source path identity disagrees")
