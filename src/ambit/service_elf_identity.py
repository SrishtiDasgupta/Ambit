"""Object identity and function file offsets, independent of service/workload names.

This validates ELF identity only. It does not decode DWARF types, approve probes,
identify a live service, or qualify attachment semantics.
"""
from __future__ import annotations

import hashlib
import re
import struct
import zlib

SCHEMA = 'ambit.service-object-abi-identity/v0.1'
_MAX_BYTES = 256 * 1024 * 1024


def _pin(data: bytes, expected: str) -> None:
    if (not isinstance(data, bytes) or not 0 < len(data) <= _MAX_BYTES
            or not isinstance(expected, str) or not re.fullmatch('[0-9a-f]{64}', expected)
            or hashlib.sha256(data).hexdigest() != expected):
        raise ValueError('object digest or size disagrees')


class _ELF:
    def __init__(self, data: bytes, *, supplementary: bool = False):
        self.data = data
        if len(data) < 64 or data[:7] != b'\x7fELF\x02\x01\x01':
            raise ValueError('unsupported ELF encoding')
        header = struct.unpack('<16sHHIQQQIHHHHHH', data[:64])
        _, kind, machine, version, _, phoff, shoff, _, ehsize, phsize, phnum, shsize, shnum, names = header
        if (kind not in ((1, 2, 3) if supplementary else (2, 3)) or machine != 62 or version != 1 or ehsize != 64
                or shsize != 64 or not 1 < shnum <= 8192 or not 0 < names < shnum
                or phnum > 1024 or (phnum and phsize != 56)):
            raise ValueError('unsupported ELF topology')
        self.sections = [struct.unpack('<IIQQQQIIQQ', self.slice(shoff+i*64, 64)) for i in range(shnum)]
        self.segments = [struct.unpack('<IIQQQQQQ', self.slice(phoff+i*56, 56)) for i in range(phnum)]
        if self.sections[names][1] != 3:
            raise ValueError('ELF section names are not a string table')
        strings = self.section_bytes(self.sections[names])
        self.named = {}
        for section in self.sections[1:]:
            name = self.string(strings, section[0])
            if name in self.named:
                raise ValueError('duplicate ELF section name')
            self.named[name] = section
            if section[1] != 8:
                self.section_bytes(section)

    def slice(self, offset: int, size: int) -> bytes:
        if offset < 0 or size < 0 or offset > len(self.data) or size > len(self.data)-offset:
            raise ValueError('ELF range outside object')
        return self.data[offset:offset+size]

    @staticmethod
    def string(table: bytes, offset: int) -> str:
        if not 0 <= offset < len(table) or b'\0' not in table[offset:]:
            raise ValueError('invalid ELF string')
        try:
            return table[offset:table.index(b'\0', offset)].decode('utf-8', errors='strict')
        except UnicodeError as exc:
            raise ValueError('invalid ELF string encoding') from exc

    def section_bytes(self, section: tuple) -> bytes:
        if section[1] == 8:
            raise ValueError('ELF section has no file bytes')
        return self.slice(section[4], section[5])

    def section(self, name: str) -> bytes:
        if name not in self.named:
            raise ValueError('missing ELF section: ' + name)
        return self.section_bytes(self.named[name])

    def build_id(self) -> str:
        raw = self.section('.note.gnu.build-id')
        offset, matches = 0, []
        while offset < len(raw):
            if len(raw)-offset < 12:
                raise ValueError('truncated build ID note')
            namesz, descsz, kind = struct.unpack_from('<III', raw, offset)
            name_at = offset+12
            desc_at = name_at+((namesz+3)//4)*4
            end = desc_at+((descsz+3)//4)*4
            if end > len(raw):
                raise ValueError('invalid build ID note range')
            if raw[name_at:name_at+namesz] == b'GNU\0' and kind == 3:
                if not 4 <= descsz <= 64:
                    raise ValueError('invalid build ID length')
                matches.append(raw[desc_at:desc_at+descsz].hex())
            offset = end
        if len(matches) != 1:
            raise ValueError('missing or ambiguous build ID')
        return matches[0]

    def function(self, name: str) -> dict:
        definitions = set()
        for section in self.sections:
            if section[1] not in (2, 11):
                continue
            if section[9] != 24 or section[5] % 24 or not 0 < section[6] < len(self.sections):
                raise ValueError('invalid symbol table')
            strings = self.sections[section[6]]
            if strings[1] != 3:
                raise ValueError('invalid symbol strings')
            table = self.section_bytes(strings)
            for at in range(0, section[5], 24):
                symbol_name, info, _, index, value, size = struct.unpack(
                    '<IBBHQQ', self.slice(section[4]+at, 24))
                if self.string(table, symbol_name) != name or index == 0:
                    continue
                if info & 15 != 2 or not 0 < index < len(self.sections) or not size:
                    raise ValueError('unsupported function definition')
                target = self.sections[index]
                if (target[1] != 1 or target[2] & 6 != 6 or value < target[3]
                        or value+size > target[3]+target[5]):
                    raise ValueError('function is not file-backed executable code')
                offsets = [p[2]+value-p[3] for p in self.segments
                    if p[0] == 1 and p[1] & 1 and p[3] <= value and value+size <= p[3]+p[5]]
                if len(offsets) != 1 or offsets[0] != target[4]+value-target[3]:
                    raise ValueError('function executable segment is absent or ambiguous')
                self.slice(offsets[0], size)
                definitions.add((value, offsets[0], size))
        if len(definitions) != 1:
            raise ValueError('function definition is absent or ambiguous: ' + name)
        value, offset, size = definitions.pop()
        return dict(name=name, virtual_address=value, file_offset=offset, size=size)


def verify_object_abi(*, binary: bytes, debug: bytes, expected_binary_sha256: str,
                      expected_debug_sha256: str, functions: tuple[str, ...],
                      supplementary: bytes | None = None,
                      expected_supplementary_sha256: str | None = None) -> dict:
    """Verify exact objects and resolve requested function entries to file offsets.

    Input pins must come from the trusted setup boundary. Build IDs, paths and
    matching version names alone are insufficient. No subprocess or filesystem
    access occurs; callers own safe file acquisition and publication.
    """
    _pin(binary, expected_binary_sha256)
    _pin(debug, expected_debug_sha256)
    if (not isinstance(functions, tuple) or not 1 <= len(functions) <= 64
            or any(not isinstance(n, str) or not re.fullmatch('[A-Za-z_][A-Za-z0-9_.$]{0,255}', n) for n in functions)
            or len(set(functions)) != len(functions)):
        raise ValueError('function selectors are invalid')
    obj, symbols = _ELF(binary), _ELF(debug)
    build_id = obj.build_id()
    if build_id != symbols.build_id():
        raise ValueError('binary/debug build ID disagrees')
    link = obj.section('.gnu_debuglink')
    if b'\0' not in link:
        raise ValueError('invalid debug link')
    end = link.index(b'\0')
    crc_at = ((end+1+3)//4)*4
    if (not end or b'/' in link[:end] or b'\\' in link[:end] or len(link) != crc_at+4
            or any(link[end:crc_at])):
        raise ValueError('invalid debug link shape')
    crc = struct.unpack_from('<I', link, crc_at)[0]
    if crc != zlib.crc32(debug):
        raise ValueError('debug link CRC disagrees')
    altlinks = [o.section('.gnu_debugaltlink') for o in (obj, symbols) if '.gnu_debugaltlink' in o.named]
    supplementary_id = None
    if altlinks:
        if (supplementary is None or expected_supplementary_sha256 is None
                or len(set(altlinks)) != 1):
            raise ValueError('supplementary object missing or links disagree')
        alt = altlinks[0]
        if b'\0' not in alt or alt.index(b'\0') == 0:
            raise ValueError('invalid supplementary link')
        _pin(supplementary, expected_supplementary_sha256)
        supplementary_id = _ELF(supplementary, supplementary=True).build_id()
        if alt[alt.index(b'\0')+1:].hex() != supplementary_id:
            raise ValueError('supplementary build ID disagrees')
    elif supplementary is not None or expected_supplementary_sha256 is not None:
        raise ValueError('unreferenced supplementary object')
    return dict(schema_version=SCHEMA, binary_sha256=expected_binary_sha256,
        debug_sha256=expected_debug_sha256, build_id=build_id, debuglink_crc32=f'{crc:08x}',
        supplementary_sha256=expected_supplementary_sha256, supplementary_build_id=supplementary_id,
        functions=[obj.function(name) for name in functions], layout_verified=False,
        attachment_qualified=False)
