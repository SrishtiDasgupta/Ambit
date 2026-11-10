"""Neutral host cgroup attribution, separate from Slurm scope semantics."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from typing import Union

from .pilot_process_scope_normalizer import ProcessScopeRole
from .schemas.process_sensor_records import ProcessEventKind


class HostProcessScopeRole(str, enum.Enum):
    VERIFIED_TARGET = "verified-target-cgroup"
    UNRESOLVED_DESCENDANT = "unresolved-descendant-cgroup"


ScopeRole = Union[ProcessScopeRole, HostProcessScopeRole]


def unresolved_scope_role(role: ScopeRole) -> bool:
    return role in {ProcessScopeRole.UNRESOLVED_JOB_DESCENDANT, HostProcessScopeRole.UNRESOLVED_DESCENDANT}


def decode_scope_role(value: str, *, host_schema: bool) -> ScopeRole:
    return HostProcessScopeRole(value) if host_schema else ProcessScopeRole(value)


@dataclass(frozen=True)
class HostProcessScopeEvent:
    source_sequence: int
    event_kind: ProcessEventKind
    cgroup_id: int
    pid: int
    tgid: int
    scope_role: HostProcessScopeRole


@dataclass(frozen=True)
class HostProcessScopeNormalization:
    run_id: str
    sensor_instance_id: str
    process_stream_sha256: str
    events: tuple[HostProcessScopeEvent, ...]

    def __post_init__(self) -> None:
        if (not isinstance(self.run_id, str) or not self.run_id
                or not isinstance(self.sensor_instance_id, str) or not self.sensor_instance_id
                or not isinstance(self.process_stream_sha256, str)
                or re.fullmatch(r"[0-9a-f]{64}", self.process_stream_sha256) is None
                or not isinstance(self.events, tuple)
                or any(not isinstance(item, HostProcessScopeEvent) for item in self.events)):
            raise ValueError("host process scope normalization is invalid")
        sequences = tuple(item.source_sequence for item in self.events)
        if sequences != tuple(sorted(set(sequences))):
            raise ValueError("host process scope sequence accounting is invalid")
        for item in self.events:
            if (any(type(value) is not int or value < 1 for value in (item.source_sequence, item.cgroup_id, item.pid, item.tgid))
                    or not isinstance(item.event_kind, ProcessEventKind) or not isinstance(item.scope_role, HostProcessScopeRole)):
                raise ValueError("host process scope event is invalid")
