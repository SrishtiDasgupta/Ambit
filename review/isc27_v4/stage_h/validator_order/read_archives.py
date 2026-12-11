"""Compare validators on the retained shared archive without editing the archive."""
import argparse
import json
import pathlib
import sys
import types


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runtime')
    parser.add_argument('inventory', type=pathlib.Path)
    parser.add_argument('old', type=pathlib.Path)
    parser.add_argument('new', type=pathlib.Path)
    parser.add_argument('result', type=pathlib.Path)
    args = parser.parse_args()
    sys.path[:0] = [args.runtime, str(pathlib.Path(__file__).parent)]
    from replay import compare, current
    from src.ambit.observer_segment_storage import FilesystemArchive, iter_archive_records
    old = types.ModuleType('legacy_success_reader')
    old.__package__ = current.__package__
    exec(compile(args.old.read_bytes(), str(args.old), 'exec'), old.__dict__)
    exec(compile(args.new.read_bytes(), str(args.new), 'exec'), current.__dict__)
    archives = {}
    with args.result.open('x') as out:
        for row in json.loads(args.inventory.read_bytes()):
            path = pathlib.Path(row['archive'])
            if not path.is_absolute() or not path.is_relative_to('/nfshome') or '..' in path.parts:
                raise ValueError('receipt is outside the experiment archive')
            try:
                if path not in archives:
                    archives[path] = FilesystemArchive(path, create=False)
                data = iter_archive_records(archives[path], row['stream'], expected_terminal_sha256=row['terminal_sha256'])
                raw = b''.join(blob.rstrip(b'\n') + b'\n' for blob in data)
                verdict = compare(raw, old)
            except (OSError, ValueError, KeyError) as error:
                verdict = dict(archive_error=str(error), before='unavailable', after='unavailable')
            out.write(json.dumps(dict(row, **verdict), sort_keys=True) + '\n')
            out.flush()


if __name__ == '__main__':
    main()
