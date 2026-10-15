"""Bind declared Python source bytes to the module loader used at runtime."""

from __future__ import annotations

import importlib.util


class RuntimeImplementationIdentityError(ValueError):
    """Raised when declared source is not the source selected by Python."""


def require_loaded_module_source(
    *, module_name: str, declared_payload: bytes
) -> bytes:
    """Return source bytes only when they equal the active loader's module bytes."""

    if not isinstance(module_name, str) or not module_name:
        raise RuntimeImplementationIdentityError("module name is invalid")
    if not isinstance(declared_payload, bytes) or not declared_payload:
        raise RuntimeImplementationIdentityError("declared source is invalid")
    specification = importlib.util.find_spec(module_name)
    if (
        specification is None
        or specification.origin is None
        or specification.loader is None
        or not hasattr(specification.loader, "get_data")
    ):
        raise RuntimeImplementationIdentityError(
            "loaded module source cannot be resolved"
        )
    try:
        loaded_payload = specification.loader.get_data(specification.origin)
    except (OSError, ImportError) as exc:
        raise RuntimeImplementationIdentityError(
            "loaded module source cannot be read"
        ) from exc
    if not isinstance(loaded_payload, bytes) or loaded_payload != declared_payload:
        raise RuntimeImplementationIdentityError(
            "declared source disagrees with loaded implementation"
        )
    return loaded_payload
