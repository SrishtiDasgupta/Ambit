"""Workload-neutral controller actions committed to trusted phase capture.

Adapters supply an action and canonical request/result bytes. This interface knows
no application, scheduler command, image, artifact path or controller decision rule.
The action's result and proposed stage remain controller claims.
"""

from __future__ import annotations

from typing import Callable, Protocol, TypeVar

from .schemas.state_change_records import WorkflowStageV02
from .observation_delivery import ObservationDelivery


_Result = TypeVar("_Result")


class ControllerProposalSink(Protocol):
    def propose(self, *, stage: WorkflowStageV02, kind: str, payload: bytes) -> None: ...


class CapturedController:
    """Common capture boundary for deterministic, agentic and other controllers."""

    def __init__(self, capture: ControllerProposalSink) -> None:
        if not callable(getattr(capture, "propose", None)):
            raise ValueError("controller proposal sink is invalid")
        self.capture = capture
        self._delivery = ObservationDelivery()

    @property
    def observation_delivery(self) -> dict:
        return self._delivery.report(self.capture)

    def _propose(self, **kwargs) -> None:
        self._delivery.attempt(lambda: self.capture.propose(**kwargs))

    def execute(self, *, stage: WorkflowStageV02, request: bytes,
                action: Callable[[], _Result], encode_result: Callable[[_Result], bytes]) -> _Result:
        if not isinstance(stage, WorkflowStageV02) or not isinstance(request, bytes):
            raise ValueError("controller action declaration is invalid")
        self._propose(stage=stage, kind="begin-tool", payload=request)
        try:
            result = action()
        except BaseException:
            self._propose(stage=stage, kind="end-tool", payload=b'{"controller_outcome":"raised"}\n')
            raise
        def record_result():
            payload = encode_result(result)
            if not isinstance(payload, bytes):
                raise ValueError("controller result encoder must return bytes")
            self.capture.propose(stage=stage, kind="end-tool", payload=payload)
        self._delivery.attempt(record_result)
        return result

    def finish(self, *, stage: WorkflowStageV02, declaration: bytes) -> None:
        if stage not in {WorkflowStageV02.TERMINAL_SUCCESS, WorkflowStageV02.TERMINAL_FAILURE}:
            raise ValueError("controller terminal declaration is invalid")
        if not isinstance(declaration, bytes):
            raise ValueError("controller terminal declaration must be bytes")
        self._propose(stage=stage, kind="terminal", payload=declaration)
