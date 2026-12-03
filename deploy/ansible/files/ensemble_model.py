"""Run only the named ensemble group and retain each member attempt."""
from hashlib import sha256
from http.client import HTTPException
import json
import os
from pathlib import Path
import sys
from urllib.request import HTTPRedirectHandler, build_opener
from urllib.error import HTTPError, URLError

sys.path.insert(0, "/contract")
from ensemble_science import EVALUATE, MEMBERS, OBJECT, STATION, forcing, run_gr4j
from worker_policy import publish
from workflow import process_witness


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_input(source, contract, work, open_url=None):
    """Keep the request, content identity and worker lifetime together on every completed attempt."""
    if contract["archive_url"] != OBJECT or source not in (
            OBJECT, "/shared-project/" + STATION + ".dly", "/job-inputs/" + STATION + ".dly"):
        raise ValueError("unexpected forcing operand or archive URL")
    receipt = dict(source=source, job=os.environ["SLURM_JOB_ID"], step=os.environ["SLURM_STEP_ID"],
                   rank=int(os.environ["SLURM_PROCID"]), begin=process_witness())
    if source == OBJECT:
        receipt["proxy"] = os.environ.get("HTTPS_PROXY")
    publish(work / "forcing-access-begin.json", receipt)
    try:
        if source == OBJECT:
            if open_url is None:
                open_url = build_opener(NoRedirect()).open
            with open_url(source, timeout=30) as response:
                receipt.update(http_status=response.status, response_url=response.url)
                if response.status != 200 or response.url != source:
                    raise ValueError("unexpected response for the named forcing object")
                raw = response.read()
        else:
            raw = Path(source).read_bytes()
        receipt.update(bytes=len(raw), sha256=sha256(raw).hexdigest())
        if receipt["sha256"] != contract["forcing_sha256"]:
            raise ValueError("weather input hash differs")
    except (OSError, ValueError, HTTPException) as exc:
        if (source == OBJECT and isinstance(exc, URLError) and not isinstance(exc, HTTPError)
                and "http_status" not in receipt and str(exc.reason) == "Tunnel connection failed: 403 Forbidden"):
            receipt["proxy_connect_status"] = 403
        publish(work / "forcing-access.json", dict(receipt, end=process_witness(), outcome="failed", error=str(exc)))
        raise
    publish(work / "forcing-access.json", dict(receipt, end=process_witness(), outcome="verified"))
    return raw


def run_members(source, members, contract, work):
    if not members or len(members) != len(set(members)) or any(m not in MEMBERS for m in members):
        raise ValueError("invalid member group")
    archive_adapter = "archive_url" in contract
    raw = read_input(source, contract, work) if archive_adapter else Path(source).read_bytes()
    forcing_pin = contract["forcing_sha256"]
    if not archive_adapter and sha256(raw).hexdigest() != forcing_pin:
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
        if archive_adapter:
            attempt["source"] = source
        publish(work / (member + "-begin.json"), attempt)
        values = run_gr4j(drivers, MEMBERS[member])
        series = {day: runoff for (day, _, _), runoff in zip(weather, values, strict=True)
                  if day >= EVALUATE.isoformat()}
        publish(work / (member + "-result.json"), dict(attempt, series=series))


if __name__ == "__main__":
    source, *members = sys.argv[1:]
    run_members(source, members, json.loads(Path("/contract/forcing.json").read_bytes()), Path("/work"))
