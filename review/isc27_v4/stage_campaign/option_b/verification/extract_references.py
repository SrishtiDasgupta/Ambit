"""Reproduce the three independent reference files on the operator workstation."""
import argparse
from hashlib import sha256
from pathlib import Path
import tempfile
import tarfile


def extract(archives: dict, directory: Path) -> None:
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.is_symlink() or directory.stat().st_mode & 0o077:
        raise PermissionError(directory)
    for workflow, (archive, member, expected) in archives.items():
        with tarfile.open(archive, 'r:gz') as stream:
            info = stream.getmember(member)
            if not info.isfile():
                raise ValueError(member)
            data = stream.extractfile(info).read()
        if sha256(data).hexdigest() != expected:
            raise ValueError(f'{workflow} reference hash differs from the verified source')
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as out:
            out.write(data)
        Path(out.name).replace(directory/(workflow+'.json'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('noaa_login_archive', type=Path)
    parser.add_argument('scientific_fixture', type=Path)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    extract({
        'noaa': (args.noaa_login_archive, 'harness/project/contract/reference.json', 'f4bd86f79cab7e66f9893ea9e830268843663c6a8f63f806bfdafddd092541ca'),
        'lammps': (args.scientific_fixture, 'lammps/contract/specification.json', '5343c5ef71ff88bedf03487279ef97a39dbb2a366b1d431dce11769b957a4c00'),
        'gr4j': (args.scientific_fixture, 'gr4j/contract/reference.json', '08f48b7a1637ed0555b7253fc431762c9c85b8643808f57de17f571ecab639d3'),
    }, args.directory)
