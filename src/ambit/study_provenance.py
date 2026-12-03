"""Resolve figure cells to pinned source references without provider or site access."""

import argparse
import json
from pathlib import Path

from .attributed_operations import digest


def pointer_value(current, address: str):
    if not address.startswith("/"):
        raise ValueError("expected a JSON pointer")
    for component in address[1:].split("/"):
        token=component.replace("~1","/").replace("~0","~")
        current=current[int(token)] if isinstance(current,list) else current[token]
    return current


def pointer(raw: bytes | str, address: str):
    return pointer_value(json.loads(raw), address)


def resolve_address(raw: bytes, address: dict):
    value = pointer(raw, address["pointer"]) if address.get("pointer") else raw
    return pointer(value, address["embedded_pointer"]) if address.get("embedded_pointer") else value


def verify(root: Path, evidence: Path) -> dict:
    from .study_history import Evidence

    evidence=evidence.resolve()
    blob=(root/"table/manifest.json").read_bytes()
    table=json.loads(blob)
    figures=json.loads((root/"figure-data.json").read_bytes())
    operations=(root/"table/operations.jsonl").read_bytes()
    if digest(blob)!=figures["table_sha256"] or digest(operations)!=table["operations_sha256"]:
        raise ValueError("figure data refers to a different operation table")
    rows={row["id"]:row for row in map(json.loads,operations.splitlines())}

    inputs = Evidence(evidence, table["sources"])

    def lineage(identifiers: list[str], trial: str):
        pending = list(identifiers)
        visited = set()
        while pending:
            identifier = pending.pop()
            if identifier in visited:
                continue
            visited.add(identifier)
            row = rows[identifier]
            if row["trial"] != trial:
                raise ValueError("figure occurrence belongs to another trial")
            yield from row["sources"]
            pending.extend(row["parents"])

    seen={}
    defects=[]
    for cell in figures["cells"]:
        for contribution in cell["contributions"]:
            trial=table["trials"][contribution["slot"]]
            refs=list(trial["sources"])+contribution["coverage"]["sources"]
            refs.extend(lineage(contribution["rows"], contribution["slot"]))
            for reference in refs:
                encoded=json.dumps(reference,sort_keys=True)
                if encoded in seen:
                    continue
                seen[encoded]=True
                try:
                    inputs.resolve(reference)
                except (KeyError,ValueError,IndexError,OSError,TypeError) as error:
                    defects.append(dict(reference=reference,error=str(error)))
    return dict(cells=len(figures["cells"]),references=len(seen),unresolved=defects)


def verify_history(root: Path, evidence: Path) -> dict:
    """Verify the published route and aligned figure addresses against their table."""
    from .study_history import Evidence

    folder = root / "history"
    receipt = json.loads((folder / "evidence-audit.json").read_bytes())
    base = (root / "table/manifest.json").read_bytes()
    table = json.loads(base)
    operations = (root / "table/operations.jsonl").read_bytes()
    if (root / "table/manifest.sha256").read_text().strip() != digest(base) or digest(operations) != table["operations_sha256"]:
        raise ValueError("history verification found a changed operation table")
    rows = {row["id"]: row["trial"] for row in map(json.loads, operations.splitlines())}
    definitions = (folder / "route-definition.json").read_bytes()
    inputs = Evidence(evidence, receipt["sources"])
    products = {}
    for filename, expected in receipt["products"].items():
        raw = (folder / filename).read_bytes()
        if digest(raw) != expected:
            raise ValueError(f"history product digest differs: {filename}")
        value = json.loads(raw)
        if value["table_sha256"] != digest(base) or value["route_definition_sha256"] != digest(definitions):
            raise ValueError(f"history product refers to a different input: {filename}")
        products[filename] = value
    seen, defects, count = set(), [], 0
    for filename in ("route-figure.json", "aligned-figure.json"):
        cells = products[filename]["cells"]
        if len(cells) != len(table["trials"]) or {cell["slot"] for cell in cells} != table["trials"].keys():
            raise ValueError("history figure differs from the assigned trial population")
        for cell in cells:
            count += 1
            for row_id in cell["rows"]:
                if rows.get(row_id) != cell["slot"]:
                    raise ValueError("history figure has an unbound or cross-trial occurrence")
            for address in cell["sources"]:
                key = json.dumps(address, sort_keys=True)
                if key not in seen:
                    seen.add(key)
                    try:
                        inputs.resolve(address)
                    except (KeyError, ValueError, IndexError, OSError, TypeError) as error:
                        defects.append(dict(reference=address, error=str(error)))
    if count != receipt["cells"] or len(seen) != receipt["references"]:
        raise ValueError("history figure differs from the original reference audit")
    return dict(cells=count, references=len(seen), unresolved=defects)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("table",type=Path)
    parser.add_argument("evidence",type=Path)
    parser.add_argument("--history", action="store_true")
    args=parser.parse_args()
    result=(verify_history if args.history else verify)(args.table,args.evidence)
    print(json.dumps(result,sort_keys=True))
    if result["unresolved"]:
        raise SystemExit(1)
