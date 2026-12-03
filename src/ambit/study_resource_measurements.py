"""Scalar projections of qualified per-trial resource windows."""
from __future__ import annotations

DNS_WINDOW = "successful-exec-to-matched-archive-connect-entry"
PROCESS_LIFETIME_WINDOW = "successful-exec-to-verified-kernel-exit"
LOGIN_OPEN_WINDOW = PROCESS_LIFETIME_WINDOW
WORKER_MARKER_WINDOW = "application-markers"
WORKER_EXIT_WINDOW = "scientific-start-to-verified-kernel-exit"
SCHEMA = "ambit.study-resource-measurements/v1"
BOUNDED_SCHEMA = "ambit.study-resource-measurements/v2"


RESOURCE_MEASURES = {
    f"login_dns_{name}": dict(resource="dns", window=DNS_WINDOW, actor="login", operation="dns",
                             outcome=outcome, count=name)
    for name, outcome in (("queries", "wire_query"), ("responses", "response"), ("failed_sends", "failed_send"))
}
for prefix, resource, window, actor in (
    ("login", "login-file-opens", LOGIN_OPEN_WINDOW, "login"),
    ("worker_marker", "worker-marker-file-opens", WORKER_MARKER_WINDOW, "worker"),
    ("worker_exit", "worker-exit-file-opens", WORKER_EXIT_WINDOW, "worker"),
):
    for outcome in ("successful", "failed"):
        RESOURCE_MEASURES[f"{prefix}_{outcome}_opens"] = dict(
            resource=resource, window=window, actor=actor, operation="openat", outcome=outcome, count=outcome)

for name, resource, outcome in (
    ("worker_exit_proxy_connects", "worker-exit-proxy-connects", "observed"),
    ("worker_exit_proxy_connects_with_transfer", "worker-exit-network", "positive_payload_observed"),
):
    RESOURCE_MEASURES[name] = dict(resource=resource, window=WORKER_EXIT_WINDOW, actor="worker",
                                   operation="proxy-connect", outcome=outcome, count="connections")

for name, resource, outcome in (
    ("worker_image_proxy_connects", "worker-image-proxy-connects", "observed"),
    ("worker_image_proxy_connects_with_transfer", "worker-image-proxy-connects-with-transfer", "positive_payload_observed"),
):
    RESOURCE_MEASURES[name] = dict(resource=resource, window=PROCESS_LIFETIME_WINDOW, actor="worker",
                                   operation="proxy-connect", outcome=outcome, count="connections")


def resource_measurements(trial: dict, footprint: dict) -> dict:
    """Use the reader's witnessed subtotal and coverage with the shared trial denominator."""
    resources = footprint.get("resources", {})
    values = {}
    for name, definition in RESOURCE_MEASURES.items():
        resource_name = definition["resource"]
        resource = resources.get(resource_name, {})
        counts = resource.get("counts", {})
        if "window" in resource and resource["window"] != definition["window"]:
            raise ValueError(f"resource window differs from the scalar definition: {name}")
        expected = resource.get("expected", ["trial"])
        covered = resource.get("covered", [])
        missing = sorted(set(expected) - set(covered))
        status = resource.get("status", "unavailable")
        subtotal = counts.get(definition["count"] + "_observed", 0)
        full = status == "complete" and not missing and definition["count"] + "_observed" in counts
        total = counts.get(definition["count"] + "_total") if full else None
        if full and total != subtotal:
            raise ValueError(f"complete resource count disagrees with its subtotal: {name}")
        reason = None if full else resource.get("reason") or (
            "assigned trial has no observed execution" if trial["state"] in {"pending", "unstarted"} else
            "required process, capture or window is incomplete" if resource else
            "no qualified capture for this workflow and window")
        trial_key = trial["id"].replace("~", "~0").replace("/", "~1")
        values[name] = dict(
            definition=dict(definition, schema=SCHEMA, unit="occurrence", denominator="assigned trial"),
            window=definition["window"], unit="occurrence", denominator=1, subtotal=subtotal, total=total,
            row_ids=sorted({row["row"] for row in resource.get("observations", []) if "row" in row}),
            coverage=dict(status=status, expected=expected, covered=covered, unavailable=missing,
                          full=full, reason=reason, gaps=resource.get("gaps", {}),
                          sources=resource.get("sources", trial["sources"])),
            observation=dict(file="history.json", pointer=f"/trials/{trial_key}/footprint/resources/{resource_name}")
            if resource else None)
        bounds = resource.get("connection_bounds")
        if bounds is not None:
            measure = values[name]
            measure["definition"]["schema"] = BOUNDED_SCHEMA
            measure.update(subtotal=bounds["lower"], total=bounds["value"],
                           bounds=[bounds["lower"], bounds["upper"]])
            measure["coverage"].update(answer_exact=bounds["value"] is not None,
                                       exact_ranks=bounds.get("exact_ranks", []),
                                       source_coverage=bounds.get("source_coverage", {}))
    return values
