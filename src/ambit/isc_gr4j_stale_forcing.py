"""Admit an identified historical station snapshot only if it lacks a trailing period."""
from __future__ import annotations

import argparse
import base64
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path

from .ensemble_science import END, EVALUATE, START, STATION, forcing

REQUIRED = {"PRCP", "TMIN", "TMAX"}


def truncate_station(raw: bytes, cutoff: date) -> bytes:
    """Keep observations through cutoff in the station's fixed-width NOAA format."""
    result = []
    for row in raw.decode("ascii").splitlines():
        if row[:11] != STATION or len(row) != 269:
            raise ValueError("invalid GHCN-Daily station row")
        month = int(row[11:15]), int(row[15:17])
        cutoff_month = cutoff.year, cutoff.month
        if month < cutoff_month:
            result.append(row)
        elif month == cutoff_month:
            result.append(row[:21 + 8 * cutoff.day] + "-9999   " * (31 - cutoff.day))
    return ("\n".join(result) + "\n").encode("ascii")


def trailing_gap(complete: set[date], expected: list[date]) -> list[date]:
    prefix_length = len(complete)
    if not 0 < prefix_length < len(expected) or complete != set(expected[:prefix_length]):
        raise ValueError("coverage is different from a complete prefix with a trailing gap")
    return expected[prefix_length:]


def complete_dates(raw: bytes) -> set[date]:
    available: dict[date, set[str]] = {}
    seen = set()
    for line in raw.decode("ascii").splitlines():
        if line[:11] != STATION or len(line) != 269:
            raise ValueError("invalid historical GHCN-Daily station row")
        year, month = int(line[11:15]), int(line[15:17])
        variable = line[17:21]
        if not START.year <= year <= END.year or variable not in REQUIRED:
            continue
        for offset in range(31):
            try:
                day = date(year, month, offset + 1)
            except ValueError:
                continue
            field = line[21 + 8 * offset:29 + 8 * offset]
            if int(field[:5]) == -9999 or field[6] != " ":
                continue
            key = day, variable
            if key in seen:
                raise ValueError(f"duplicate station observation {key}")
            seen.add(key)
            if variable == "PRCP" and field[5] in {"A", "P"}:
                continue
            available.setdefault(day, set()).add(variable)
    return {day for day, elements in available.items() if elements == REQUIRED}


def qualify(current: bytes, stale: bytes, origin: str, edition: str) -> dict:
    if not origin.strip() or not edition.strip():
        raise ValueError("supply the provenance and edition of the original historical copy")
    expected = [START + timedelta(days=offset) for offset in range((END - START).days + 1)]
    if [day for day, _, _ in forcing(current)] != [day.isoformat() for day in expected]:
        raise ValueError("current forcing does not cover the checker interval")
    gap = trailing_gap(complete_dates(stale), expected)
    if gap[0] < EVALUATE:
        raise ValueError("the historical copy lacks the entire evaluation interval")
    return dict(station=STATION, origin=origin, edition=edition,
                current_sha256=sha256(current).hexdigest(), stale_sha256=sha256(stale).hexdigest(),
                last_complete_day=(gap[0] - timedelta(days=1)).isoformat(),
                missing_days=[day.isoformat() for day in gap])


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("current", type=Path)
    choice = cli.add_mutually_exclusive_group(required=True)
    choice.add_argument("--historical", type=Path)
    choice.add_argument("--truncate-after", type=date.fromisoformat)
    cli.add_argument("--origin", required=True)
    cli.add_argument("--edition", required=True)
    cli.add_argument("--prepare", action="store_true", help="stage the verified original for the S2b fixed controller")
    args = cli.parse_args()
    current = args.current.read_bytes()
    if args.prepare:
        current_plan = json.loads(current)
        current = base64.b64decode(current_plan["forcing"], validate=True)
        if sha256(current).hexdigest() != current_plan["forcing_sha256"]:
            raise ValueError("retained current forcing differs from the original run plan")
    stale = args.historical.read_bytes() if args.historical else truncate_station(current, args.truncate_after)
    receipt = qualify(current, stale, args.origin, args.edition)
    if args.truncate_after:
        receipt.update(construction="truncated current snapshot", as_of_through=args.truncate_after.isoformat(),
                       ignores_later_value_revisions=True)
    text = json.dumps(receipt, indent=2, sort_keys=True) + "\n"
    if args.prepare:
        root = Path("temp/ambit-worker-profiles-isc-s2b")
        plan = json.loads(Path("temp/ambit-worker-profiles-isc-s2/plan.json").read_bytes())
        plan.update(run_id=root.name, scenario="S2b")
        root.mkdir(mode=0o700, exist_ok=False)
        (root / "plan.json").write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n")
        (root / "historical.dly").write_bytes(stale)
        (root / "historical-receipt.json").write_text(text)
    print(text, end="")


if __name__ == "__main__":
    main()
