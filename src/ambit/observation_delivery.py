"""Bounded diagnostics for optional metadata; no authority or task decisions."""
from __future__ import annotations

from collections.abc import Callable
import json
import sys


def emit_observation_delivery(status: dict | None) -> None:
    """Emit controller diagnostics without replacing an action's actual result."""
    if status is None:
        return
    try:
        print(json.dumps({'schema_version': 'ambit.controller-proposal-delivery/v0.1',
                          'delivery': status}, sort_keys=True), file=sys.stderr, flush=True)
    except Exception:
        # Broken diagnostic output is not a reason to change workload behavior.
        pass


class ObservationDelivery:
    """Keep counts, never secret payloads or an unbounded exception inventory.

    Callbacks must themselves be nonblocking. The live transport uses a single
    nonblocking send; this guard alone cannot make an arbitrary callback bounded.
    Main-thread cancellation remains distinct from ordinary delivery exceptions.
    """
    def __init__(self) -> None:
        self.attempts = 0
        self.failures = 0
        self.last_failure_type: str | None = None

    def attempt(self, callback: Callable[[], object]) -> None:
        self.attempts += 1
        try:
            callback()
        except Exception as exc:
            self.failures += 1
            self.last_failure_type = type(exc).__name__[:80]
            if self.failures == 1:
                emit_observation_delivery(self.status)

    @property
    def status(self) -> dict:
        return dict(attempts=self.attempts, failures=self.failures,
                    last_failure_type=self.last_failure_type,
                    evidence_kind='controller-metadata-delivery-only',
                    platform_attribution_established=False)

    def report(self, transport: object) -> dict:
        try:
            status = getattr(transport, 'delivery_status', None)
        except Exception as exc:
            status = {'unavailable': True, 'error_type': type(exc).__name__[:80]}
        return {**self.status, 'transport': status}
