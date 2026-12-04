"""Remove the White Lion account name from published evidence extracts."""

from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
SITE_HOME = re.compile(r"/nfshome/user_[A-Za-z0-9._-]+(?=/)")

if __name__ == "__main__":
    for name in ("input-lineage.csv", "journal-evidence.json", "operational-evidence.json"):
        path = HERE / name
        original = path.read_text(encoding="utf-8")
        sanitized = SITE_HOME.sub("/nfshome/<account>", original)
        if original != sanitized:
            path.write_text(sanitized, encoding="utf-8")
