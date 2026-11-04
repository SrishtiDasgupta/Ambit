from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src/ambit/slurm_spank/distributed_launch_v01.c"
BUILD = ROOT / "scripts/prepare_distributed_slurm_launch_spank_v01.sh"


def test_plugin_uses_only_fixed_configuration_and_scheduler_items() -> None:
    source = SOURCE.read_text(encoding="utf-8")
    assert "slurm_spank_task_post_fork" in source
    assert "slurm_spank_task_init_privileged" in source
    assert "slurm_spank_task_init" in source
    assert "S_JOB_ID" in source
    assert "S_JOB_STEPID" in source
    assert "S_TASK_ID" in source
    assert "S_TASK_PID" in source
    assert "CLOCK_MONOTONIC" in source
    assert '"--callback-monotonic-ns"' in source
    assert "coordination-root=" in source
    assert "helper=" in source
    assert "daemon=" in source
    assert "getenv(" not in source
    assert "spank_getenv(" not in source
    assert "system(" not in source
    assert "task_authorized" in source
    assert "probe_admission" in source
    assert 'arguments[1] = "probe-admission"' in source
    assert "ADMISSION_PROBE_INACTIVE" in source
    assert "if (!admission_active)" in source
    assert 'invoke_helper(sp, "post-fork-coordinate", 0)' in source
    assert 'invoke_supervisor_lifecycle(sp, "supervisor-systemd-start")' in source
    assert 'sp, "supervisor-systemd-finalize")' in source
    assert "slurm_spank_exit" in source
    assert "Preserve workload outcome" in source
    assert "The required privileged pre-exec gate will deny" in source


def test_python_gate_uses_filesystem_events_not_periodic_sleep() -> None:
    helper = (ROOT / "src/ambit/production_distributed_slurm_hook_helper.py").read_text(
        encoding="utf-8"
    )
    lifecycle = (
        ROOT / "src/ambit/production_distributed_node_service_systemd_linux.py"
    ).read_text(encoding="utf-8")
    assert "wait_for_production_path_event" in helper
    assert "wait_for_production_path_event" in lifecycle
    assert "time.sleep" not in helper
    assert "sleeper(0.05)" not in lifecycle


def test_privileged_task_gate_uses_its_own_process_identity() -> None:
    source = SOURCE.read_text(encoding="utf-8")
    assert "task_pid = getpid();" in source
    assert 'invoke_helper(sp, "authorize", 1)' in source
    assert 'invoke_helper(sp, "post-fork-coordinate", 0)' in source


def test_build_is_strict_reproducible_and_requires_native_slurm_headers() -> None:
    script = BUILD.read_text(encoding="utf-8")
    assert "-std=c11 -O2 -Wall -Wextra -Werror -pedantic" in script
    assert "-fPIC -shared" in script
    assert "--build-id=none" in script
    assert "cmp -s" in script
    assert "production_distributed_slurm_hook_zipapp" in script
    assert "helper_sha256=" in script
    assert "distributed_launch_v03.c" in script
    assert "ambit-distributed-launch-spank-v03.so" in script
    assert "ambit-slurm-launch-hook-v03.pyz" in script
    assert "native_launch_sha256=" in script
    assert "daemon_sha256=" not in script
    assert "/usr/include" in script
    assert "slurm/spank.h" in script
    assert "slurm/slurm.h" in script
    assert "slurm_header_sha256=" in script


