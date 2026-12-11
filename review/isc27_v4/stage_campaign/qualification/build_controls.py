"""Reproduce the scripted smoke runtime from the previously frozen campaign package."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
import zipfile

BASE = "6d628a5233cb4d4c5ac4616570a6f0499e26c04804b24127492e09e7473cfcc3"
ROOT = Path(__file__).resolve().parents[4]


def build(base: Path, target: Path, *, f23: bool = False) -> str:
    if sha256(base.read_bytes()).hexdigest() != BASE:
        raise ValueError("Review package digest differs")
    entry = (
        "import sys\nfrom pathlib import Path\n"
        "from src.ambit.isc_campaign_shell_control import main\n"
        "main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv)>2 and sys.argv[2] else None, "
        "sys.argv[3] if len(sys.argv)>3 else 'all')\n"
    )
    with zipfile.ZipFile(base) as old, zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED) as new:
        def add(name: str, data: bytes) -> None:
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            new.writestr(info, data)

        overlay = ("src/ambit/isc_campaign_v4_recipes.py",) if f23 else ()
        for name in old.namelist():
            if name != "__main__.py":
                add(name, (ROOT/name).read_bytes() if name in overlay else old.read(name))
        add("__main__.py", entry.encode())
        for module in ("isc_campaign_shell_control", "isc_campaign_shell_receipts", "isc_campaign_shell_agent",
                       "isc_campaign_shell_science", "isc_f23_prolog_controls", "isc_f24_sustained_publication"):
            source = Path("src/ambit") / (module + ".py")
            add(source.as_posix(), (ROOT/source).read_bytes())
    return sha256(target.read_bytes()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--f23", action="store_true")
    args = parser.parse_args()
    print(build(args.base, args.target, f23=args.f23))
