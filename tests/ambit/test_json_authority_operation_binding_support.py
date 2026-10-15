from __future__ import annotations

import pytest

from src.ambit.schemas.authority_operation_binding_support import (
    AuthorityOperationBindingSupportError,
)
from src.ambit.storage.json_authority_operation_binding_support import (
    decode_authority_operation_binding_support_set,
    encode_authority_operation_binding_support_set,
)
from tests.ambit.test_authority_operation_binding_support import (
    support,
    support_set,
)


def test_binding_support_codec_is_canonical() -> None:
    value = support_set(support())
    payload = encode_authority_operation_binding_support_set(value)
    assert decode_authority_operation_binding_support_set(payload) == value


@pytest.mark.parametrize(
    "payload",
    (
        b"{}\n",
        b'{"bindings":[]}\n',
        encode_authority_operation_binding_support_set(
            support_set(support())
        ).replace(b'":', b'": '),
    ),
)
def test_binding_support_decoder_rejects_incomplete_or_noncanonical_bytes(
    payload: bytes,
) -> None:
    with pytest.raises(AuthorityOperationBindingSupportError):
        decode_authority_operation_binding_support_set(payload)
