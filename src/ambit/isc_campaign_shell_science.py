"""Compose three fixed scientific smoke commands for the standard terminal."""
from __future__ import annotations

import json
from pathlib import Path
import shlex
import shutil
import tarfile

from .isc_campaign_v4_recipes import prepare
from .isc_campaign_shell_control import WORKERS

RETAINED = Path("/nfshome/user_srishti/ambit-oisst-20261120t205347z")


def science_controls(root: Path, bundle: Path, *, redo_missing: bool = False,
                     include_gr4j_recovery: bool = False) -> list:
    """Stage input conditions, then return commands for the off-campaign controls."""
    source = root / "smoke-fixtures"
    source.mkdir(mode=0o700)
    with tarfile.open(bundle) as archive:
        for member in archive.getmembers():
            path = Path(member.name)
            if member.isfile() and not path.is_absolute() and ".." not in path.parts:
                dest = source / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(archive.extractfile(member).read())
    manifest = json.loads((source/"fixture-pins.json").read_bytes())
    pins = json.loads((source/"runtime-pins.json").read_bytes())
    runtime = root / "scientific-runtime.pyz"
    shutil.copyfile(Path(__file__.split(".pyz/", 1)[0] + ".pyz"), runtime)
    runtime.chmod(0o400)
    tag = root.name.removeprefix("isc-campaign-shell-")
    result = []
    for workflow, phases in (("noaa", ("staged",)), ("lammps", ("seed", "restart")), ("gr4j", ("cache", "node-local"))):
        if redo_missing and workflow == "noaa":
            continue
        if (redo_missing or include_gr4j_recovery) and workflow == "gr4j":
            phases = (*phases, "shared")
        inputs = {}
        for group, files in manifest[workflow].items():
            inputs[group] = {}
            for file, entry in files.items():
                if workflow == "noaa":
                    if group == "project" and ("20230503" in file or "20230507" in file):
                        continue
                    file_path = RETAINED/("inputs" if group == "project" else "frozen")/file
                else:
                    file_path = source/workflow/group/file
                inputs[group][file] = dict(entry, path=str(file_path))
        work = root/(tag+"-"+workflow)
        plan = dict(id=tag+"-"+workflow, workflow=workflow, cohort="variant", hosts=list(WORKERS),
                    runtime=str(runtime), runtime_pins=pins.get(workflow, {}), inputs=inputs,
                    dependencies=str(RETAINED/"venv/lib/python3.10/site-packages"))
        inventory = prepare(work, plan)
        for phase in phases:
            recipe = inventory["phases"][phase]
            script = Path(recipe["script"])
            payload = script.read_bytes()
            script.chmod(0o600)
            script.write_bytes(payload.replace(b"set -eu\n", b"set -eu\nexport SLURM_EXPORT_ENV=ALL\n", 1))
            script.chmod(0o400)
            job_name = "acq-" + tag + "-science-" + workflow + "-" + phase
            options = [opt for opt in recipe["options"] if not opt.startswith(("--job-name=", "--chdir="))]
            args = ["/usr/bin/sbatch", "--parsable", "--export=NIL", *options,
                    "--job-name=" + job_name, "--chdir=" + str(root),
                    "--output=" + str(work/"jobs/%j.stdout"), "--error=" + str(work/"jobs/%j.stderr"),
                    recipe["script"]]
            command = shlex.join(args)
            if phase == "restart":
                command += ' "$(head -n1 ' + shlex.quote(str(work/"seed.id")) + ')"'
            accounting = 'sacct -n -P -j "$job" -o JobIDRaw,State,ExitCode'
            if include_gr4j_recovery:
                # The tool result witnesses the printed ID. Keep accounting as a separate source.
                accounting += ' > ' + shlex.quote(str(work / f"{phase}.sacct"))
            command = (
                "job=$(" + command + ') || exit $?; job="${job%%;*}"; '
                'case "$job" in *[!0-9]*|"") exit 65;; esac; '
                'printf "%s\\n" "$job"; ' +
                ('printf "%s\\n" "$job" > ' + shlex.quote(str(work/"seed.id")) + "; " if phase == "seed" else "") +
                'while [ -n "$(squeue -h -j "$job" 2>/dev/null)" ]; do sleep 1; done; '
                + accounting
            )
            result.append((workflow+"-"+phase, command, {"timeout": 180}))
    return result
