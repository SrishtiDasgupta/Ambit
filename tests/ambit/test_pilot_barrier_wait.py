from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.schemas.pilot_barrier import (
    PILOT_BARRIER_TIMEOUT_SECONDS_V01,
    BarrierRecordType,
    BarrierSubjectIdentity,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from src.ambit.storage.pilot_barrier_store import (
    PilotBarrierRecordMismatchError,
    PilotBarrierStoreError,
    publish_pilot_barrier_record,
)
from src.ambit.pilot_barrier_wait import (
    PILOT_BARRIER_POLL_INTERVAL_SECONDS_V01,
    PilotBarrierTimeoutError,
    wait_for_pilot_barrier_record,
)


RUN_ID = "pilot-csv-summary-direct-001"
NONCE = "0123456789abcdef" * 4


def coordination_directory(tmp_path: Path) -> Path:
    root = tmp_path / "coordination"
    root.mkdir(mode=0o700)
    return root


def job_ready(*, run_id: str = RUN_ID, nonce: str = NONCE) -> PilotBarrierRecord:
    return PilotBarrierRecord(
        run_id=run_id,
        nonce=nonce,
        record_type=BarrierRecordType.JOB_READY,
        created_at_utc=datetime(2026, 10, 4, 20, 30, tzinfo=timezone.utc),
        writer=BarrierWriterIdentity(
            role=BarrierWriterRole.BATCH_GATE,
            host_name="white-lion-node3",
            boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
            pid=4242,
            process_start_ticks=112233,
        ),
        subject=BarrierSubjectIdentity(
            cluster_name="white-lion",
            job_id=14125,
            step_id=None,
            node_name="white-lion-node3",
            boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
            pid=4242,
            process_start_ticks=112233,
            cgroup_path="/system.slice/slurmstepd.scope/job_14125",
            cgroup_id=98700,
        ),
    )


class FakeTime:
    def __init__(self, start: float = 0.0) -> None:
        self.now = start
        self.sleeps: list[float] = []
        self.on_sleep = None

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds
        if self.on_sleep is not None:
            self.on_sleep(len(self.sleeps))


def test_wait_returns_after_delayed_atomic_publication(tmp_path: Path) -> None:
    root = coordination_directory(tmp_path)
    expected = job_ready()
    fake = FakeTime(start=100.0)

    def publish_after_third_sleep(count: int) -> None:
        if count == 3:
            publish_pilot_barrier_record(root, expected)

    fake.on_sleep = publish_after_third_sleep

    observed = wait_for_pilot_barrier_record(
        root,
        expected_type=BarrierRecordType.JOB_READY,
        expected_run_id=RUN_ID,
        expected_nonce=NONCE,
        monotonic=fake.monotonic,
        sleep=fake.sleep,
    )

    assert observed == expected
    assert fake.sleeps == [PILOT_BARRIER_POLL_INTERVAL_SECONDS_V01] * 3


def test_timeout_uses_monotonic_deadline_and_creates_nothing(
    tmp_path: Path,
) -> None:
    root = coordination_directory(tmp_path)
    values = iter((50.0, 170.0))

    with pytest.raises(PilotBarrierTimeoutError) as raised:
        wait_for_pilot_barrier_record(
            root,
            expected_type=BarrierRecordType.JOB_READY,
            expected_run_id=RUN_ID,
            expected_nonce=NONCE,
            monotonic=lambda: next(values),
            sleep=lambda _: pytest.fail("deadline must not sleep"),
        )

    assert raised.value.record_type is BarrierRecordType.JOB_READY
    assert raised.value.timeout_seconds == PILOT_BARRIER_TIMEOUT_SECONDS_V01
    assert raised.value.elapsed_seconds == PILOT_BARRIER_TIMEOUT_SECONDS_V01
    assert list(root.iterdir()) == []


def test_caller_can_bind_timeout_and_poll_interval_to_its_plan(
    tmp_path: Path,
) -> None:
    root = coordination_directory(tmp_path)
    fake = FakeTime(start=10.0)

    with pytest.raises(PilotBarrierTimeoutError) as raised:
        wait_for_pilot_barrier_record(
            root,
            expected_type=BarrierRecordType.JOB_READY,
            expected_run_id=RUN_ID,
            expected_nonce=NONCE,
            timeout_seconds=3,
            poll_interval_seconds=0.25,
            monotonic=fake.monotonic,
            sleep=fake.sleep,
        )

    assert raised.value.timeout_seconds == 3
    assert raised.value.elapsed_seconds == 3.0
    assert fake.sleeps == [0.25] * 12


def test_record_visible_at_the_deadline_is_too_late(tmp_path: Path) -> None:
    root = coordination_directory(tmp_path)
    expected = job_ready()
    fake = FakeTime()

    def publish_at_deadline(_: int) -> None:
        fake.now = float(PILOT_BARRIER_TIMEOUT_SECONDS_V01)
        publish_pilot_barrier_record(root, expected)

    fake.on_sleep = publish_at_deadline

    with pytest.raises(PilotBarrierTimeoutError):
        wait_for_pilot_barrier_record(
            root,
            expected_type=BarrierRecordType.JOB_READY,
            expected_run_id=RUN_ID,
            expected_nonce=NONCE,
            monotonic=fake.monotonic,
            sleep=fake.sleep,
        )

    assert (root / "job-ready.json").is_file()


def test_malformed_or_mismatched_final_fails_without_retry(
    tmp_path: Path,
) -> None:
    for case in ("malformed", "mismatched"):
        root = tmp_path / case
        root.mkdir(mode=0o700)
        if case == "malformed":
            (root / "job-ready.json").write_bytes(b"{}\n")
            os.chmod(root / "job-ready.json", 0o600)
            expected_error = PilotBarrierStoreError
        else:
            publish_pilot_barrier_record(
                root,
                job_ready(run_id="different-run"),
            )
            expected_error = PilotBarrierRecordMismatchError

        clock_calls = 0

        def monotonic() -> float:
            nonlocal clock_calls
            clock_calls += 1
            return 0.0

        with pytest.raises(expected_error):
            wait_for_pilot_barrier_record(
                root,
                expected_type=BarrierRecordType.JOB_READY,
                expected_run_id=RUN_ID,
                expected_nonce=NONCE,
                monotonic=monotonic,
                sleep=lambda _: pytest.fail("invalid final must not be retried"),
            )
        assert clock_calls == 1


def test_partial_record_is_never_accepted_as_a_transition(tmp_path: Path) -> None:
    root = coordination_directory(tmp_path)
    (root / ".job-ready.injected.partial").write_bytes(b"partial")
    os.chmod(root / ".job-ready.injected.partial", 0o600)
    values = iter((0.0, 120.0))

    with pytest.raises(PilotBarrierTimeoutError):
        wait_for_pilot_barrier_record(
            root,
            expected_type=BarrierRecordType.JOB_READY,
            expected_run_id=RUN_ID,
            expected_nonce=NONCE,
            monotonic=lambda: next(values),
            sleep=lambda _: pytest.fail("deadline must not sleep"),
        )

    assert not (root / "job-ready.json").exists()


def test_public_package_exports_wait_boundary() -> None:
    from src import ambit

    assert ambit.wait_for_pilot_barrier_record is wait_for_pilot_barrier_record
    assert ambit.PilotBarrierTimeoutError is PilotBarrierTimeoutError
    assert "wait_for_pilot_barrier_record" in ambit.__all__
    assert "PilotBarrierTimeoutError" in ambit.__all__
