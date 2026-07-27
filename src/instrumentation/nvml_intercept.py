"""NVML interception wrapper — monkey-patches pynvml to log all GPU API calls.

Usage: Set as container entrypoint wrapper:
    python nvml_intercept.py -- python user_script.py

Environment variables:
    GPU_LOG: Path to output JSONL log file (default: /tmp/gpu_access.jsonl)
    SLURM_JOB_GPUS: Comma-separated GPU indices allocated by SLURM

Log format (JSONL):
    {"ts_ns": int, "pid": int, "ppid": int, "function": str,
     "device_index": int|null, "in_allocation": bool|null, "result": str}
"""

from __future__ import annotations

import functools
import json
import os
import sys
import time

LOG_PATH = os.environ.get("GPU_LOG", "/tmp/gpu_access.jsonl")
SLURM_ALLOCATED = set(
    g.strip()
    for g in os.environ.get("SLURM_JOB_GPUS", "").split(",")
    if g.strip()
)

# Functions to intercept — covers device enumeration, property queries,
# memory inspection, and process visibility (the cross-job attack surface).
INTERCEPTED_FUNCTIONS = [
    "nvmlDeviceGetCount",
    "nvmlDeviceGetHandleByIndex",
    "nvmlDeviceGetMemoryInfo",
    "nvmlDeviceGetComputeRunningProcesses",
    "nvmlDeviceGetUtilizationRates",
    "nvmlDeviceGetCudaComputeCapability",
    "nvmlDeviceGetName",
    "nvmlDeviceGetIndex",
    "nvmlDeviceGetPciInfo",
]


def _get_device_index(pynvml_module, handle):
    """Extract device index from an NVML handle."""
    try:
        return pynvml_module.nvmlDeviceGetIndex(handle)
    except Exception:
        return None


def _log_call(func_name, device_index, result_summary):
    """Append a log entry to the GPU access log."""
    entry = {
        "ts_ns": time.time_ns(),
        "pid": os.getpid(),
        "ppid": os.getppid(),
        "function": func_name,
        "device_index": device_index,
        "in_allocation": (
            str(device_index) in SLURM_ALLOCATED
            if device_index is not None
            else None
        ),
        "result": result_summary,
    }
    try:
        with open(LOG_PATH, "a") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        pass  # Don't crash user code if logging fails


def patch_nvml(pynvml_module):
    """Monkey-patch pynvml functions to log all calls."""
    originals = {}

    for fname in INTERCEPTED_FUNCTIONS:
        if not hasattr(pynvml_module, fname):
            continue
        original = getattr(pynvml_module, fname)
        originals[fname] = original

        def make_wrapper(fn, fn_name):
            @functools.wraps(fn)
            def wrapper(*args, **kwargs):
                result = fn(*args, **kwargs)

                # Determine device index from arguments
                device_index = None
                if args:
                    if isinstance(args[0], int):
                        device_index = args[0]
                    else:
                        # Try to extract index from handle object
                        device_index = _get_device_index(pynvml_module, args[0])

                _log_call(fn_name, device_index, str(result)[:100])
                return result

            return wrapper

        setattr(pynvml_module, fname, make_wrapper(original, fname))

    return originals


def main():
    """Entry point when used as a wrapper script."""
    try:
        import pynvml
    except ImportError:
        print("ERROR: pynvml not available, running without GPU interception",
              file=sys.stderr)
        # Still run the user script
        if "--" in sys.argv:
            separator = sys.argv.index("--")
            user_argv = sys.argv[separator + 1:]
            sys.argv = user_argv
            with open(user_argv[0]) as f:
                exec(compile(f.read(), user_argv[0], "exec"))
        return

    pynvml.nvmlInit()
    patch_nvml(pynvml)

    # Run the user script
    if "--" not in sys.argv:
        print("Usage: python nvml_intercept.py -- python user_script.py",
              file=sys.stderr)
        sys.exit(1)

    separator = sys.argv.index("--")
    user_argv = sys.argv[separator + 1:]
    sys.argv = user_argv

    with open(user_argv[0]) as f:
        exec(compile(f.read(), user_argv[0], "exec"))


if __name__ == "__main__":
    main()
