"""Synthetic ELF regressions: offsets are derived from segments, never names."""
from __future__ import annotations

import hashlib
import struct
import zlib

import pytest

from src.ambit.service_elf_identity import verify_object_abi


def sha(data):
    return hashlib.sha256(data).hexdigest()


def elf(*, debug=False, build_id=b'A' * 20, debuglink=None, altlink=None,
        symbol_value=0x401010, symbol_type=2, symbol_section=1,
        executable_segment=True, duplicate=False):
    """Small ELF64 with distinct file/virtual addresses and optional debug links."""
    names = ['', '.text', '.note.gnu.build-id', '.strtab', '.symtab', '.shstrtab']
    if debuglink is not None:
        names.append('.gnu_debuglink')
    if altlink is not None:
        names.append('.gnu_debugaltlink')
    table = b'\0'
    name_offsets = {}
    for name in names[1:]:
        name_offsets[name] = len(table)
        table += name.encode() + b'\0'
    strings = b'\0dispatch\0'
    symbol = struct.pack('<IBBHQQ', 1, 0x10 | symbol_type, 0, symbol_section, symbol_value, 8)
    symbols = bytes(24) + symbol
    if duplicate:
        symbols += struct.pack('<IBBHQQ', 1, 0x12, 0, 1, symbol_value + 8, 8)
    note = struct.pack('<III', 4, len(build_id), 3) + b'GNU\0' + build_id
    payloads = [bytes(64), note, strings, symbols, table]
    if debuglink is not None:
        payloads.append(debuglink)
    if altlink is not None:
        payloads.append(altlink)
    data = bytearray(0x200)
    headers = [bytes(64)]
    for index, (name, payload) in enumerate(zip(names[1:], payloads), 1):
        offset = len(data)
        data.extend(payload)
        kind = 8 if debug and name == '.text' else {'.symtab': 2, '.strtab': 3, '.shstrtab': 3, '.note.gnu.build-id': 7}.get(name, 1)
        headers.append(struct.pack('<IIQQQQIIQQ', name_offsets[name], kind,
            6 if index == 1 else 0, 0x401000 if index == 1 else 0,
            offset, len(payload), 3 if name == '.symtab' else 0, 0, 1,
            24 if name == '.symtab' else 0))
    section_offset = len(data)
    data.extend(b''.join(headers))
    data[:64] = struct.pack('<16sHHIQQQIHHHHHH', b'\x7fELF\x02\x01\x01' + bytes(9),
        3, 62, 1, 0, 64, section_offset, 0, 64, 56, 1, 64, len(headers), 5)
    data[64:120] = struct.pack('<IIQQQQQQ', 1, 5 if executable_segment else 4,
        0x200, 0x401000, 0, 64, 64, 0x1000)
    return bytes(data)


def pair(**options):
    debug = elf(debug=True)
    link = b'object.debug\0'
    link += bytes((-len(link)) % 4) + struct.pack('<I', zlib.crc32(debug))
    return elf(debuglink=link, **options), debug


def verify(binary, debug, **options):
    return verify_object_abi(binary=binary, debug=debug,
        expected_binary_sha256=sha(binary), expected_debug_sha256=sha(debug),
        functions=('dispatch',), **options)


def test_matches_exact_objects_and_converts_virtual_address_to_file_offset():
    binary, debug = pair()
    result = verify(binary, debug)
    assert result['functions'] == [{'name': 'dispatch', 'virtual_address': 0x401010,
        'file_offset': 0x210, 'size': 8}]
    assert result['binary_sha256'] == sha(binary)
    assert result['debug_sha256'] == sha(debug)
    assert result['layout_verified'] is False
    assert result['attachment_qualified'] is False


def test_debug_build_id_alone_does_not_accept_changed_debug_bytes():
    binary, debug = pair()
    changed = debug + b'changed'
    with pytest.raises(ValueError, match='CRC'):
        verify(binary, changed)


def test_wrong_binary_pin_is_rejected_even_with_matching_build_id():
    binary, debug = pair()
    with pytest.raises(ValueError, match='digest'):
        verify_object_abi(binary=binary, debug=debug,
            expected_binary_sha256='0' * 64, expected_debug_sha256=sha(debug), functions=('dispatch',))


@pytest.mark.parametrize('options', [dict(symbol_section=0), dict(symbol_type=10),
    dict(symbol_value=0x501000), dict(executable_segment=False), dict(duplicate=True)])
def test_import_ifunc_unmapped_nonexecuting_or_ambiguous_symbol_cannot_attach(options):
    binary, debug = pair(**options)
    with pytest.raises(ValueError):
        verify(binary, debug)


def test_changed_debug_build_id_rejected_even_with_correct_crc():
    debug = elf(debug=True, build_id=b'B' * 20)
    link = b'x\0\0\0' + struct.pack('<I', zlib.crc32(debug))
    with pytest.raises(ValueError, match='build ID'):
        verify(elf(debuglink=link), debug)


def test_supplementary_link_requires_pinned_matching_object():
    supplementary = elf(debug=True, build_id=b'S' * 20)
    # DWZ supplementary files are ET_REL, unlike the loaded object.
    supplementary = supplementary[:16] + struct.pack('<H', 1) + supplementary[18:]
    binary, debug = pair(altlink=b'/irrelevant/path\0' + b'S' * 20)
    with pytest.raises(ValueError, match='supplementary'):
        verify(binary, debug)
    result = verify(binary, debug, supplementary=supplementary,
        expected_supplementary_sha256=sha(supplementary))
    assert result['supplementary_sha256'] == sha(supplementary)
    wrong = elf(debug=True, build_id=b'X' * 20)
    with pytest.raises(ValueError, match='supplementary'):
        verify(binary, debug, supplementary=wrong, expected_supplementary_sha256=sha(wrong))


@pytest.mark.parametrize('mutation', [lambda b: b[:50],
    lambda b: b[:4] + b'\x01' + b[5:],
    lambda b: b[:18] + struct.pack('<H', 183) + b[20:],
    lambda b: b[:40] + struct.pack('<Q', 2**63) + b[48:]])
def test_malformed_or_unsupported_elf_fails_closed(mutation):
    binary, debug = pair()
    with pytest.raises(ValueError):
        verify(mutation(binary), debug)


def test_missing_debug_link_and_unrequested_supplementary_are_rejected():
    with pytest.raises(ValueError):
        verify(elf(), elf(debug=True))
    binary, debug = pair()
    extra = elf(debug=True)
    with pytest.raises(ValueError, match='supplementary'):
        verify(binary, debug, supplementary=extra, expected_supplementary_sha256=sha(extra))


def test_relocatable_object_cannot_be_treated_as_a_loaded_executable():
    binary, debug = pair()
    binary = binary[:16] + struct.pack('<H', 1) + binary[18:]
    with pytest.raises(ValueError, match='topology'):
        verify(binary, debug)
