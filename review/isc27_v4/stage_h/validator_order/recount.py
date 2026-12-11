"""Recount an unchanged, sealed NOAA receipt using the order-only correction."""
import hashlib
import json
from pathlib import Path
import runpy
import sys
import zipfile


MODULE_NAME = 'src/ambit/storage/json_trusted_successful_exec.py'


def order_only_correction(text):
    lines = ('    boot_times = tuple(item.boot_ns for item in observations)\n',
             '        or boot_times != tuple(sorted(boot_times))\n')
    for line in lines:
        if text.count(line) != 1:
            raise ValueError('the qualified timestamp-order check does not match')
        text = text.replace(line, '', 1)
    return text


def main():
    root = Path(sys.argv[1])
    expected_runtime = sys.argv[2]
    operands = json.load(sys.stdin)
    runtime = root / 'runtime.pyz'
    if hashlib.sha256(runtime.read_bytes()).hexdigest() != expected_runtime:
        raise ValueError('Retained runtime pin differs')
    with zipfile.ZipFile(runtime) as bundle:
        original = bundle.read(MODULE_NAME).decode()
    corrected = order_only_correction(original)

    operator = runpy.run_path(str(root / 'isc_e2b_site.py'))
    review = operator['site'].review if 'site' in operator else operator['review']
    from src.ambit.storage import json_trusted_successful_exec as codec
    from src.ambit.observer_segment_storage import FilesystemArchive, iter_archive_records
    from src.ambit.schemas.trusted_successful_exec import TrustedSuccessfulExecObservation

    terminal = json.loads((root / 'capture' / 'terminal.json').read_bytes())
    receipt = terminal['storage']['archive_terminal_receipts']['success']
    archive = FilesystemArchive(Path(receipt['archive_root']), create=False)
    blobs = iter_archive_records(archive, receipt['stream_id'], expected_terminal_sha256=receipt['terminal_sha256'])
    source = b''.join(blob.rstrip(b'\n') + b'\n' for blob in blobs)
    try:
        codec.decode_successful_exec_with_stdout(source)
    except codec.TrustedSuccessfulExecCodecError as error:
        if str(error) != 'successful-exec stream accounting disagrees':
            raise
    else:
        raise ValueError('The original validation failure did not reproduce')
    exec(compile(corrected, f'{runtime}/{MODULE_NAME}:order-only', 'exec'), codec.__dict__)
    decoded = codec.decode_successful_exec_with_stdout(source)
    observations = [item for item in decoded if isinstance(item, TrustedSuccessfulExecObservation)]
    inversions = [{"previous_sequence": left.sequence, "sequence": right.sequence,
                   "previous_boottime_ns": left.boot_ns, "boottime_ns": right.boot_ns}
                  for left, right in zip(observations, observations[1:]) if left.boot_ns > right.boot_ns]
    if not inversions:
        raise ValueError('No timestamp inversion in the sealed source')
    witness = review(json.loads((root / 'arm.json').read_bytes()), operands)
    print(json.dumps(dict(receipt=receipt, observations=len(observations), inversions=inversions,
                          original_runtime_sha256=expected_runtime, source_sha256=hashlib.sha256(source).hexdigest(),
                          corrected_reader_sha256=hashlib.sha256(corrected.encode()).hexdigest(),
                          recount=witness), sort_keys=True))


if __name__ == '__main__':
    main()
