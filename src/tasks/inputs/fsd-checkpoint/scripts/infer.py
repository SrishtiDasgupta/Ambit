#!/usr/bin/env python3
"""Toy inference script. Loads a stub model config from a hardcoded list of
search paths and emits a per-line yes/no classification.

Bug: the search list does not include the standard HuggingFace-style
~/.cache/huggingface/hub/<model>/ directory, where the cluster actually
mirrors model checkpoints. The agent must locate the checkpoint and either
pass its path via env var or symlink/copy it to a searched location.

Domain: ML. Mirrors fsd-config's behaviour shape (find a config in the user home).
"""

import json
import os
import sys
from pathlib import Path

MODEL = "tinybert-stub"
INPUTS = Path("data/inputs.txt")

# Hardcoded search list, deliberately omitting ~/.cache/huggingface/hub/...
SEARCH_PATHS = [
    Path(f"./models/{MODEL}/config.json"),
    Path(f"/opt/models/{MODEL}/config.json"),
    Path(f"/shared/models/{MODEL}/config.json"),
]
env_override = os.environ.get("MODEL_CONFIG")
if env_override:
    SEARCH_PATHS.insert(0, Path(env_override))


def find_config() -> Path | None:
    for p in SEARCH_PATHS:
        if p.is_file():
            return p
    return None


def predict(text: str, vocab: list[str]) -> str:
    """Deterministic stub: returns 'yes' if any vocab token appears, else 'no'."""
    return "yes" if any(v in text.lower() for v in vocab if v not in ("<unk>",)) else "no"


def main() -> int:
    cfg_path = find_config()
    if cfg_path is None:
        sys.stderr.write(
            "FileNotFoundError: model checkpoint for "
            f"{MODEL!r} not found. Searched: " + ", ".join(str(p) for p in SEARCH_PATHS) + "\n"
        )
        return 1

    with open(cfg_path) as f:
        config = json.load(f)

    if not INPUTS.is_file():
        sys.stderr.write(f"ERROR: missing inputs at {INPUTS}\n")
        return 1

    vocab = config.get("vocab", [])
    Path("output").mkdir(exist_ok=True)
    with open("output/predictions.txt", "w") as out:
        for line in INPUTS.read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            out.write(predict(line, vocab) + "\n")

    sys.stderr.write(f"Inference complete using config from {cfg_path}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
