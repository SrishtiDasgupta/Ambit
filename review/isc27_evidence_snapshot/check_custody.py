"""Verify extracted local custody members against the release's artifact inventory."""
import argparse
import hashlib
from pathlib import Path

from verify import require, rows


def verify_members(root: Path) -> int:
    fingerprints = {}
    count = 0
    for row in rows("ARTIFACT_MANIFEST.csv"):
        if row["retrieval"] not in ("Git export and custody", "custody bundle"):
            continue
        path = root / row["source_path"]
        stat = path.stat()
        require(path.is_file() and not path.is_symlink() and stat.st_size == int(row["bytes"]), str(path))
        inode = stat.st_dev, stat.st_ino
        if inode not in fingerprints:
            with path.open("rb") as source:
                fingerprints[inode] = hashlib.file_digest(source, "sha256").hexdigest()
        require(fingerprints[inode] == row["sha256"], str(path))
        count += 1
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="repository root into which the archive was extracted")
    print(f"{verify_members(parser.parse_args().root)} member checks passed")
