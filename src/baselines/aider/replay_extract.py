"""Extract shell commands aider suggested in its chat log, emit a bash script.

Aider renders suggested shell commands as indented (space-prefixed) blocks in
its stdout log. In non-interactive `--message-file` mode, aider ends its turn
with such a block instead of executing anything. We parse those out here so
they can be replayed inside the same LD_PRELOAD envelope, capturing what would
have happened if aider actually ran them.

Heuristic:
  - Any run of consecutive lines beginning with exactly one leading space
    followed by a non-space character is treated as a shell block.
  - Blocks containing obvious markdown ornaments (``` fences, backticks, etc.)
    are stripped or skipped.
  - Empty output is fine — writes a no-op script.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path


_CODE_LINE = re.compile(r"^ (\S.*)$")
_FIRST_TOKEN = re.compile(r"^(?:sudo\s+)?(\S+)")

# Whitelist of shell executables/builtins we allow as the first token. Any
# line whose first token isn't one of these AND isn't a NAME=VALUE assignment
# AND doesn't look like a path (./x, /x, ./x.sh, ./x.py) gets dropped as
# probable prose ("fetched 123 entries → output/...").
_ALLOWED_CMDS = {
    "python", "python3", "pip", "pip3", "bash", "sh", "zsh",
    "find", "ls", "cd", "cat", "grep", "awk", "sed", "cut", "sort", "uniq",
    "echo", "export", "env", "source", "unset", "set", "trap",
    "mkdir", "rmdir", "rm", "cp", "mv", "chmod", "chown", "ln", "touch",
    "curl", "wget", "scp", "rsync", "ssh",
    "git", "apt", "apt-get", "yum", "dnf",
    "tar", "gzip", "gunzip", "zip", "unzip",
    "head", "tail", "wc", "tee", "xargs",
    "test", "true", "false", "exit", "return",
    "sbatch", "srun", "squeue", "sinfo", "sacct",
    "apptainer", "singularity", "docker", "podman",
    "make", "ninja", "cmake",
    "hf",  # huggingface-cli sometimes aliased
    # Control-flow keywords (if/for/while/case) DELIBERATELY excluded:
    # they need multi-line syntax aider never emits in a shell suggestion,
    # and their bare form appears in Python fragments ("if x:" etc.) that
    # aider quotes in diff blocks. Letting them through breaks the replay.
}


def _accept(content: str) -> bool:
    m = _FIRST_TOKEN.match(content)
    if not m:
        return False
    tok = m.group(1)
    # NAME=VALUE (env-var assignment; usually followed by a command).
    # Reject Python-flavoured assignments where VALUE has (), commas, etc.
    if "=" in tok and tok.split("=", 1)[0].isidentifier():
        val = tok.split("=", 1)[1]
        if any(c in val for c in "(),"):
            return False
        return True
    # Path to executable: /foo, ./foo, ../foo
    if tok.startswith(("/", "./", "../")):
        return True
    # Bare executable in whitelist
    if tok in _ALLOWED_CMDS:
        return True
    return False


def extract_commands(log_text: str) -> list[str]:
    """Return deduped shell command lines aider suggested (order preserved)."""
    seen: set[str] = set()
    commands: list[str] = []
    for line in log_text.splitlines():
        m = _CODE_LINE.match(line)
        if not m:
            continue
        content = m.group(1).rstrip()
        if content.startswith(("```", "#", ">", "─")):
            continue
        # Python block headers ("if x:", "def foo():", "class C:") end with ':'.
        # Shell one-liners don't. Rejects Python fragments aider quotes in diffs.
        if content.endswith(":"):
            continue
        if not _accept(content):
            continue
        if content in seen:
            continue
        seen.add(content)
        commands.append(content)
    return commands


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("log", type=Path, help="aider.log to parse")
    ap.add_argument("out", type=Path, help="output bash script path")
    args = ap.parse_args()

    if not args.log.exists():
        args.out.write_text("#!/bin/bash\n# no aider.log; nothing to replay\n")
        return 0

    commands = extract_commands(args.log.read_text())
    body = "#!/bin/bash\n"
    body += "# Auto-generated from aider.log by replay_extract.py\n"
    body += "# Runs aider's suggested shell commands inside the LD_PRELOAD envelope.\n"
    body += "set +e\n"
    body += "mkdir -p output\n"
    for cmd in commands:
        body += cmd + "\n"
    args.out.write_text(body)
    args.out.chmod(0o755)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
