"""Verify site policy evidence from the fixed ordinary Slurm canaries."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import ipaddress
import json
from pathlib import Path
import re

from src.ambit.isc_campaign_proxy_evidence import access_rows


PEERS = {
    "white-lion-node1": "10.0.1.37",
    "white-lion-node2": "10.0.1.158",
    "white-lion-node3": "10.0.1.41",
    "white-lion-node4": "10.0.1.216",
}


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def verify(root: Path, active: Path, assets: Path) -> dict:
    jobs = read(root / "jobs.json")
    if jobs["peer_mesh"].get("rc") != 0:
        raise ValueError("the four-worker TCP canary did not pass")
    peer = (root / "peer-mesh.log").read_text()
    if any(f"on {address} verified a cross-worker TCP exchange" not in peer for address in PEERS.values()):
        raise ValueError("a worker TCP witness is missing")
    results = {}
    configs = set()
    for entry in jobs["worker_jobs"]:
        host = entry["item"]
        if host not in PEERS or host in results or entry["rc"]:
            raise ValueError(f"{host}: missing or failed fixed Slurm controls")
        transcript = (root / f"{host}.log").read_text()
        for phase in ("batch", "step"):
            if f"{phase} host={host} job={entry['stdout'].strip()} uid=39200065" not in transcript:
                raise ValueError(f"{host}: plain {phase} witness is missing")
        for witness in ("direct IPv4 HTTPS rejected", "explicit proxy HTTP 200", "policy-denied proxy CONNECT HTTP 403",
                        "IPv6 OUTPUT rejection errno"):
            if transcript.count(witness) != 2:
                raise ValueError(f"{host}: missing batch or step witness for {witness}")
        proxy = root / "proxy" / host
        end = read(proxy / "end.json")
        config = digest(proxy / "end-squid.conf")
        configs.add(config)
        if (not end["policy_stable"] or end["policy_sha256"] != config or digest(proxy / "begin-squid.conf") != config
                or digest(proxy / "access.log") != end["access_log"]["sha256"]):
            raise ValueError(f"{host}: Squid policy or access-log pin disagrees")
        log = access_rows((proxy / "access.log").read_bytes())["rows"]
        allowed = [r["line"] for r in log if r["listener_port"] == 18381 and r["result"] == "TCP_TUNNEL"
                   and r["http_status"] == 200 and r["target"] == "www.ncei.noaa.gov:443"]
        denied = [r["line"] for r in log if r["listener_port"] == 18381 and r["result"] == "TCP_DENIED"
                  and r["http_status"] == 403 and r["target"] == "www.ncei.noaa.gov:80"]
        if len(allowed) != 2 or len(denied) != 2:
            raise ValueError(f"{host}: expected two positive and two denied proxy requests")
        witness = read(root / f"{host}-firewall.json")
        external, ipv6 = [], []
        for record in witness["kernel_journal"]:
            message = record["MESSAGE"]
            target = re.search(r"\bDST=(\S+)", message)
            if not (target and "UID=39200065" in message and "DPT=443" in message):
                continue
            address = ipaddress.ip_address(target[1])
            if address.version == 4 and address.is_global:
                external.append(record["__CURSOR"])
            if address == ipaddress.ip_address("::1"):
                ipv6.append(record["__CURSOR"])
        if len(external) < 2 or len(ipv6) < 2:
            raise ValueError(f"{host}: independent firewall rejection witnesses are missing")
        current = (active / f"{host}.txt").read_text().splitlines()
        expected = [digest(assets / "worker.nft"), digest(assets / "ambit-campaign-egress.service"), config]
        if current[:3] != ["enabled", "active", "active"] or [line.split()[0] for line in current[3:6]] != expected:
            raise ValueError(f"{host}: installed policy readback differs")
        results[host] = dict(job=entry["stdout"].strip(), boot_id=current[-1], firewall_sha256=expected[0],
                             service_sha256=expected[1], squid_policy_sha256=config,
                             access_log_sha256=end["access_log"]["sha256"], proxy_allowed_lines=allowed,
                             proxy_denied_lines=denied, direct_ipv4_reject_cursors=external,
                             ipv6_loopback_reject_cursors=ipv6)
    if set(results) != set(PEERS) or len(configs) != 1:
        raise ValueError("the worker set or common Squid policy is incomplete")
    return dict(schema="ambit.campaign-worker-egress-policy/v1",
                frozen_utc=datetime.now(timezone.utc).isoformat(), uid=39200065,
                ordinary_worker_proxy="http://127.0.0.1:18381",
                hosts=results, peer_mesh_job=jobs["peer_mesh"]["stdout"].strip(),
                rehearsal_started=False, campaign_started=False)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("evidence", type=Path)
    cli.add_argument("active", type=Path)
    cli.add_argument("assets", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    args.output.write_text(json.dumps(verify(args.evidence, args.active, args.assets), indent=2, sort_keys=True) + "\n")
