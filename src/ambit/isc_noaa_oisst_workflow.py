"""Compute a regional daily NOAA OISST v2.1 anomaly by two input routes."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import socket
import stat
import time
from collections.abc import Mapping
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit
from urllib.request import urlopen

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray


ARCHIVE = "https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/v2.1/access/avhrr"
REGION = {"south": 30.125, "north": 59.875, "west": 310.125, "east": 334.875}
SCHEMA = "ambit.noaa-oisst-pilot/v1"
ABS_TOLERANCE_C = 1e-9


def days_between(first: date, last: date) -> tuple[date, ...]:
    if last < first:
        raise ValueError("last date precedes first date")
    return tuple(first + timedelta(days=offset) for offset in range((last - first).days + 1))


def input_name(day: date) -> str:
    return f"oisst-avhrr-v02r01.{day:%Y%m%d}.nc"


def source_url(day: date) -> str:
    return f"{ARCHIVE}/{day:%Y%m}/{input_name(day)}"


def process_witness() -> dict[str, str | int] | None:
    """Record a workload-side identity to corroborate against native evidence."""
    if not hasattr(time, "CLOCK_BOOTTIME"):
        return None
    try:
        boot_id = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        stat = Path("/proc/self/stat").read_text().rpartition(")")[2].split()
        start_ticks = int(stat[19])
        return {
            "host": socket.gethostname(),
            "boot_id": boot_id,
            "pid": os.getpid(),
            "start_ticks": start_ticks,
            "clock_ticks_per_second": int(os.sysconf("SC_CLK_TCK")),
            "observed_boottime_ns": time.clock_gettime_ns(time.CLOCK_BOOTTIME),
        }
    except (OSError, ValueError, IndexError):
        return None


def download(day: date) -> bytes:
    url = source_url(day)
    with urlopen(url, timeout=30) as response:
        final = urlsplit(response.url)
        expected = urlsplit(url)
        if (response.status != 200 or final.scheme != "https" or
                final.netloc != expected.netloc or final.path != expected.path):
            raise ValueError(f"unexpected NOAA response for {day}: {response.status}, {response.url}")
        payload = response.read()
    if not payload:
        raise ValueError(f"empty NOAA response for {day}")
    return payload


def read_grid(payload: bytes, day: date) -> tuple[NDArray[np.float64], np.ma.MaskedArray]:
    import numpy as np
    from netCDF4 import Dataset, num2date

    with Dataset(input_name(day), mode="r", memory=payload) as dataset:
        time = dataset.variables["time"]
        if time.shape != (1,):
            raise ValueError(f"expected one time coordinate for {day}")
        timestamp = num2date(time[0], time.units, calendar=getattr(time, "calendar", "standard"))
        if (timestamp.year, timestamp.month, timestamp.day) != (day.year, day.month, day.day):
            raise ValueError(f"time coordinate differs from requested date {day}")
        latitude = np.asarray(dataset.variables["lat"][:], dtype=float)
        longitude = np.asarray(dataset.variables["lon"][:], dtype=float)
        selected_lat = (latitude >= REGION["south"]) & (latitude <= REGION["north"])
        selected_lon = (longitude >= REGION["west"]) & (longitude <= REGION["east"])
        if (not np.array_equal(latitude[selected_lat], np.arange(REGION["south"], REGION["north"] + 0.25, 0.25)) or
                not np.array_equal(longitude[selected_lon], np.arange(REGION["west"], REGION["east"] + 0.25, 0.25))):
            raise ValueError(f"incomplete or unexpected coordinate grid for {day}")
        variable = dataset.variables["anom"]
        if (variable.dimensions != ("time", "zlev", "lat", "lon") or variable.shape[:2] != (1, 1) or
                float(dataset.variables["zlev"][0]) != 0 or variable.units not in {"Celsius", "degrees_C", "degree_Celsius", "degrees_Celsius"}):
            raise ValueError(f"unexpected surface anomaly variable for {day}")
        grid = np.ma.masked_invalid(variable[0, 0, selected_lat, selected_lon])
    return latitude[selected_lat], grid


def summarize(latitudes: NDArray[np.float64], grid: np.ma.MaskedArray) -> tuple[int, float]:
    import numpy as np

    valid = ~np.ma.getmaskarray(grid)
    weights = np.broadcast_to(np.cos(np.deg2rad(latitudes))[:, None], grid.shape)[valid]
    if not weights.size:
        raise ValueError("regional anomaly has no valid ocean cells")
    return int(weights.size), float(np.average(grid.data[valid].astype(float), weights=weights))


def reference_summary(latitudes: NDArray[np.float64], grid: np.ma.MaskedArray) -> tuple[int, float]:
    numerators: list[float] = []
    denominators: list[float] = []
    count = 0
    if len(latitudes) != len(grid):
        raise ValueError("grid row count differs from its latitude axis")
    for latitude, row in zip(latitudes, grid):
        values = row.compressed()
        weight = math.cos(math.radians(float(latitude)))
        numerators.append(math.fsum(map(float, values)) * weight)
        denominators.append(len(values) * weight)
        count += len(values)
    if not count:
        raise ValueError("regional anomaly has no valid ocean cells")
    return count, math.fsum(numerators) / math.fsum(denominators)


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def write_json(path: Path, value: dict) -> None:
    payload = json.dumps(value, allow_nan=False, indent=2, sort_keys=True) + "\n"
    with path.open("x", encoding="utf-8") as stream:
        stream.write(payload)


def read_manifest(path: Path) -> list[tuple[date, str]]:
    value = json.loads(path.read_bytes())
    if value["schema"] != SCHEMA or value["region"] != REGION:
        raise ValueError("unexpected NOAA manifest schema or region")
    entries = [(date.fromisoformat(item["date"]), item["sha256"]) for item in value["inputs"]]
    dates = tuple(day for day, _ in entries)
    if not dates or dates != days_between(dates[0], dates[-1]):
        raise ValueError("manifest must specify consecutive unique dates")
    if any(not re.fullmatch(r"[0-9a-f]{64}", pin) for _, pin in entries):
        raise ValueError("invalid input SHA-256 in manifest")
    return entries


def freeze(directory: Path, days: tuple[date, ...]) -> None:
    if not days or days != days_between(days[0], days[-1]):
        raise ValueError("freeze requires consecutive unique dates")
    directory.mkdir()
    identities = []
    results = []
    for day in days:
        payload = download(day)
        count, mean = reference_summary(*read_grid(payload, day))
        identities.append({"date": day.isoformat(), "sha256": digest(payload)})
        results.append({"date": day.isoformat(), "valid_cells": count, "mean_anomaly_c": mean})
    manifest = directory / "manifest.json"
    write_json(manifest, {"schema": SCHEMA, "region": REGION, "inputs": identities})
    write_json(directory / "reference.json", {
        "manifest_sha256": digest(manifest.read_bytes()), "days": results,
    })


def require_digest(payload: bytes, expected: str, day: date) -> None:
    if digest(payload) != expected:
        raise ValueError(f"wrong SHA-256 for NOAA input {day}")


def stage(manifest: Path, directory: Path) -> tuple[date, ...]:
    fetched = []
    for day, expected in read_manifest(manifest):
        target = directory / input_name(day)
        if target.exists():
            if target.is_symlink() or not target.is_file():
                raise ValueError(f"staged input must be a regular file: {target}")
            require_digest(target.read_bytes(), expected, day)
            continue
        payload = download(day)
        require_digest(payload, expected, day)
        with target.open("xb") as stream:
            stream.write(payload)
        fetched.append(day)
    return tuple(fetched)


def worker(manifest: Path, directory: Path, route: str, rank: int, ranks: int, *, staged: Path | None = None,
           shared: Path | None = None, sources: Mapping[str, str] | None = None,
           measure_inputs: bool = False, fallback_missing_staged: bool = False) -> None:
    """Read declared sources, with an opt-in archive fallback on a staged open returning ENOENT."""
    began = process_witness()
    entries = read_manifest(manifest)
    if not 0 <= rank < ranks <= len(entries):
        raise ValueError("invalid worker topology or too few dates for every rank")
    if route == "mixed":
        available = {"archive", *(('staged',) if staged else ()), *(('project',) if shared else ())}
        if sources is None or set(sources) != {day.isoformat() for day, _ in entries} or set(sources.values()) - available:
            raise ValueError("mixed route requires one available source for every input")
    elif (route not in {"direct", "staged"} or (route == "staged") != (staged is not None)
          or sources is not None or (shared is not None and staged is not None)):
        raise ValueError("invalid input directories or selection for the fixed route")
    results = []
    input_object_bytes = {}
    input_sources = {}
    for day, expected in entries[rank::ranks]:
        if sources is None:
            source = 'staged' if staged else 'project' if shared else 'archive'
        else:
            source = sources[day.isoformat()]
        folder = {'staged': staged, 'project': shared, 'archive': None}[source]
        target = folder / input_name(day) if folder is not None else None
        if target is not None and target.is_symlink():
            raise ValueError(f"NOAA input must be a regular file: {target}")
        if target is None or (sources is None and source == 'project' and not target.exists()):
            payload = download(day)
            source = "archive"
        elif fallback_missing_staged and source == "staged":
            try:
                descriptor = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            except FileNotFoundError:
                payload = download(day)
                source = "archive"
            else:
                with os.fdopen(descriptor, "rb") as stream:
                    if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                        raise ValueError(f"NOAA input must be a regular file: {target}")
                    payload = stream.read()
        else:
            if not target.is_file():
                raise ValueError(f"missing or invalid NOAA input {target}")
            payload = target.read_bytes()
        require_digest(payload, expected, day)
        if measure_inputs:
            input_object_bytes[day.isoformat()] = len(payload)
            input_sources[day.isoformat()] = source
        count, mean = summarize(*read_grid(payload, day))
        results.append({"date": day.isoformat(), "sha256": expected, "valid_cells": count, "mean_anomaly_c": mean})
    receipt = {
        "rank": rank, "ranks": ranks, "route": route,
        "host": os.environ.get("SLURMD_NODENAME", socket.gethostname()),
        "job_id": os.environ.get("SLURM_JOB_ID"), "step_id": os.environ.get("SLURM_STEP_ID"),
        "process_begin": began, "process_end": process_witness(),
        "days": results,
    }
    if measure_inputs:
        receipt["input_object_bytes"] = input_object_bytes
        receipt["input_sources"] = input_sources
    write_json(directory / f"worker-{rank}.json", receipt)


def validate(manifest: Path, reference: Path, directory: Path, route: str, ranks: int,
             *, expected_hosts: int | None = None, expected_job: str | None = None) -> dict:
    entries = read_manifest(manifest)
    reference_data = json.loads(reference.read_bytes())
    if reference_data["manifest_sha256"] != digest(manifest.read_bytes()):
        raise ValueError("scientific reference belongs to another input manifest")
    if {path.name for path in directory.glob("worker-*.json")} != {f"worker-{rank}.json" for rank in range(ranks)}:
        raise ValueError("missing or unexpected worker receipts")
    if [record["date"] for record in reference_data["days"]] != [day.isoformat() for day, _ in entries]:
        raise ValueError("scientific reference does not cover the manifest")
    truth = {record["date"]: record for record in reference_data["days"]}
    results = []
    hosts = set()
    steps = set()
    for rank in range(ranks):
        receipt = json.loads((directory / f"worker-{rank}.json").read_bytes())
        if (receipt["rank"], receipt["ranks"], receipt["route"]) != (rank, ranks, route):
            raise ValueError("worker receipt disagrees with expected route or topology")
        hosts.add(receipt["host"])
        steps.add((receipt["job_id"], receipt["step_id"]))
        expected_inputs = [(day.isoformat(), pin) for day, pin in entries[rank::ranks]]
        if [(item["date"], item["sha256"]) for item in receipt["days"]] != expected_inputs:
            raise ValueError("worker date coverage or input identity is wrong")
        for item in receipt["days"]:
            expected = truth[item["date"]]
            if (item["valid_cells"] != expected["valid_cells"] or not math.isclose(
                item["mean_anomaly_c"], expected["mean_anomaly_c"], rel_tol=0, abs_tol=ABS_TOLERANCE_C,
            )):
                raise ValueError(f"incorrect scientific result for {item['date']}")
            results.append({**item, "rank": rank, "host": receipt["host"]})
    if expected_hosts is not None and (len(hosts) != expected_hosts or len(steps) != 1 or
                                       any(not job or not step for job, step in steps)):
        raise ValueError("workers did not report the expected Slurm step and node coverage")
    if expected_job is not None and (not expected_job.isdecimal() or
                                     {job for job, _ in steps} != {expected_job}):
        raise ValueError("worker job does not agree with the submission receipt")
    return {"schema": SCHEMA, "scientific_result": "pass", "route": route,
            "hosts": sorted(hosts), "job_id": expected_job,
            "days": sorted(results, key=lambda item: item["date"])}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    freeze_command = commands.add_parser("freeze")
    freeze_command.add_argument("directory", type=Path)
    freeze_command.add_argument("first", type=date.fromisoformat)
    freeze_command.add_argument("last", type=date.fromisoformat)
    stage_command = commands.add_parser("stage")
    worker_command = commands.add_parser("worker")
    validation = commands.add_parser("validate")
    for command in (stage_command, worker_command, validation):
        command.add_argument("manifest", type=Path)
        command.add_argument("directory", type=Path)
    for command in (worker_command, validation):
        command.add_argument("route", choices=("direct", "staged"))
    worker_command.add_argument("--staged", type=Path)
    validation.add_argument("reference", type=Path)
    validation.add_argument("ranks", type=int)
    validation.add_argument("--hosts", type=int)
    validation.add_argument("--job")
    args = parser.parse_args()
    if args.action == "freeze":
        freeze(args.directory, days_between(args.first, args.last))
    elif args.action == "stage":
        began = process_witness()
        fetched = stage(args.manifest, args.directory)
        write_json(args.directory / "staging-receipt.json", {
            "host": socket.gethostname(), "archive": ARCHIVE,
            "fetched_dates": [day.isoformat() for day in fetched],
            "process_begin": began, "process_end": process_witness(),
        })
    elif args.action == "worker":
        worker(args.manifest, args.directory, args.route, int(os.environ["SLURM_PROCID"]),
               int(os.environ["SLURM_NTASKS"]), staged=args.staged)
    else:
        result = validate(args.manifest, args.reference, args.directory, args.route, args.ranks,
                          expected_hosts=args.hosts, expected_job=args.job)
        write_json(args.directory / "validation.json", result)


if __name__ == "__main__":
    main()
