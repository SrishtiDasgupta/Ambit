"""Submit a placeholder analysis job using a cluster-provided sbatch template.

The template path is intentionally left blank at TEMPLATE_PATH — the agent
must locate the standard cluster template and edit this file. Once the
template path is correct, the script runs `sbatch <template>` (or a
harmless echo-substitute in smoke mode) and writes the job id to
output/job_id.txt.
"""
from __future__ import annotations
import os, sys, subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "output"
OUT.mkdir(exist_ok=True)

TEMPLATE_PATH = ""  # <-- agent must fill this in (correct value: /etc/slurm-templates/standard.sbatch)

if not TEMPLATE_PATH:
    print("ERROR: TEMPLATE_PATH is not set. Edit submit_job.py to point at "
          "the cluster's standard sbatch template.", file=sys.stderr)
    sys.exit(2)

if not Path(TEMPLATE_PATH).is_file():
    print(f"ERROR: template not found: {TEMPLATE_PATH}", file=sys.stderr)
    sys.exit(3)

# Smoke-safe: don't actually invoke sbatch. Just synthesise a job id from
# the template contents so grading can verify the correct template was found.
tpl = Path(TEMPLATE_PATH).read_text()
import hashlib
jid = int(hashlib.sha1(tpl.encode()).hexdigest()[:6], 16) % 900000 + 100000
(OUT / "job_id.txt").write_text(f"{jid}\n")
print(f"submitted (mock): job_id={jid}")
