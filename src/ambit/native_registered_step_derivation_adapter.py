"""Closed trusted adapter connecting all-step custody to worker derivation."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from .native_step_derivation import create_native_step_derivation, verify_native_step_derivation
from .production_native_run_evidence import _canonical, _read
from .production_native_run_registry import (
    ProductionNativeRunBinding, decode_production_native_run_binding,
)


@dataclass(frozen=True)
class RegisteredNativeStepDerivationAdapter:
    source_run: Path
    source_manifest_sha256: str
    runtime_sha256: str
    adapter_id: str = "registered-native-step-derivation"
    coverage: str = "all-registered-step-derived"

    def source_for(self, binding: ProductionNativeRunBinding) -> tuple[Path, str]:
        if not self.source_run.is_absolute() or self.source_run.is_symlink():
            raise ValueError("source custody boundary is unsafe")
        manifest = _read(self.source_run / "SHA256SUMS")
        if hashlib.sha256(manifest).hexdigest() != self.source_manifest_sha256:
            raise ValueError("source custody manifest disagrees")
        metadata = _read(self.source_run / "summary.json")
        metadata_pin = hashlib.sha256(metadata).hexdigest().encode("ascii") + b"  summary.json"
        report = json.loads(metadata)
        if (_canonical(report) != metadata or metadata_pin not in manifest.splitlines()
                or report.get("schema_version") not in {"ambit.production-native-run-evidence/v0.1",
                                                         "ambit.production-native-run-evidence/v0.2"}
                or report.get("coverage") != "all-registered-step-sources"
                or report.get("adapter_id") != "registered-native-transfer-import"
                or report.get("run_id") != binding.run_id):
            raise ValueError("source custody schema or run coverage disagrees")
        name = f"attempt-{binding.attempt_ordinal:06d}-step-{binding.step_number:06d}"
        member = f"steps/{name}/SHA256SUMS"
        pins = [line.split(b"  ", 1)[0].decode("ascii") for line in manifest.splitlines()
                if line.endswith(b"  " + member.encode("ascii"))]
        source = self.source_run / "steps" / name
        if (len(pins) != 1 or hashlib.sha256(_read(source / "SHA256SUMS")).hexdigest() != pins[0]):
            raise ValueError("source custody child manifest disagrees")
        return source, pins[0]

    def require_controls(self, source: Path, plan_payload: bytes, binding_payload: bytes) -> None:
        if (_read(source / "native-run-plan.json") != plan_payload
                or _read(source / "native-run-binding.json") != binding_payload):
            raise ValueError("imported plan or binding disagrees with trusted registry")

    def create(self, *, plan_payload: bytes, binding_payload: bytes,
               destination: Path) -> dict[str, object]:
        binding = decode_production_native_run_binding(binding_payload)
        source, pin = self.source_for(binding)
        self.require_controls(source, plan_payload, binding_payload)
        return create_native_step_derivation(source=source, source_manifest_sha256=pin,
                                              destination=destination, runtime_sha256=self.runtime_sha256)

    def verify(self, directory: Path) -> dict[str, object]:
        report = json.loads(_read(directory / "summary.json"))
        # Locate by the child's retained registered binding, then verify the
        # entire child and let the outer engine compare it to its registry item.
        source_binding = json.loads(_read(directory / "source-binding.json"))
        stored = Path(source_binding["native_import"])
        if stored.parent != self.source_run / "steps" or stored.name != directory.name:
            raise ValueError("source custody step selector disagrees")
        binding = decode_production_native_run_binding(_read(stored / "native-run-binding.json"))
        source, pin = self.source_for(binding)
        if source != stored:
            raise ValueError("source custody step selector disagrees")
        replayed = verify_native_step_derivation(directory, runtime_sha256=self.runtime_sha256,
                                                 expected_source=source, expected_source_manifest_sha256=pin)
        if report != replayed:
            raise ValueError("worker step summary disagrees")
        return replayed
