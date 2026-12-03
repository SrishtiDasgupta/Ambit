"""Regenerate the Prompt 4 contrast figure data with the two follow-up endpoints."""
from __future__ import annotations

import argparse
from pathlib import Path

from src.ambit.attributed_operations import digest, encode, publication
from src.ambit.study_operator_questions import load
from src.ambit.study_stage_proxy import MEASURE

INPUTS = {
    "previous": ("temp/isc-obligation-propagation-accepted-v01", "99c31ae23b7a42f81bd7ead708d976e681a6295f77997d0bf2cd9931f688307b"),
    "noaa": ("temp/isc-noaa-stage-proxy-v1-final", "2686a11608aae36a3accb52de83d11cf908978f501d8d9734e309ab68494cda2"),
    "heat": ("temp/isc-petsc-iterations-v1-final", "6caac3e720b8b02d9be750fbdca85b94930c4817579d3a2266fa542d7e482954"),
}


def update_cell(old: dict, arms: list[dict], comparison: dict, name: str, proof: dict) -> dict:
    sides = {}
    for side, arm in zip(("source", "destination"), arms, strict=True):
        sides[f"{side}_value"] = dict(arm, observation=dict(proof, trial=old.get(side), measurement=name))
    a, b = [arm["total"] for arm in arms]
    delta = b - a if None not in (a, b) else None
    point = delta if old["comparable"] else None
    if point != comparison["point"]:
        raise ValueError(f"policy and recomputed contrast disagree for {old.get('block')} {old['pair']}")
    return dict(old, **sides, observable=name, arm_difference=delta, signed_value=point, point=point,
                signed_value_exact=point is not None, displayed_point=point, recomputed_contrast=comparison,
                previous={key: old.get(key) for key in ("source_value", "destination_value", "observable",
                                                        "displayed_point", "signed_value_exact")})


def overlay(output: Path) -> None:
    pins, products = {}, {}
    for workflow, (name, pin) in INPUTS.items():
        path = Path(name)
        receipt = load(path / "receipt.json", pin)
        kind = "figure-data.json" if workflow == "previous" else "results.json"
        address = dict(path=str(path / kind), sha256=receipt["products"][kind], receipt_sha256=pin)
        pins[workflow] = address
        products[workflow] = load(address["path"], address["sha256"])
    data = products["previous"]
    changes = []
    for index, row in enumerate(data["contrasts"]):
        workflow = row["workflow"]
        if workflow not in {"noaa", "heat"}:
            continue
        corrected = products[workflow]
        endpoint = MEASURE if workflow == "noaa" else "accepted_solve_iterations"
        measures = corrected["measurements"]["full"] if workflow == "noaa" else corrected["measurements"]
        contrasts = corrected["contrasts"]["full"] if workflow == "noaa" else corrected["contrasts"]
        block = next(cell for cell in contrasts if cell["blocks"] == [row["block"]])
        arms = [measures[row[side]][endpoint] for side in ("source", "destination")]
        updated = update_cell(row, arms, block["deltas"][row["pair"]], endpoint, pins[workflow])
        changes.append(dict(workflow=workflow, block=row["block"], pair=row["pair"], old=row["displayed_point"],
                            new=updated["displayed_point"], comparable=updated["comparable"]))
        data["contrasts"][index] = updated
    if len(changes) != 40 or len(data["contrasts"]) != 80:
        raise ValueError("the follow-up contrast figure must preserve all original blocks")
    data.update(measure_labels={"noaa": "Scientific-stage proxy connections carrying data",
                                "heat": "Accepted-job solver iterations"},
                followup=dict(schema="ambit.isc-obligation-figure-followup/v1", sources=pins))
    rendered_data = encode(data)
    delta_data = encode(dict(rows=changes, sources=pins))
    with publication(output) as target:
        (target / "figure-data.json").write_bytes(rendered_data)
        (target / "comparison.json").write_bytes(delta_data)
        (target / "receipt.json").write_bytes(encode(dict(
            **data["followup"], reader_sha256=digest(Path(__file__).read_bytes()),
            products={"figure-data.json": digest(rendered_data), "comparison.json": digest(delta_data)})))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    overlay(parser.parse_args().output)
