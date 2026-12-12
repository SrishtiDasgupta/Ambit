"""Reproduce the closure-only controller revision from the frozen Round 3 bundle."""
from hashlib import sha256
from pathlib import Path
import sys
import zipfile

BASE_DIGEST = "2f42ba79ce05f3cc95dbe524baab82dba3df05fbc09ec9e58bb80bb10e4aa0ac"
CHANGED = {"src/ambit/isc_campaign_shell_agent.py", "src/ambit/isc_campaign_shell_receipts.py"}


def build(base, target):
    repo = Path(__file__).resolve().parents[4]
    if sha256(base.read_bytes()).hexdigest() != BASE_DIGEST:
        raise ValueError("Round 3 controller digest mismatch")
    with zipfile.ZipFile(base) as old, zipfile.ZipFile(target, "x") as new:
        if not CHANGED.issubset(old.namelist()):
            raise ValueError("Missing controller members")
        for member in old.infolist():
            content = (repo/member.filename).read_bytes() if member.filename in CHANGED else old.read(member)
            new.writestr(member, content)
    return sha256(target.read_bytes()).hexdigest()


if __name__ == "__main__":
    print(build(*map(Path, sys.argv[1:])))
