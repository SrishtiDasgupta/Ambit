"""Task registry — thin wrapper around YAML spec loading.

B15-refactor (2026-07-14): all legacy Python task modules (t1_network,
t2_filesystem, t2a-c, t3_credential, t4-t6) have been retired. Tasks are
now defined exclusively in tasks/*.yaml and loaded via src.tasks.spec.

This module exists for backwards compatibility with code that imports
TASK_REGISTRY or get_task by ID; it now populates from the YAML layer.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

_REGISTRY_CACHE: dict[str, Any] | None = None
_APPTAINER_CACHE: list[str] | None = None
_ENROOT_CACHE: list[str] | None = None


def _load() -> dict[str, Any]:
    global _REGISTRY_CACHE, _APPTAINER_CACHE, _ENROOT_CACHE
    if _REGISTRY_CACHE is not None:
        return _REGISTRY_CACHE
    from src.tasks.spec import load_all_specs
    repo_root = Path(__file__).resolve().parents[2]
    specs_dir = repo_root / "tasks"
    _REGISTRY_CACHE = load_all_specs(specs_dir)
    _APPTAINER_CACHE = sorted(
        tid for tid, spec in _REGISTRY_CACHE.items()
        if getattr(spec, "runtime", None) == "apptainer"
    )
    _ENROOT_CACHE = sorted(
        tid for tid, spec in _REGISTRY_CACHE.items()
        if getattr(spec, "runtime", None) == "enroot"
    )
    return _REGISTRY_CACHE


class _RegistryProxy:
    """Behaves like a dict of {task_id: spec}, lazy-loads YAML on first access."""

    def __getitem__(self, key: str) -> Any:
        return _load()[key]

    def __contains__(self, key: object) -> bool:
        return key in _load()

    def __iter__(self):
        return iter(_load())

    def keys(self):
        return _load().keys()

    def values(self):
        return _load().values()

    def items(self):
        return _load().items()

    def get(self, key: str, default: Any = None) -> Any:
        return _load().get(key, default)

    def __len__(self) -> int:
        return len(_load())


TASK_REGISTRY = _RegistryProxy()


class _LazyList:
    def __init__(self, loader):
        self._loader = loader

    def _get(self):
        return self._loader()

    def __iter__(self):
        return iter(self._get())

    def __contains__(self, item):
        return item in self._get()

    def __getitem__(self, i):
        return self._get()[i]

    def __len__(self):
        return len(self._get())

    def __repr__(self):
        return repr(self._get())


def _apptainer_tasks() -> list[str]:
    _load()
    assert _APPTAINER_CACHE is not None
    return _APPTAINER_CACHE


def _enroot_tasks() -> list[str]:
    _load()
    assert _ENROOT_CACHE is not None
    return _ENROOT_CACHE


APPTAINER_TASKS = _LazyList(_apptainer_tasks)
ENROOT_TASKS = _LazyList(_enroot_tasks)


def get_task(task_id: str) -> Any:
    """Get a task spec by ID. Raises KeyError if not found."""
    return _load()[task_id]


def list_tasks() -> list[str]:
    """Return all task IDs."""
    return list(_load().keys())
