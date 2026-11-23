"""Daily GR4J simulation, GHCN forcing conversion, and independent-output checks."""

from datetime import date, timedelta
from math import acos, cos, fsum, isfinite, pi, radians, sin, tan, tanh
import struct
from typing import Iterable

STATION = "USW00014739"
OBJECT = "https://www.ncei.noaa.gov/pub/data/ghcn/daily/all/" + STATION + ".dly"
START = date(2019, 1, 1)
EVALUATE = date(2020, 1, 1)
END = date(2020, 12, 31)
LATITUDE = 42.36057
MEMBERS = {
    "m1": (257.238, 1.012, 88.235, 2.208),
    "m2": (169.017, 1.012, 88.235, 2.208),
    "m3": (257.238, -0.649, 88.235, 2.208),
    "m4": (257.238, 1.012, 88.235, 3.0),
}
ABS_TOL = 1e-9
REL_TOL = 1e-10
# airGR 1.7.6 promotes its binary32 literal B=0.9 to double before the split.
ROUTED_FRACTION = struct.unpack("!f", struct.pack("!f", 0.9))[0]


def forcing(raw: bytes) -> list[tuple[str, float, float]]:
    """Read tenths of mm/degree C and estimate daily PET in mm using Oudin."""
    values = {}
    observed_flags = {}
    for line in raw.decode("ascii").splitlines():
        if line[:11] != STATION or len(line) != 269:
            raise ValueError("invalid GHCN-Daily station row")
        year, month = int(line[11:15]), int(line[15:17])
        variable = line[17:21]
        if not START.year <= year <= END.year or variable not in ("PRCP", "TMIN", "TMAX"):
            continue
        for i in range(31):
            try:
                day = date(year, month, i + 1)
            except ValueError:
                continue
            field = line[21 + 8 * i:29 + 8 * i]
            value = int(field[:5])
            if value == -9999 or field[6] != " ":
                continue
            key = day, variable
            if key in values:
                raise ValueError(f"duplicate station observation {key}")
            values[key] = value / 10
            observed_flags[key] = field[5]  # Measurement and source flags retained in the raw snapshot.
    result = []
    lat = radians(LATITUDE)
    for offset in range((END - START).days + 1):
        day = START + timedelta(days=offset)
        try:
            rain, low, high = (values[day, v] for v in ("PRCP", "TMIN", "TMAX"))
        except KeyError as exc:
            raise ValueError(f"missing or quality-flagged forcing on {day}") from exc
        if rain < 0 or low > high:
            raise ValueError(f"inconsistent weather record on {day}")
        if observed_flags[day, "PRCP"] in {"A", "P"}:
            raise ValueError(f"accumulated or missing-presumed-zero precipitation on {day}")
        angle = 2 * pi * day.timetuple().tm_yday / 365
        declination = 0.409 * sin(angle - 1.39)
        sunset = acos(-tan(lat) * tan(declination))
        radiation = (24 * 60 / pi) * 0.0820 * (1 + 0.033 * cos(angle)) * (
            sunset * sin(lat) * sin(declination) + cos(lat) * cos(declination) * sin(sunset))
        pet = radiation / 2.45 * max(0.0, (low + high) / 2 + 5) / 100
        result.append((day.isoformat(), rain, round(pet, 9)))
    return result


def run_gr4j(weather: Iterable[tuple[float, float]], parameters: tuple[float, ...]) -> list[float]:
    """Apply the Perrin et al. GR4J recurrence with empty stores and hydrographs."""
    capacity, exchange, routing_capacity, base = parameters
    if capacity <= 0 or routing_capacity <= 0 or base < 0.5:
        raise ValueError("invalid GR4J parameters")

    def hydrograph(width: int, second: bool) -> list[float]:
        def cumulative(t: int) -> float:
            ratio = t / base
            if ratio <= 1:
                return ratio ** 2.5 * (0.5 if second else 1)
            return 1 - 0.5 * max(0, 2 - ratio) ** 2.5 if second else 1.0
        return [cumulative(i + 1) - cumulative(i) for i in range(width)]

    from math import ceil
    uh1 = hydrograph(ceil(base), False)
    uh2 = hydrograph(ceil(2 * base), True)
    production = routing = 0.0
    effective = []
    discharge = []
    for precipitation, pet in weather:
        if precipitation > pet:
            excess = precipitation - pet
            t = tanh(excess / capacity)
            fraction = production / capacity
            stored = capacity * (1 - fraction ** 2) * t / (1 + fraction * t)
            production += stored
            effective_rain = excess - stored
        else:
            t = tanh((pet - precipitation) / capacity)
            fraction = production / capacity
            production -= production * (2 - fraction) * t / (1 + (1 - fraction) * t)
            effective_rain = 0.0

        retained = production / (1 + (4 * production / (9 * capacity)) ** 4) ** 0.25
        effective.append(effective_rain + production - retained)
        production = retained
        q9 = ROUTED_FRACTION * fsum(weight * rain for weight, rain in zip(uh1, reversed(effective)))
        q1 = (1 - ROUTED_FRACTION) * fsum(weight * rain for weight, rain in zip(uh2, reversed(effective)))
        groundwater = exchange * (routing / routing_capacity) ** 3.5
        routing = max(0.0, routing + q9 + groundwater)
        retained = routing / (1 + (routing / routing_capacity) ** 4) ** 0.25
        discharge.append(routing - retained + max(0.0, q1 + groundwater))
        routing = retained
    return discharge


def average(series: dict[str, dict[str, float]]) -> dict[str, float]:
    """Compute one equally weighted value per day across the labelled members."""
    dates = next(iter(series.values())).keys()
    if not dates or any(values.keys() != dates for values in series.values()):
        raise ValueError("member dates disagree")
    return {day: fsum(member[day] for member in series.values()) / len(series) for day in dates}


def discrepancy(actual: dict, expected: dict) -> dict:
    if actual.keys() != expected.keys() or not actual:
        return dict(passed=False, reason="dates differ")
    errors = []
    for day, truth in expected.items():
        value = actual[day]
        if type(value) not in (int, float) or not isfinite(value) or value < 0:
            return dict(passed=False, reason="invalid runoff", date=day)
        error = abs(value - truth)
        errors.append((error, day, error <= ABS_TOL + REL_TOL * abs(truth)))
    worst = max(errors)
    return dict(passed=all(ok for _, _, ok in errors), max_abs_error=worst[0], worst_date=worst[1])


def check(expected: dict, rows: list[tuple[str, dict]], summary: dict) -> dict:
    actual = dict(rows)
    if len(actual) != len(rows) or actual.keys() != expected.keys():
        return dict(passed=False, reason="missing, unexpected or duplicate member")
    members = {name: discrepancy(actual[name], values) for name, values in expected.items()}
    aggregate = discrepancy(summary, average(expected))
    passed = all(row["passed"] for row in members.values()) and aggregate["passed"]
    if passed:
        aggregate["matches_members"] = discrepancy(summary, average(actual))["passed"]
        passed = aggregate["matches_members"]
    return dict(passed=passed, members=members, aggregate=aggregate)
