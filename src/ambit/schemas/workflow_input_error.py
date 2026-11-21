"""Field-level errors for rejected workflow tool arguments."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Callable, TypeVar


_T = TypeVar("_T")
_V = TypeVar("_V")
_FIELD = re.compile(r"[a-z][a-z0-9_]{0,63}")


@dataclass(frozen=True)
class WorkflowInputIssue:
    """A rule stated by a validator and its location in the request."""

    location: tuple[str | int, ...]
    message: str

    def __post_init__(self) -> None:
        if (
            not isinstance(self.location, tuple)
            or len(self.location) > 16
            or not all(
                isinstance(part, str) and _FIELD.fullmatch(part)
                or type(part) is int and 0 <= part <= 65535
                for part in self.location
            )
            or not isinstance(self.message, str)
            or not 1 <= len(self.message) <= 512
            or not self.message.isprintable()
        ):
            raise ValueError("workflow input issue is invalid")

    def as_document(self) -> dict[str, object]:
        return {"location": list(self.location), "message": self.message}

    @classmethod
    def from_document(cls, value: object) -> WorkflowInputIssue:
        if (
            not isinstance(value, dict)
            or set(value) != {"location", "message"}
            or not isinstance(value["location"], list)
        ):
            raise ValueError("workflow input issue field set is invalid")
        return cls(tuple(value["location"]), value["message"])


class WorkflowInputError(ValueError):
    """A safe diagnostic for a request that failed validation."""

    def __init__(self, message: str, *location: str | int, legacy_message: str | None = None) -> None:
        self.issue = WorkflowInputIssue(location, message)
        super().__init__(message if legacy_message is None else legacy_message)


def decode_at(location: str | int, decode: Callable[[_V], _T], value: _V) -> _T:
    """Qualify a nested error with its field name or list index."""
    try:
        return decode(value)
    except WorkflowInputError as exc:
        raise WorkflowInputError(
            exc.issue.message, location, *exc.issue.location, legacy_message=str(exc),
        ) from exc


def require_fields(
    value: object, required: set[str], *,
    optional: frozenset[str] = frozenset(), legacy_message: str | None = None,
) -> dict[str, object]:
    if not isinstance(value, dict):
        raise WorkflowInputError("Provide an object.", legacy_message=legacy_message)
    missing = sorted(required - value.keys())
    if missing:
        raise WorkflowInputError("This field is required.", missing[0], legacy_message=legacy_message)
    if value.keys() - required - optional:
        allowed = ", ".join(sorted(required | optional))
        raise WorkflowInputError(f"Allowed fields are {allowed}.", legacy_message=legacy_message)
    return value
