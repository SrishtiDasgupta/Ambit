"""Reproduce the pinned launcher package from Git and explicitly selected campaign files."""
from __future__ import annotations

import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import subprocess
import tarfile
import zipfile

BASE = "4d5d536a"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
MODULES = ("isc_campaign_v4_launcher", "isc_campaign_v4_recipes", "isc_campaign_v4_site",
           "isc_campaign_v4_manifest", "isc_campaign_v4_analysis", "isc_campaign_v4_normalize")
ENTRY = "from src.ambit.isc_campaign_v4_launcher import main\nmain()\n"


def runtime(output: Path) -> str:
    product = subprocess.check_output(["git", "archive", BASE, "src"], cwd=REPO)
    modules = {f"src/ambit/{module}.py" for module in MODULES}
    with tarfile.open(fileobj=BytesIO(product), mode="r:") as tree, zipfile.ZipFile(output, "x") as archive:
        def add(name: str, data: bytes) -> None:
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data)

        add("__main__.py", ENTRY.encode())
        selected = {item.name for item in tree.getmembers() if item.isfile()
                    and (item.name.startswith("src/ambit/") or item.name == "src/__init__.py")}
        for name in sorted(selected | modules):
            raw = (REPO/name).read_bytes() if name in modules else tree.extractfile(name).read()
            add(name, raw)
    return sha256(output.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    args = parser.parse_args()
    print(runtime(args.runtime))


if __name__ == "__main__":
    main()
