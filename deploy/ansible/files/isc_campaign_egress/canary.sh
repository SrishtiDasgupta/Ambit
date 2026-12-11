#!/bin/bash
set -euo pipefail

probe() {
    local phase=$1 code proxy=http://127.0.0.1:18381 site=www.ncei.noaa.gov
    printf '%s host=%s job=%s uid=%s\n' "$phase" "$(hostname)" "$SLURM_JOB_ID" "$(id -u)"
    getent ahostsv4 "$site" | head -1
    /usr/bin/scontrol ping
    if /usr/bin/curl -4 --silent --show-error --noproxy '*' --connect-timeout 4 --max-time 8 \
        --output /dev/null "https://$site/"; then
        printf 'direct IPv4 HTTPS unexpectedly succeeded\n' >&2
        return 65
    fi
    printf 'direct IPv4 HTTPS rejected\n'
    code=$(/usr/bin/curl --silent --show-error --proxy "$proxy" --noproxy '' --max-time 12 \
        --output /dev/null --write-out '%{http_code}' "https://$site/")
    [[ $code == 200 ]]
    printf 'explicit proxy HTTP %s\n' "$code"
    code=$(/usr/bin/curl --silent --proxy "$proxy" --noproxy '' --max-time 8 \
        --output /dev/null --write-out '%{http_connect}' "https://$site:80/" || true)
    [[ $code == 403 ]]
    printf 'policy-denied proxy CONNECT HTTP %s\n' "$code"
    /usr/bin/python3 - <<'PY'
import errno
import socket

with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as peer:
    peer.settimeout(4)
    code = peer.connect_ex(("::1", 443))
    print("IPv6 OUTPUT rejection errno", code)
    if code not in (errno.EACCES, errno.EPERM, errno.EHOSTUNREACH):
        raise SystemExit("IPv6 local route did not demonstrate a policy rejection")
PY
}

if [[ ${1:-} == peer-mesh ]]; then
    /usr/bin/srun --nodes=4 --ntasks=4 --ntasks-per-node=1 /usr/bin/python3 -c '
import os
import socket
import time

rank = int(os.environ["SLURM_PROCID"])
peers = ("10.0.1.37", "10.0.1.158", "10.0.1.41", "10.0.1.216")
address = socket.gethostbyname(socket.gethostname())
port = 39817
assert address == peers[rank]
with socket.socket() as server:
    server.bind((address, port))
    server.listen(4)
    server.settimeout(15)
    deadline = time.monotonic() + 15
    while True:
        try:
            client = socket.create_connection((peers[(rank + 1) % 4], port), timeout=1)
            break
        except OSError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.1)
    with client:
        client.sendall(str(rank).encode())
    client, _ = server.accept()
    with client:
        assert client.recv(16) == str((rank - 1) % 4).encode()
    print(f"rank {rank} on {address} verified a cross-worker TCP exchange")
'
elif [[ ${1:-} == step ]]; then
    probe step
else
    probe batch
    /usr/bin/srun --nodes=1 --ntasks=1 /bin/bash "$1" step
fi
