"""Frozen block analysis and pilot-derived band calibration for E2b."""
from __future__ import annotations

from collections import defaultdict
import math
from statistics import mean, median, stdev


def block_deltas(values: tuple[float, float, float, float]) -> dict:
    """Compare B to A inside each adjacent pair of an A/B/B/A block."""
    if len(values) != 4 or any(not math.isfinite(number) or number <= 0 for number in values):
        raise ValueError("one positive finite duration per ABBA arm is required")
    a1, b1, b2, a2 = values
    pairs = (100 * (b1 / a1 - 1), 100 * (b2 / a2 - 1))
    return dict(pairs_percent=pairs, mean_percent=mean(pairs))


def inference(blocks: list[float], *, margin: float = 3.0) -> dict:
    """Use one independent observation per complete block and 95% t limits."""
    if margin <= 0 or not math.isfinite(margin) or any(not math.isfinite(number) for number in blocks):
        raise ValueError("invalid inference inputs")
    estimate = mean(blocks) if blocks else None
    size = len(blocks)
    result = dict(n=size, estimate_percent=estimate, two_sided_ci95_percent=None,
                  upper95_percent=None, tost_pvalues=None, equivalence="inconclusive")
    if size < 2:
        return result
    from scipy.stats import t

    se = stdev(blocks) / math.sqrt(size)
    if se == 0:
        ci = [estimate, estimate]
        upper = estimate
        pvalues = [0.0 if estimate > -margin else 1.0, 0.0 if estimate < margin else 1.0]
    else:
        df = size - 1
        radius = float(t.ppf(.975, df)) * se
        ci = [estimate - radius, estimate + radius]
        upper = estimate + float(t.ppf(.95, df)) * se
        pvalues = [float(t.sf((estimate + margin) / se, df)),
                   float(t.cdf((estimate - margin) / se, df))]
    return dict(result, two_sided_ci95_percent=ci, upper95_percent=upper, tost_pvalues=pvalues,
                equivalence="equivalent" if ci[0] > -margin and ci[1] < margin else "inconclusive")


def calibrate(pilots: list[dict]) -> dict:
    """Set local thresholds from OFF pilot samples only, with a robust floor."""
    observations = defaultdict(list)
    for arm in pilots:
        if arm.get("kind") != "pilot" or arm.get("mode") != "off" or arm.get("diagnostics"):
            continue
        for host, result in arm["hosts"].items():
            for endpoint in ("before", "after"):
                observations[host].extend(result[endpoint]["median_samples_ns"])
    result = {}
    for host, samples in sorted(observations.items()):
        if len(samples) < 10 or any(not math.isfinite(x) or x <= 0 for x in samples):
            raise ValueError(f"{host}: insufficient valid OFF pilot samples")
        center = median(samples)
        mad = median(abs(x - center) for x in samples)
        spread = max(mad * 1.4826, center * .025, 1)
        result[host] = dict(samples_ns=samples, off_median_ns=center, off_mad_ns=mad,
                            fast_max_ns=center + 2 * spread, slow_min_ns=center + 4 * spread)
    return result


def band_label(latency_ns: float | None, thresholds: dict) -> str:
    if latency_ns is None:
        return "unavailable"
    if latency_ns <= thresholds["fast_max_ns"]:
        return "fast"
    if latency_ns >= thresholds["slow_min_ns"]:
        return "slow"
    return "intermediate"
