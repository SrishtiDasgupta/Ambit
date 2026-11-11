"""Local object verification only: never executes the selected binary."""
from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path

from .service_elf_identity import verify_object_abi


def _read(path: str) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(descriptor)
        if (not stat.S_ISREG(before.st_mode) or before.st_uid not in (0, os.geteuid())
                or before.st_mode & 0o022 or not 0 < before.st_size <= 256*1024*1024):
            raise ValueError('unsafe object source')
        chunks, remaining = [], before.st_size
        while remaining:
            chunk = os.read(descriptor, min(remaining, 1024*1024))
            if not chunk:
                raise ValueError('object source truncated')
            chunks.append(chunk)
            remaining -= len(chunk)
        after = os.fstat(descriptor)
        fields = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns', 'st_mode', 'st_uid')
        if any(getattr(before, field) != getattr(after, field) for field in fields):
            raise ValueError('object source changed during read')
        return b''.join(chunks)
    finally:
        os.close(descriptor)


def main(argv: list[str] | None = None) -> int:
    """Validate pinned ELF inputs and create one fresh diagnostic JSON report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', required=True)
    parser.add_argument('--binary-sha256', required=True)
    parser.add_argument('--debug', required=True)
    parser.add_argument('--debug-sha256', required=True)
    parser.add_argument('--supplementary')
    parser.add_argument('--supplementary-sha256')
    parser.add_argument('--function', action='append', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    try:
        if bool(args.supplementary) != bool(args.supplementary_sha256):
            raise ValueError('supplementary source and digest must be supplied together')
        result = verify_object_abi(binary=_read(args.binary), debug=_read(args.debug),
            expected_binary_sha256=args.binary_sha256, expected_debug_sha256=args.debug_sha256,
            functions=tuple(args.function),
            supplementary=_read(args.supplementary) if args.supplementary else None,
            expected_supplementary_sha256=args.supplementary_sha256)
        payload = (json.dumps(result, sort_keys=True, separators=(',', ':'), allow_nan=False)+'\n').encode()
        # A diagnostic report, not an authority package. Never replace an earlier report.
        descriptor = os.open(Path(args.output), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        print(json.dumps({'verification': 'object-identity-only', 'report': args.output,
                          'attachment_qualified': False}, sort_keys=True))
        return 0
    except (OSError, ValueError) as exc:
        print('ambit-service-object-identity: ' + str(exc), file=sys.stderr)
        return 65


if __name__ == '__main__':
    raise SystemExit(main())
