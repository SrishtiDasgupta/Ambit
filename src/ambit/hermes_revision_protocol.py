"""Prospective qualification and assignment gates for the revised NOAA interface."""
from __future__ import annotations

import re


def specification(run: str, purpose: str, profile: str) -> dict:
    kinds = {"transport":("c",["lost-reply","missing","partial","diagnostic"]),
             "matched":("f",["worker-fetch","login-fetch"]), "feasible":("f",["login-fetch"]),
             "demo":("a",["agent"]), "campaign":("m",["agent"])}
    if purpose not in kinds or profile not in ("A","B","C","D"):
        raise ValueError("unknown assignment purpose or profile")
    letter, cases = kinds[purpose]
    if not re.fullmatch(r"ambit-worker-profiles-noaa-r"+letter+r"[0-9]{3}",run):
        raise ValueError("run ID outside revised assignment namespace")
    if purpose in ("transport","matched","demo") and profile!="A":
        raise ValueError("qualification requires profile A")
    if purpose=="feasible" and profile=="A":
        raise ValueError("matched controls supply the fixed profile A route")
    return dict(run_id=run,purpose=purpose,profile=profile,cases=cases)


def require_references(purpose: str, receipts: list[dict], design: dict) -> None:
    fixed={("matched","A"),*(("feasible",p) for p in "BCD")}
    required={"transport":set(),"matched":{("transport","A")},"feasible":{("matched","A")},
              "demo":fixed,"campaign":{("demo","A")}}[purpose]
    if {(r.get("purpose"),r.get("profile")) for r in receipts}!=required or len(receipts)!=len(required):
        raise ValueError("required qualification receipts missing, duplicated or unexpected")
    for r in receipts:
        if (r.get("schema")!="ambit.hermes-qualification-replay/v0.3" or r.get("passed") is not True
                or r.get("design")!=design or not r.get("checks") or not all(r["checks"].values())):
            raise ValueError("qualification result or version differs from the frozen design")
