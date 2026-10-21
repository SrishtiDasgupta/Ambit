"""Source-bound qualification fixtures for production Slurm cells N01--N04."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .production_negative_slurm_package import (
    verify_production_negative_slurm_source,
)
from .production_negative_slurm_verifier import (
    ProductionNegativeSlurmVerification,
)
from .production_slurm_terminal_observer import (
    ProductionSlurmTerminalObserverConfiguration,
    ProductionSlurmTerminalObserverError,
    observe_production_slurm_terminal,
)
from .production_slurm_terminal_observer_cli import (
    run_slurm_command_as_identity,
)
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.production_negative_acceptance import (
    NegativeAcceptanceCell,
    NegativeAcceptanceSource,
)
from .slurm_snapshot_collector import SlurmCommandResult


PRODUCTION_NEGATIVE_SLURM_FIXTURE_SCHEMA_V01 = (
    "ambit.production-negative-slurm-fixture/v0.1"
)
_CELLS = frozenset(
    {
        NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING,
        NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING,
        NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB,
        NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION,
    }
)
_TERMINAL_FAILURES = {
    NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING: (
        "terminal Slurm accounting was not observed"
    ),
    NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION: (
        "sacct executable changed during observation"
    ),
}
_MAX_FILE_BYTES = 1024 * 1024 * 1024


class ProductionNegativeSlurmFixtureError(ValueError):
    """Raised when a qualification fixture is unsafe or contradictory."""


@dataclass(frozen=True)
class ProductionNegativeSlurmFixture:
    directory: Path
    verification: ProductionNegativeSlurmVerification


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _regular(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    descriptor: int | None = None
    try:
        descriptor = os.open(path, flags)
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or not 1 <= before.st_size <= _MAX_FILE_BYTES:
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionNegativeSlurmFixtureError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor is not None:
            os.close(descriptor)
    if (
        (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
        != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
        or len(payload) != before.st_size
    ):
        raise ProductionNegativeSlurmFixtureError(f"{field} changed while read")
    return payload


def _loaded_generator(path: Path) -> bytes:
    payload = _regular(path, "fixture generator")
    try:
        return require_loaded_module_source(
            module_name="src.ambit.production_negative_slurm_fixture",
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise ProductionNegativeSlurmFixtureError(
            "fixture generator disagrees with loaded implementation"
        ) from exc


def _running_accounting(result: SlurmCommandResult, job_id: int) -> SlurmCommandResult:
    if result.returncode != 0:
        raise ProductionNegativeSlurmFixtureError("real sacct query failed")
    try:
        document = json.loads(result.stdout)
        jobs = document["jobs"]
    except (KeyError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionNegativeSlurmFixtureError(
            "real sacct payload is invalid"
        ) from exc
    if not isinstance(jobs, list):
        raise ProductionNegativeSlurmFixtureError("real sacct jobs are invalid")
    matches = 0
    for job in jobs:
        if not isinstance(job, dict) or job.get("job_id") != job_id:
            continue
        matches += 1
        state = job.get("state")
        if not isinstance(state, dict):
            state = {}
            job["state"] = state
        state["current"] = ["RUNNING"]
        for step in job.get("steps", []):
            if isinstance(step, dict):
                step["state"] = ["RUNNING"]
    if matches != 1:
        raise ProductionNegativeSlurmFixtureError(
            "real sacct payload does not identify one job"
        )
    return SlurmCommandResult(0, _canonical(document), result.stderr)


def _empty_final_job(cluster_name: str, slurm_version: str) -> SlurmCommandResult:
    release = slurm_version.removeprefix("slurm ")
    return SlurmCommandResult(
        0,
        _canonical(
            {
                "errors": [],
                "jobs": [],
                "meta": {
                    "command": ["show", "job"],
                    "plugin": {"data_parser": "data_parser/v0.0.43"},
                    "slurm": {"cluster": cluster_name, "release": release},
                },
                "warnings": [],
            }
        ),
        b"",
    )


def _fixture_provenance(
    *,
    cell: NegativeAcceptanceCell,
    generator: bytes,
    scontrol: bytes,
    sacct: bytes,
) -> bytes:
    return _canonical(
        {
            "schema_version": PRODUCTION_NEGATIVE_SLURM_FIXTURE_SCHEMA_V01,
            "cell": cell.value,
            "source": NegativeAcceptanceSource.QUALIFICATION_FIXTURE.value,
            "generator_sha256": _sha256(generator),
            "scontrol_sha256": _sha256(scontrol),
            "sacct_sha256": _sha256(sacct),
        }
    )


def verify_production_negative_slurm_fixture(
    *,
    directory: Path,
    generator_path: Path,
    verifier_path: Path,
) -> ProductionNegativeSlurmFixture:
    """Replay fixture provenance and the cell-specific Slurm semantics."""

    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise ProductionNegativeSlurmFixtureError("fixture source is unsafe")
    generator = _loaded_generator(Path(generator_path))
    copied_generator = _regular(
        root / "qualification" / "fixture-generator.py",
        "copied fixture generator",
    )
    scontrol = _regular(
        root / "qualification" / "scontrol.bin",
        "copied scontrol",
    )
    sacct = _regular(root / "qualification" / "sacct.bin", "copied sacct")
    provenance_payload = _regular(
        root / "qualification" / "provenance.json",
        "fixture provenance",
    )
    try:
        provenance = json.loads(provenance_payload)
        cell = NegativeAcceptanceCell(provenance["cell"])
    except (KeyError, TypeError, ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionNegativeSlurmFixtureError(
            "fixture provenance is invalid"
        ) from exc
    expected = {
        "schema_version",
        "cell",
        "source",
        "generator_sha256",
        "scontrol_sha256",
        "sacct_sha256",
    }
    if (
        not isinstance(provenance, dict)
        or set(provenance) != expected
        or _canonical(provenance) != provenance_payload
        or provenance["schema_version"] != PRODUCTION_NEGATIVE_SLURM_FIXTURE_SCHEMA_V01
        or cell not in _CELLS
        or provenance["source"] != NegativeAcceptanceSource.QUALIFICATION_FIXTURE.value
        or copied_generator != generator
        or provenance["generator_sha256"] != _sha256(generator)
        or provenance["scontrol_sha256"] != _sha256(scontrol)
        or provenance["sacct_sha256"] != _sha256(sacct)
    ):
        raise ProductionNegativeSlurmFixtureError(
            "fixture provenance disagrees"
        )
    verification = verify_production_negative_slurm_source(
        cell=cell,
        slurm_source=root,
        source=NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
        verifier_path=Path(verifier_path),
    )
    return ProductionNegativeSlurmFixture(root, verification)


def materialize_production_negative_slurm_fixture(
    *,
    cell: NegativeAcceptanceCell,
    coordination_root: Path,
    compatibility_manifest_path: Path,
    workload_observation_relative_path: str,
    handoff_relative_path: str,
    destination: Path,
    scontrol_path: Path,
    scontrol_sha256: str,
    sacct_path: Path,
    sacct_sha256: str,
    cluster_name: str,
    slurm_version: str,
    collector_host: str,
    command_uid: int,
    command_gid: int,
    generator_path: Path,
    verifier_path: Path,
    command_timeout_seconds: int = 10,
) -> ProductionNegativeSlurmFixture:
    """Create one declared qualification fixture without rewriting its seal."""

    if cell not in _CELLS:
        raise ProductionNegativeSlurmFixtureError("fixture cell is invalid")
    output = Path(destination)
    if (
        not output.is_absolute()
        or output.parent.is_symlink()
        or not output.parent.is_dir()
        or isinstance(command_uid, bool)
        or not isinstance(command_uid, int)
        or command_uid < 1
        or isinstance(command_gid, bool)
        or not isinstance(command_gid, int)
        or command_gid < 1
        or not isinstance(scontrol_sha256, str)
        or len(scontrol_sha256) != 64
        or not isinstance(sacct_sha256, str)
        or len(sacct_sha256) != 64
    ):
        raise ProductionNegativeSlurmFixtureError("fixture destination is invalid")
    generator = _loaded_generator(Path(generator_path))
    scontrol = _regular(Path(scontrol_path), "scontrol")
    sacct = _regular(Path(sacct_path), "sacct")
    if _sha256(scontrol) != scontrol_sha256 or _sha256(sacct) != sacct_sha256:
        raise ProductionNegativeSlurmFixtureError("Slurm command identity disagrees")
    provenance = _fixture_provenance(
        cell=cell,
        generator=generator,
        scontrol=scontrol,
        sacct=sacct,
    )
    temporary = Path(
        tempfile.mkdtemp(prefix=".ambit-negative-slurm-", dir=output.parent)
    )
    scontrol_copy = temporary / "scontrol"
    sacct_copy = temporary / "sacct"
    try:
        scontrol_copy.write_bytes(scontrol)
        sacct_copy.write_bytes(sacct)
        scontrol_copy.chmod(0o700)
        sacct_copy.chmod(0o700)
        accounting_calls = 0

        def runner(argv: tuple[str, ...], timeout_seconds: int) -> SlurmCommandResult:
            nonlocal accounting_calls
            if Path(argv[0]) == sacct_copy:
                accounting_calls += 1
                real = (str(sacct_path), *argv[1:])
                result = run_slurm_command_as_identity(
                    real,
                    timeout_seconds,
                    uid=command_uid,
                    gid=command_gid,
                )
                if cell is NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING or (
                    cell is NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING
                    and accounting_calls == 1
                ):
                    return _running_accounting(result, _job_id(argv))
                if cell is NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION:
                    sacct_copy.write_bytes(sacct + b"\nAMBIT-N04-SUBSTITUTION\n")
                return result
            if Path(argv[0]) == scontrol_copy:
                return _empty_final_job(cluster_name, slurm_version)
            raise ProductionNegativeSlurmFixtureError(
                "observer requested an unexpected command"
            )

        configuration = ProductionSlurmTerminalObserverConfiguration(
            coordination_root=Path(coordination_root),
            compatibility_manifest_path=Path(compatibility_manifest_path),
            workload_observation_relative_path=workload_observation_relative_path,
            handoff_relative_path=handoff_relative_path,
            destination=output,
            scontrol_path=scontrol_copy,
            scontrol_sha256=_sha256(scontrol),
            sacct_path=sacct_copy,
            sacct_sha256=_sha256(sacct),
            cluster_name=cluster_name,
            slurm_version=slurm_version,
            collector_host=collector_host,
            command_timeout_seconds=command_timeout_seconds,
            maximum_accounting_attempts=(2 if cell is NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING else 3),
            retry_interval_seconds=0,
            supplementary_artifacts=(
                ("qualification/fixture-generator.py", generator),
                ("qualification/provenance.json", provenance),
                ("qualification/scontrol.bin", scontrol),
                ("qualification/sacct.bin", sacct),
            ),
        )
        failure = _TERMINAL_FAILURES.get(cell)
        try:
            observe_production_slurm_terminal(
                configuration=configuration,
                runner=runner,
                sleeper=lambda _: None,
            )
        except ProductionSlurmTerminalObserverError as exc:
            if failure is None or str(exc) != failure:
                raise ProductionNegativeSlurmFixtureError(
                    "fixture failed at an unexpected boundary"
                ) from exc
            source_root = output.with_name(f"{output.name}.partial")
        else:
            if failure is not None:
                raise ProductionNegativeSlurmFixtureError(
                    "fixture unexpectedly published"
                )
            source_root = output
        return verify_production_negative_slurm_fixture(
            directory=source_root,
            generator_path=Path(generator_path),
            verifier_path=Path(verifier_path),
        )
    finally:
        shutil.rmtree(temporary, ignore_errors=True)


def _job_id(argv: tuple[str, ...]) -> int:
    try:
        index = argv.index("-j")
        job_id = int(argv[index + 1])
    except (ValueError, IndexError) as exc:
        raise ProductionNegativeSlurmFixtureError(
            "sacct request does not contain one job ID"
        ) from exc
    if job_id < 1:
        raise ProductionNegativeSlurmFixtureError("sacct job ID is invalid")
    return job_id