def test_plugin_compiles_with_the_declared_spank_abi(tmp_path: Path) -> None:
    compiler = shutil.which("cc")
    if compiler is None:
        pytest.skip("C compiler is unavailable")
    include = tmp_path / "include/slurm"
    include.mkdir(parents=True)
    (include / "spank.h").write_text(
        """
#ifndef TEST_SPANK_H
#define TEST_SPANK_H
#include <stdint.h>
#include <sys/types.h>
#define SLURM_VERSION_NUMBER 0x190503
#define ESPANK_SUCCESS 0
#define ESPANK_JOB_FAILURE 3009
typedef void *spank_t;
typedef int spank_err_t;
typedef enum { S_JOB_ID, S_JOB_STEPID, S_TASK_ID, S_TASK_PID } spank_item_t;
int spank_remote(spank_t);
spank_err_t spank_get_item(spank_t, spank_item_t, ...);
void slurm_spank_log(const char *, ...);
#endif
""".lstrip(),
        encoding="utf-8",
    )
    result = subprocess.run(
        [
            compiler, "-std=c11", "-Wall", "-Wextra", "-Werror",
            "-pedantic", "-fsyntax-only", "-I", str(tmp_path / "include"),
            str(SOURCE),
        ],
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_native_v03_plugin_registers_explicit_selector_and_rank_ids(
    tmp_path: Path,
) -> None:
    source = ROOT / "src/ambit/slurm_spank/distributed_launch_v03.c"
    text = source.read_text(encoding="utf-8")
    assert "S_TASK_GLOBAL_ID" in text
    assert "S_JOB_ARGV" in text
    assert '"--job-argv"' in text
    assert '"ambit-run-id"' in text
    assert '"ambit-attempt"' in text
    assert "spank_option_register" in text
    assert "slurm_spank_init_post_opt" in text
    assert "reset_selector_state();" in text
    assert "SLURM_MAX_NORMAL_STEP_ID" in text
    assert "classify_workload_step" in text
    post_options = text.split("int slurm_spank_init_post_opt", 1)[1]
    assert post_options.index("classify_workload_step") < post_options.index(
        "probe_measurement"
    )
    assert '"--run-id"' in text
    assert '"--attempt-ordinal"' in text
    assert "token" not in text.lower()
    assert '"native-register"' in text
    assert '"native-authorize"' in text
    assert '"native-released"' in text
    assert '"native-finalize-job"' in text
    assert "event-socket=" in text
    assert "coordination-root=" not in text
    assert "static int task_authorized" not in text
    assert "slurm_spank_task_init_privileged" in text
    privileged = text.split("int slurm_spank_task_init_privileged", 1)[1]
    assert privileged.index('"native-authorize"') < privileged.index('"native-released"')
    assert "int slurm_spank_task_init(" not in text
    assert "exact native rank launch was not authorized" in text
    assert "slurm_spank_job_epilog" in text
    assert "spank_option_getopt" in text
    job_epilog = text.split("int slurm_spank_job_epilog", 1)[1]
    assert "invoke_job_finalize" in job_epilog
    assert "return ESPANK_SUCCESS" in job_epilog
    compiler = shutil.which("cc")
    if compiler is None:
        pytest.skip("C compiler is unavailable")
    include = tmp_path / "include/slurm"
    include.mkdir(parents=True)
    (include / "slurm.h").write_text(
        "#define SLURM_MAX_NORMAL_STEP_ID 0xfffffff0U\n",
        encoding="utf-8",
    )
    (include / "spank.h").write_text(
        """
#ifndef TEST_SPANK_H
#define TEST_SPANK_H
#include <stdint.h>
#include <sys/types.h>
#define SLURM_VERSION_NUMBER 0x190503
#define ESPANK_SUCCESS 0
#define ESPANK_JOB_FAILURE 3009
typedef void *spank_t;
typedef int spank_err_t;
typedef enum { S_JOB_ID, S_JOB_STEPID, S_JOB_ARGV, S_TASK_ID, S_TASK_GLOBAL_ID, S_TASK_PID } spank_item_t;
typedef int (*spank_opt_cb_f)(int, const char *, int);
struct spank_option { char *name; char *arginfo; char *usage; int has_arg; int val; spank_opt_cb_f cb; };
int spank_remote(spank_t);
spank_err_t spank_get_item(spank_t, spank_item_t, ...);
spank_err_t spank_option_register(spank_t, struct spank_option *);
spank_err_t spank_option_getopt(spank_t, struct spank_option *, char **);
void slurm_spank_log(const char *, ...);
#endif
""".lstrip(),
        encoding="utf-8",
    )
    result = subprocess.run(
        [
            compiler, "-std=c11", "-Wall", "-Wextra", "-Werror",
            "-pedantic", "-fsyntax-only", "-I", str(tmp_path / "include"),
            str(source),
        ],
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr
