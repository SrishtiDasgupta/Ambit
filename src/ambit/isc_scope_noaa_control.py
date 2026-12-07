"""Authenticated capture gates for the existing fixed NOAA allocation."""
from __future__ import annotations

import shlex


def batch_gate(ready_root: str, nodes: tuple[str, ...]) -> str:
    """Hold the existing batch shell until every admitted worker is ready."""
    hosts = " ".join(shlex.quote(node) for node in nodes)
    return (
        f"ready_root={shlex.quote(ready_root)}\n"
        "for ((attempt=0;attempt<240;attempt++)); do\n"
        "  pending=0\n"
        f"  for host in {hosts}; do\n"
        '    marker="$ready_root/$SLURM_JOB_ID/$host"\n'
        '    if [[ ! -r "$marker" ]] || [[ $(<"$marker") != "$SLURM_JOB_ID" ]]; then pending=1; break; fi\n'
        "  done\n"
        "  if ((pending==0)); then break; fi\n"
        "  sleep .5\n"
        "done\n"
        "((pending==0)) || exit 70\n"
    )


def fixed_driver(source: str, ready_root: str, nodes: tuple[str, ...]) -> str:
    """Preserve the historical rank argv and add readiness to its batch wrapper."""
    placement = "NODES = tuple(f'white-lion-node{node}' for node in range(4, 8))"
    prefix = r"('#!/usr/bin/bash\nset -eu\nexec ' + shlex.join(step)"
    if source.count(placement) != 1 or source.count(prefix) != 1 or len(nodes) != 4 or len(set(nodes)) != 4:
        raise ValueError("the fixed NOAA driver or placement does not match the reviewed form")
    gate = "#!/usr/bin/bash\nset -eu\n" + batch_gate(ready_root, nodes) + "exec "
    return source.replace(placement, f"NODES = {nodes!r}").replace(prefix, f"({gate!r} + shlex.join(step)")
