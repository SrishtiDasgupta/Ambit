#!/usr/bin/python3
from pathlib import Path
import ipaddress
import socket
import subprocess

host = "api.blablador.fz-juelich.de"
families = {4: set(), 6: set()}
for *_, peer in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM):
    address = ipaddress.ip_address(peer[0])
    families[address.version].add(str(address))
if not any(families.values()):
    raise SystemExit("Model API resolution returned no address")
exists = subprocess.run(["/usr/sbin/nft", "list", "table", "inet", "ambit_campaign_q4"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
commands = [] if exists else [Path("/etc/ambit-campaign-login-q4.nft").read_text()]
for version, addresses in families.items():
    commands.append(f"flush set inet ambit_campaign_q4 model_api_v{version}")
    if addresses:
        commands.append(f"add element inet ambit_campaign_q4 model_api_v{version} {{ {', '.join(sorted(addresses))} }}")
subprocess.run(["/usr/sbin/nft", "-f", "-"], input="\n".join(commands) + "\n", text=True, check=True)
