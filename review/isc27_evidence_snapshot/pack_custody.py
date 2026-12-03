"""Build the restricted offline archive from the inventory. No remote access."""
import argparse
import csv
import hashlib
import json
import os
import tarfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    members = {}
    files = 0
    with args.manifest.open(newline="") as src, args.destination.open("xb") as out:
        os.chmod(args.destination, 0o600)
        with tarfile.open(fileobj=out, mode="w:gz", compresslevel=2) as archive:
            for row in csv.DictReader(src):
                if row["retrieval"] not in {"custody bundle", "Git export and custody"}:
                    continue
                path = Path(row["source_path"])
                if path.is_absolute() or ".." in path.parts or path.is_symlink() or not path.is_file():
                    raise ValueError(f"unavailable or unsafe source {path}")
                with path.open("rb") as f:
                    if hashlib.file_digest(f, "sha256").hexdigest() != row["sha256"]:
                        raise ValueError(f"source digest mismatch: {path}")
                info = tarfile.TarInfo(str(path))
                info.mode = 0o600
                prev = members.get(row["sha256"])
                if prev:
                    info.type, info.linkname = tarfile.LNKTYPE, prev
                    archive.addfile(info)
                else:
                    info.size = path.stat().st_size
                    with path.open("rb") as f:
                        archive.addfile(info, f)
                    members[row["sha256"]] = str(path)
                files += 1
    with args.destination.open("rb") as f:
        print(json.dumps(dict(file=args.destination.name, members=files, distinct_contents=len(members),
                              bytes=args.destination.stat().st_size, sha256=hashlib.file_digest(f,"sha256").hexdigest())))


if __name__ == "__main__":
    main()
