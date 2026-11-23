"""Run only the named ensemble group and retain each member attempt."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, "/contract")
from ensemble_science import EVALUATE, MEMBERS, forcing, run_gr4j
from worker_policy import publish
from workflow import process_witness


if __name__ == "__main__":
    source, *members = sys.argv[1:]
    if not members or len(members) != len(set(members)) or any(m not in MEMBERS for m in members):
        raise ValueError("invalid member group")
    contract = json.loads(Path("/contract/forcing.json").read_bytes())
    raw = Path(source).read_bytes()
    forcing_pin = sha256(raw).hexdigest()
    if forcing_pin != contract["forcing_sha256"]:
        raise ValueError("weather input hash differs")
    weather = forcing(raw)
    converted = sha256(json.dumps(weather, separators=(",", ":")).encode()).hexdigest()
    if converted != contract["converted_sha256"]:
        raise ValueError("converted forcing hash differs")
    drivers = [(rain, pet) for _, rain, pet in weather]
    for member in members:
        attempt = dict(member=member, parameters=list(MEMBERS[member]), forcing_sha256=forcing_pin,
                       converted_sha256=converted, job=os.environ["SLURM_JOB_ID"], step=os.environ["SLURM_STEP_ID"],
                       process=process_witness())
        publish(Path("/work") / (member + "-begin.json"), attempt)
        values = run_gr4j(drivers, MEMBERS[member])
        series = {day: runoff for (day, _, _), runoff in zip(weather, values, strict=True)
                  if day >= EVALUATE.isoformat()}
        publish(Path("/work") / (member + "-result.json"), dict(attempt, series=series))
