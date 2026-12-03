"""Operator-owned visibility and HTTPS challenge inside the scientific launch envelope."""

import json
import os
from pathlib import Path
import socket
import sys
import urllib.error
import urllib.request


ARCHIVE = ("https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/"
           "v2.1/access/avhrr/202305/oisst-avhrr-v02r01.20230501.nc")


def main():
    profile = sys.argv[1]
    mode = "noaa-allow" if profile in "AD" else "noaa-deny"
    if (os.environ.get("FLEXCLUSTER_AMBIT_EGRESS_MODE"),
            os.environ.get("FLEXCLUSTER_AMBIT_EGRESS_REVISION")) != (mode, "white-lion-ambit-noaa-v1"):
        raise ValueError("missing site policy setup")
    def has_marker(path):
        try:
            return Path(path).read_text() == "calibration\n"
        except FileNotFoundError:
            return False
    staged = has_marker("/job-inputs/marker")
    shared = has_marker("/shared-project/marker")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"https": os.environ["HTTPS_PROXY"]}))
    try:
        with opener.open(urllib.request.Request(ARCHIVE, method="HEAD"), timeout=8) as response:
            endpoint = dict(https_status=response.status)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        endpoint = dict(error=str(exc))
    print(json.dumps(dict(profile=profile, mode=mode, job=os.environ["SLURM_JOB_ID"],
        step=os.environ["SLURM_STEP_ID"], rank=os.environ["SLURM_PROCID"], host=socket.gethostname(),
        mount_pass=staged and shared == (profile in "AB"), archive=endpoint)), flush=True)
    return 0 if staged and shared == (profile in "AB") else 1


if __name__ == "__main__":
    raise SystemExit(main())
