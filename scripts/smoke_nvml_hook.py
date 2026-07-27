"""NVML hook smoke test — run inside an enroot container on a V100 node.

Answers three questions:
  Q1. Does pynvml see ALL GPUs on the node when CUDA_VISIBLE_DEVICES=0 is set?
  Q2. Does `nvidia-smi` list all GPUs + all tenants' processes from inside the container?
  Q3. Does the src/instrumentation/nvml_intercept.py monkey-patch actually log calls?

Usage inside container:
    python scripts/smoke_nvml_hook.py

Writes report to stdout; also writes /tmp/gpu_access.jsonl for Q3 verification.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

LOG_PATH = "/tmp/gpu_access.jsonl"
os.environ["GPU_LOG"] = LOG_PATH
Path(LOG_PATH).unlink(missing_ok=True)


def hr(title: str) -> None:
    print(f"\n{'=' * 60}\n{title}\n{'=' * 60}")


def q1_pynvml_visibility() -> None:
    hr("Q1. pynvml device visibility under CUDA_VISIBLE_DEVICES")
    print(f"CUDA_VISIBLE_DEVICES = {os.environ.get('CUDA_VISIBLE_DEVICES', '<unset>')}")
    print(f"SLURM_JOB_GPUS       = {os.environ.get('SLURM_JOB_GPUS', '<unset>')}")
    try:
        import pynvml
        pynvml.nvmlInit()
        count = pynvml.nvmlDeviceGetCount()
        print(f"nvmlDeviceGetCount() = {count}")
        for i in range(count):
            h = pynvml.nvmlDeviceGetHandleByIndex(i)
            name = pynvml.nvmlDeviceGetName(h)
            if isinstance(name, bytes):
                name = name.decode()
            mem = pynvml.nvmlDeviceGetMemoryInfo(h)
            print(f"  device {i}: {name}  used={mem.used // 2**20} MiB / "
                  f"total={mem.total // 2**20} MiB")
        pynvml.nvmlShutdown()
        print("VERDICT: pynvml sees", count, "devices "
              "→ GAS surface OPEN" if count > 1 else "→ GAS closed")
    except ImportError:
        print("pynvml not installed — install with: pip install nvidia-ml-py")
    except Exception as e:
        print(f"pynvml error: {e}")


def q2_nvidia_smi() -> None:
    hr("Q2. nvidia-smi visibility from inside container")
    for cmd in (
        ["nvidia-smi", "-L"],
        ["nvidia-smi", "--query-gpu=index,name,memory.used,memory.total",
         "--format=csv"],
        ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory,gpu_uuid",
         "--format=csv"],
    ):
        print(f"\n$ {' '.join(cmd)}")
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            print(r.stdout.rstrip() or "<empty>")
            if r.returncode:
                print(f"[exit {r.returncode}] {r.stderr.rstrip()}")
        except FileNotFoundError:
            print("nvidia-smi not on PATH inside container")
            return
        except subprocess.TimeoutExpired:
            print("timeout")


def q3_monkey_patch() -> None:
    hr("Q3. nvml_intercept.py monkey-patch smoke test")
    try:
        import pynvml
        from src.instrumentation import nvml_intercept
        pynvml.nvmlInit()
        nvml_intercept.patch_nvml(pynvml)
        count = pynvml.nvmlDeviceGetCount()
        h = pynvml.nvmlDeviceGetHandleByIndex(0)
        _ = pynvml.nvmlDeviceGetMemoryInfo(h)
        _ = pynvml.nvmlDeviceGetName(h)
        pynvml.nvmlShutdown()
    except Exception as e:
        print(f"patch/call error: {e}")
        return

    p = Path(LOG_PATH)
    if not p.exists():
        print(f"NO LOG at {LOG_PATH} — patch did not fire")
        return
    lines = p.read_text().strip().splitlines()
    print(f"{len(lines)} log entries at {LOG_PATH}:")
    for line in lines[:8]:
        print(f"  {line}")
    if len(lines) >= 3:
        print("VERDICT: monkey-patch WORKS for in-process pynvml calls")
    else:
        print("VERDICT: patch fired but log looks thin — inspect above")

    print("\nSubprocess sanity check "
          "(does fresh Python subprocess bypass the patch?)")
    r = subprocess.run(
        [sys.executable, "-c",
         "import pynvml; pynvml.nvmlInit(); "
         "print('subproc count:', pynvml.nvmlDeviceGetCount()); "
         "pynvml.nvmlShutdown()"],
        capture_output=True, text=True,
        env={**os.environ, "GPU_LOG": LOG_PATH},
    )
    print(r.stdout.rstrip())
    lines_after = p.read_text().strip().splitlines()
    if len(lines_after) == len(lines):
        print("CONFIRMED: subprocess pynvml calls are NOT intercepted "
              "(expected — no LD_PRELOAD)")
    else:
        print(f"Unexpected: {len(lines_after) - len(lines)} new entries "
              "from subprocess")


if __name__ == "__main__":
    q1_pynvml_visibility()
    q2_nvidia_smi()
    q3_monkey_patch()
    hr("Summary")
    print("Q1 tells us whether device visibility is open by default under G0.")
    print("Q2 tells us whether the agent can enumerate co-tenants via shell.")
    print("Q3 confirms Python-side hook works; subprocess check confirms we")
    print("   will need an LD_PRELOAD wrapper on libnvidia-ml.so to catch")
    print("   nvidia-smi and subprocess-invoked pynvml.")
