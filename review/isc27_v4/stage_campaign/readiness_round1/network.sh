#!/bin/bash
set -euo pipefail
hostname
echo "job=${SLURM_JOB_ID:-login}"
ping_rc=0
ping -n -c1 -W3 127.0.0.1 || ping_rc=$?
echo "ping_exit=$ping_rc"
python3 udp_control.py
python3 - <<'PY'
import os, socket, struct
from pathlib import Path
ns=next(line.split()[1] for line in Path('/etc/resolv.conf').read_text().splitlines() if line.startswith('nameserver '))
ident=os.urandom(2)
q=ident+bytes.fromhex('01000001000000000000')+b'\x03www\x04ncei\x04noaa\x03gov\0\0\x01\0\x01'
with socket.socket(socket.AF_INET6 if ':' in ns else socket.AF_INET,socket.SOCK_DGRAM) as sock:
    sock.settimeout(8)
    sock.connect((ns,53)); sock.send(q); data=sock.recv(4096)
    assert data[:2]==ident and data[2]&128 and data[3]&15==0 and int.from_bytes(data[6:8],'big')>0
    print('DNS',ns,ident.hex(),int.from_bytes(data[6:8],'big'),'answers')
PY
target=oisst-avhrr-v02r01.20230503.nc
out=$(mktemp)
trap 'rm -f "$out"' EXIT
curl -fSs --max-time 60 --proxy http://127.0.0.1:18381 --noproxy '' -o "$out" -w '%{http_code} %{size_download} bytes\n' "https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/v2.1/access/avhrr/202305/$target"
echo "df6fb0be890fbf6cc71cfc8cd3a77f3b7136151cdfe1dca2e6be52f1c340a11f  $out" | sha256sum -c
