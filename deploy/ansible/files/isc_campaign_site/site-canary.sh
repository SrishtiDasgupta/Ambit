#!/bin/bash
set -euo pipefail
for key in HTTP_PROXY HTTPS_PROXY http_proxy https_proxy; do
    [[ ${!key} == http://127.0.0.1:18381 ]]
    printf '%s=%s\n' "$key" "${!key}"
done
exec /usr/bin/srun --nodes=1 --ntasks=1 /usr/bin/apptainer exec --contain --cleanenv \
    --env "HTTP_PROXY=$HTTP_PROXY,HTTPS_PROXY=$HTTPS_PROXY,http_proxy=$http_proxy,https_proxy=$https_proxy" \
    --bind "$1:/noaa_probe.py:ro" \
    /opt/ambit-workflow-script-qualification/qmpi-20261113-225448/workflow.sif \
    /usr/bin/python3 -c 'from datetime import date; import runpy, urllib.request; m=runpy.run_path("/noaa_probe.py"); proxy=urllib.request.getproxies()["https"]; assert proxy == "http://127.0.0.1:18381"; print("NOAA acquisition through", proxy, "bytes", len(m["download"](date(2023, 5, 3))))'
