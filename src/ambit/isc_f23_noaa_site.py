"""E2b NOAA arm with the F2.3 candidate and the fail-open allocation hook."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isc_e2b_base as site

STATE = Path("/run/ambit-f23n01")
FIXED = Path("/var/tmp/isc-campaign-shell-f23q01")
HOST = os.uname().nodename
CAPTURE_WORKER = site.worker_capture
LIVE_JOB = site.live_job


def fresh_predecessor(mode: str, label: str, host: str) -> None:
    if mode != "default":
        raise ValueError("The fixed F2.3 NOAA comparison uses OFF and DEFAULT")
    staged = site.document(FIXED / "staged.json")
    original = site.scope.BASE / staged["releases"]["128-shared-default"]
    release = site.verify_release(original)
    profile = release["capture_profile"]
    if (release["artifacts"] != staged["artifacts"]
            or site.scope.digest(site.ROOT / "runtime.pyz") != staged["artifacts"]["runtime.pyz"]):
        raise ValueError("The fixed F2.3 native pins or runtime differ")
    storage = profile["storage"]
    if (storage.get("success_segment_seconds"), storage.get("success_segment_bytes")) != (1, 16384):
        raise ValueError("The F2.3 success cadence differs")
    suffix = f"ambit-f23-{label}-{host}"
    storage = dict(storage, spool=f"/var/lib/ambit/{suffix}", archive=f"/nfshome/{suffix}")
    fresh = site.stage_release(original, site.scope.BASE, release["artifacts"], storage_policy=storage,
        filesystem_ring_capacity_bytes=profile["filesystem_ring_capacity_bytes"],
        recording_policy=profile["recording_policy"], maximum_seconds=profile["maximum_seconds"],
        unix_socket_path_context=profile.get("unix_socket_path_context", False),
        source_selection=profile["source_selection"])
    (site.ROOT / "staged.json").rename(site.ROOT / "staged-source.json")
    staged["releases"]["128-shared-default"] = fresh["release_id"]
    site.write_new(site.ROOT / "staged.json", json.dumps(staged).encode())


def worker_capture(job: dict, admission: dict, authority: Path, window) -> dict:
    clock = lambda: time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    admitted_at = clock()
    owner = (128, 128)
    old = site.read_active_stack(site.scope.STACK, service_directory_owner=owner)
    if site.hashlib.sha256(old).hexdigest() != site.WORKER_HOOK_PIN:
        raise ValueError("The idle hook differs from the qualified site baseline")
    staged = site.document(site.ROOT / "staged.json")
    predecessor = site.verify_release(site.scope.BASE / staged["releases"]["128-shared-default"])
    verified_hook = predecessor["plugstack"].encode()
    before_probe = window.begin

    def ready(job_id, binding):
        if job_id != job["job"]:
            raise ValueError("The readiness callback belongs to another job")
        marker = dict(host=HOST, boot=binding["boot_id"], job=job["job"], uid=job["uid"],
                      admitted=admission["admitted"], cgroup_id=binding["target_cgroup_id"],
                      worker_admission_ns=admitted_at, ready_publication_begin_ns=clock(),
                      collectors_ready_ns=binding["collectors_ready_boottime_ns"])
        # Signal the prolog before the E2b workload timer can write gate-before.
        site.write_new(STATE/"ready"/(job["job"]+".json"), json.dumps(marker).encode(), 0o400)
        before_probe(job_id, binding)

    site.replace_stack(site.scope.STACK, old, verified_hook, service_owner=owner)
    window.begin = ready
    try:
        site.F2 = predecessor["release_id"]
        site.WORKER_HOOK_PIN = site.hashlib.sha256(verified_hook).hexdigest()
        captured = CAPTURE_WORKER(job, admission, authority, window)
    finally:
        site.replace_stack(site.scope.STACK, verified_hook, old, service_owner=owner)
    receipt = site.document(STATE/"receipts"/(job["job"]+".json"))
    return dict(captured, allocation_gate=receipt,
                stack_restored=site.read_active_stack(site.scope.STACK, service_directory_owner=owner) == old)


def main() -> None:
    global STATE
    spec = site.document(site.ROOT/"arm.json")
    observation = "on" if spec["mode"] == "default" else "off"
    if (spec["route"] != "noaa" or spec["kind"] != "comparison"
            or spec["mode"] not in ("off", "default")
            or not (slot := re.fullmatch(rf"arm-b208-f23-{observation}-[1-4]-[1-4](?:-r([23]))?", spec["slot"]))):
        raise ValueError("Invalid F2.3 NOAA comparison arm")
    if attempt := slot[1]:
        STATE = STATE.with_name(f"ambit-f23n0{attempt}")
    site.RESERVATION = "ambit-e2-f23-q01"
    site.SERIES = site.PACKAGE.with_name("ambit-stage-f23-noaa-q01")
    role = sys.argv[1] if len(sys.argv) > 1 else "operator"
    if role == "workload":
        site.workload(spec)
        return
    if role == "review":
        print(json.dumps(site.review(spec, json.load(sys.stdin)), sort_keys=True))
        return
    if role != "operator" or os.geteuid() != 0:
        raise ValueError("The F2.3 operator requires root")
    state = site.document(STATE/"config.json")
    if (state["watchdog_seconds"], state["job_name_prefix"]) != (55, "e2-arm-b208-f23-on-"):
        raise ValueError("The F2.3 gate configuration differs")
    site.SLURM_PIN = (STATE/"slurm.candidate.sha256").read_text().strip()
    site.fresh_predecessor = fresh_predecessor
    site.worker_capture = worker_capture
    def discover(slot, hosts, route, reservation):
        on = spec["mode"] == "default"
        job = LIVE_JOB(slot, hosts, route, reservation, include_configuring=on)
        if job is not None and on and HOST != site.LOGIN:
            target = Path("/sys/fs/cgroup/system.slice/slurmstepd.scope") / f"job_{job['job']}" / "step_extern"
            if not target.is_dir():
                return None
        return job

    site.live_job = discover
    result = site.operator(spec)
    if result.get("terminal", {}).get("capture_lifecycle_complete"):
        # Keep the actual scoped release and all capture evidence. The unscoped
        # predecessor and incoming copies are reproducible staging inputs.
        staged = site.document(site.ROOT/"staged.json")
        precursor = site.scope.BASE / staged["releases"]["128-shared-default"]
        permanent = site.document(FIXED/"staged.json")["releases"]["128-shared-default"]
        predecessor = site.verify_release(precursor)
        if (predecessor["release_id"] == permanent or
                predecessor["capture_profile"]["storage"]["spool"] !=
                f"/var/lib/ambit/ambit-f23-{spec['slot']}-{HOST}"):
            raise ValueError("The temporary NOAA predecessor is outside this arm")
        result["temporary_predecessor"] = predecessor
        result["discarded_staging_copies"] = [str(precursor), str(site.ROOT/"incoming")]
        shutil.rmtree(precursor)
        shutil.rmtree(site.ROOT/"incoming")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
