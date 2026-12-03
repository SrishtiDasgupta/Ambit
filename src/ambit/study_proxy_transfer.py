"""Bounds on distinct proxy connections carrying positive payloads."""
from __future__ import annotations

CONNECT = "network-connect/events.raw"
TRANSFER = "network-transfer/events.raw"


def connection_key(operation: dict) -> tuple:
    return tuple(operation[name] for name in ("network_namespace_inode", "socket_cookie", "connection_record"))


def connection_bounds(connects: dict | None, joined: dict | None, *, connect_complete: bool,
                      transfer_complete: bool, transfer_withheld: bool = False,
                      connect_withheld: bool = False) -> dict:
    """Count matched, authenticated occurrences within one bound worker lifetime."""
    if (connect_complete and not connects) or (connect_withheld and connects):
        raise ValueError("connect coverage contradicts the admitted inventory")
    if (transfer_complete and not joined) or (transfer_withheld and joined):
        raise ValueError("transfer coverage contradicts the admitted observations")

    scope = ("unit", "process", "start", "end")
    matched = bool(connects and joined and all(connects[key] == joined[key] for key in scope)
                   and connects["source_sha256"].get(CONNECT)
                   and connects["source_sha256"][CONNECT] == joined["source_sha256"].get(CONNECT)
                   and joined["source_sha256"].get(TRANSFER))
    inventory = {connection_key(op): op for op in connects["peer_operations"]} if connects else {}
    positive = {}
    if matched:
        for op in joined["peer_operations"]:
            key = connection_key(op)
            if key not in inventory or op["peer_port"] != inventory[key]["peer_port"]:
                if connect_complete:
                    raise ValueError("transfer join names a connection outside the complete inventory")
                continue
            records = [r for r in op["transfer_records"] if r["bytes"] > 0
                       and r["direction"] in {"send", "receive"}]
            if records:
                positive.setdefault(key, {}).update((r["record"], r) for r in records)
    lower = len(positive)
    strict_transfer = bool(transfer_complete and matched and
                           inventory.keys() == {connection_key(op) for op in joined["peer_operations"]})
    if not connect_complete:
        upper, reason = None, "connect inventory incomplete or unavailable"
    elif strict_transfer:
        upper, reason = lower, "complete connect and transfer scopes"
    else:
        upper = len(inventory)
        reason = ("no eligible connections" if upper == 0 else
                  "every eligible connection has a positive transfer witness" if lower == upper else
                  "some eligible connections lack a positive transfer witness and transfer coverage is incomplete")
    exact = lower == upper
    pins = dict(connects["source_sha256"]) if connects else {}
    if matched:
        pins[TRANSFER] = joined["source_sha256"][TRANSFER]
    return dict(status="resolved" if exact else "unresolved", lower=lower, upper=upper,
                value=lower if exact else None, reason=reason, subtotal=lower,
                source_coverage=dict(connect="withheld" if connect_withheld else "complete" if connect_complete
                                     else "partial" if connects else "unavailable",
                                     transfer="withheld" if transfer_withheld else "complete" if transfer_complete and matched
                                     else "partial" if matched else "unavailable"),
                process=connects["process"] if connects else None,
                window=[connects["start"], connects["end"]] if connects else None,
                stream_sha256=pins,
                connection_inventory=[inventory[key] for key in sorted(inventory)],
                operations=[dict(inventory[key], transfer_records=[positive[key][i] for i in sorted(positive[key])])
                            for key in sorted(positive)])


def aggregate_bounds(answers: dict[str, dict]) -> dict:
    lower = sum(row["lower"] for row in answers.values())
    upper = sum(row["upper"] for row in answers.values()) if all(
        row["upper"] is not None for row in answers.values()) else None
    return dict(lower=lower, upper=upper, value=lower if lower == upper else None,
                exact_ranks=sorted(unit for unit, row in answers.items() if row["value"] is not None),
                source_coverage={
                    channel: {status: sorted(unit for unit, row in answers.items()
                                             if row["source_coverage"][channel] == status)
                              for status in ("complete", "partial", "withheld", "unavailable")}
                    for channel in ("connect", "transfer")})
