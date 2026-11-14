"""Wait for a released workload independently of observation health."""
from __future__ import annotations

from collections.abc import Callable
import subprocess
import threading
import time
from typing import Any


def record_observation_failure(failures: dict, source: str, phase: str, error: Exception) -> None:
    """Keep one bounded, payload-free diagnostic per source and operation."""
    errno = getattr(error, 'errno', None)
    failures.setdefault(source + '/' + phase,
                        {'error_type': type(error).__name__[:80],
                         'errno': errno if type(errno) is int else None})


def observe(failures: dict, source: str, phase: str, action: Callable[[], Any]) -> Any:
    """A failed observation cannot replace an independent workload result."""
    try:
        return action()
    except Exception as exc:
        record_observation_failure(failures, source, phase, exc)
        return None


def wait_for_released_controller(
    child: subprocess.Popen, *, deadline: float, stop_event: threading.Event | None,
    checks: dict[str, Callable[[], None]], scope_empty: Callable[[], bool],
    stop_workload: Callable[[], None], failures: dict,
) -> dict:
    """Stop owned work only for an explicit request or its original deadline.

    The caller establishes ownership before release and supplies the actual
    execution-scope check/stop operation. Sensor callbacks must be bounded.
    Root exit alone is not permission to kill remaining descendants.
    """
    returncode = None
    while True:
        for source, check in checks.items():
            if source + '/health' not in failures:
                observe(failures, source, 'health', check)
        if returncode is None:
            returncode = observe(failures, 'workload', 'poll', child.poll)
        empty = observe(failures, 'scope', 'inspect', scope_empty)
        if returncode is not None and empty is True:
            return {'process_returncode': returncode, 'scope_empty': True, 'stop_reason': None}
        remaining = deadline - time.monotonic()
        reason = ('explicit-cancellation' if stop_event is not None and stop_event.is_set()
                  else 'workload-deadline' if remaining <= 0 else None)
        if reason is not None:
            observe(failures, 'workload', 'stop', stop_workload)
            code = observe(failures, 'workload', 'wait', lambda: child.wait(timeout=5))
            # A previously waited root outcome is not rewritten because its
            # remaining descendants needed cancellation.
            if returncode is None:
                returncode = code
            empty = observe(failures, 'scope', 'inspect', scope_empty)
            return {'process_returncode': returncode, 'scope_empty': empty, 'stop_reason': reason}
        if returncode is None:
            try:
                returncode = child.wait(timeout=min(.25, remaining))
            except subprocess.TimeoutExpired:
                pass
            except Exception as exc:
                record_observation_failure(failures, 'workload', 'wait', exc)
                time.sleep(min(.05, remaining))
        else:
            time.sleep(min(.05, remaining))
