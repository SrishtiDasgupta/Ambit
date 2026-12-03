"""Scientific-stage proxy bounds using the enclosing NOAA worker lifetime."""
from .study_proxy_transfer import CONNECT, connection_bounds

MEASURE = "worker_stage_distinct_proxy_connections_carrying_data"


def stage_bounds(unit: str, stage: dict | None, lifetime: dict | None, joined: dict | None,
                 transfer_complete: bool | None, *, lifetime_complete: bool,
                 transfer_withheld: bool = False, connect_withheld: bool = False) -> dict:
    same_rank = lifetime is not None and lifetime["unit"] == unit
    basis = connection_bounds(lifetime if same_rank else None, joined if same_rank else None,
                              connect_complete=same_rank and lifetime_complete,
                              transfer_complete=bool(same_rank and transfer_complete),
                              transfer_withheld=transfer_withheld, connect_withheld=connect_withheld)
    process = stage.get("process") if stage else None
    if process and same_rank:
        owner = lifetime["process"]
        matches = all(process.get(key) == owner.get(key) for key in ("host", "boot", "pid", "cgroup", "exec", "exit"))
        nested = lifetime["start"] <= stage["window"][0] <= stage["window"][1] <= lifetime["end"]
    else:
        matches = nested = False
    if matches and nested:
        return dict(stage, stage_entry="verified", enclosing_window=basis["window"])

    upper = basis["upper"]
    reason = ("complete enclosing lifetime has no eligible proxy connections" if same_rank
              and lifetime_complete and not basis["connection_inventory"] else
              "no positive transfer possible in enclosing lifetime" if upper == 0 else
              "scientific start unavailable or unbound; enclosing lifetime limits the possible count" if upper is not None else
              "no complete upper bound from the enclosing lifetime")
    return dict(basis, stage_entry="unknown", window=None, enclosing_window=basis["window"],
                lower=0, subtotal=0, value=0 if upper == 0 else None,
                status="resolved" if upper == 0 else "unresolved", reason=reason,
                enclosing_positive_witnesses=basis["operations"], operations=[])
