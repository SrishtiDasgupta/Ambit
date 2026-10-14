from __future__ import annotations

import pytest

from src.ambit.schemas.authority_operation_bindings import (
    AuthorityOperationBindingError,
)
from src.ambit.storage.json_authority_operation_bindings import (
    decode_authority_operation_binding_set,
    encode_authority_operation_binding_set,
)
from tests.ambit.test_authority_operation_bindings import binding_set


def test_binding_set_round_trips_canonically() -> None:
    value = binding_set()
    payload = encode_authority_operation_binding_set(value)
    assert decode_authority_operation_binding_set(payload) == value


def test_binding_set_rejects_noncanonical_json() -> None:
    payload = encode_authority_operation_binding_set(binding_set())
    with pytest.raises(AuthorityOperationBindingError):
        decode_authority_operation_binding_set(payload.replace(b'":', b'": '))

