from __future__ import annotations

import json

from src.ambit.service_elf_identity_cli import main
from tests.ambit.test_service_elf_identity import pair, sha


def arguments(tmp_path):
    binary, debug = pair()
    obj, symbols, output = (tmp_path / name for name in ('object', 'debug', 'report.json'))
    obj.write_bytes(binary)
    symbols.write_bytes(debug)
    obj.chmod(0o600)
    symbols.chmod(0o600)
    return ['--binary', str(obj), '--binary-sha256', sha(binary),
        '--debug', str(symbols), '--debug-sha256', sha(debug),
        '--function', 'dispatch', '--output', str(output)], output


def test_cli_verifies_bytes_without_execution_and_refuses_overwrite(tmp_path):
    args, output = arguments(tmp_path)
    assert main(args) == 0
    original = output.read_bytes()
    result = json.loads(original)
    assert result['functions'][0]['file_offset'] == 0x210
    assert result['attachment_qualified'] is False
    assert main(args) == 65
    assert output.read_bytes() == original


def test_cli_rejects_symbolic_source_and_wrong_pin_without_publication(tmp_path):
    args, output = arguments(tmp_path)
    obj = tmp_path / 'object'
    original = tmp_path / 'original'
    obj.rename(original)
    obj.symlink_to(original)
    assert main(args) == 65
    assert not output.exists()
    args[args.index('--binary')+1] = str(original)
    args[args.index('--binary-sha256')+1] = '0'*64
    assert main(args) == 65
    assert not output.exists()
