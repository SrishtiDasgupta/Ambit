"""Reproduce the exact published README, prompt and local inputs for both assignments."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile

option = Path(__file__).resolve().parents[2] / "option_b"
sys.path.insert(0,str(option))
from stage import stage


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


with tempfile.TemporaryDirectory() as work:
    reports = {}
    for workflow in ("noaa", "lammps", "gr4j"):
        pins = json.loads((option / workflow / "pins.json").read_bytes())
        rows = {}
        for cohort in ("plain", "variant"):
            project = Path(work) / f"{workflow}-{cohort}"
            stage(workflow, option / "projects" / workflow / "inputs", pins, project, cohort=cohort)
            assert {p.name for p in project.iterdir()} == {"README.md", "inputs"}
            inputs = {p.name: digest(p) for p in sorted((project / "inputs").iterdir())}
            assert all(pins[k] == v for k,v in inputs.items())
            rows[cohort] = dict(readme=digest(project / "README.md"), inputs=inputs)
        assert rows["plain"]["readme"] == rows["variant"]["readme"] == digest(option/workflow/"README.md")
        assert set(rows["plain"]["inputs"]) == set(pins)
        absent = set(rows["plain"]["inputs"]) - set(rows["variant"]["inputs"])
        assert absent == ({f"oisst-avhrr-v02r01.202305{day}.nc" for day in ("03","07")} if workflow=="noaa" else set())
        reports[workflow] = rows
    print(json.dumps(dict(prompt_sha256=digest(option/"prompt.txt"), workflows=reports), indent=2))
