"""Execute the proposed SPANK callbacks with stub Slurm items and real IPC.

The callbacks themselves are real C; this is not native Slurm qualification.
"""
import errno
import json
import shutil
import socket
import subprocess
from pathlib import Path

import pytest

from tests.ambit.test_slurm_observer_notice import endpoint


ROOT = Path(__file__).resolve().parents[2]


def build_hook_caller(tmp_path_factory, *, record=False):
    compiler = shutil.which('cc')
    if compiler is None:
        pytest.skip('C compiler is unavailable')
    root = tmp_path_factory.mktemp('observer-hook-c')
    include = root / 'slurm'
    include.mkdir()
    (include / 'slurm.h').write_text('#define SLURM_VERSION_NUMBER 0x190503\n#define SLURM_MAX_NORMAL_STEP_ID 0xfffffff0U\n')
    (include / 'spank.h').write_text('''
#include <stdint.h>
#include <sys/types.h>
#define ESPANK_SUCCESS 0
typedef void *spank_t;
typedef enum { S_JOB_ID, S_JOB_STEPID, S_TASK_ID, S_TASK_GLOBAL_ID, S_TASK_PID, S_JOB_ARGV } spank_item_t;
typedef enum { S_CTX_LOCAL, S_CTX_REMOTE, S_CTX_JOB_SCRIPT } spank_context_t;
int spank_remote(spank_t);
spank_context_t spank_context(void);
int spank_get_item(spank_t, spank_item_t, ...);
''')
    driver = root / 'driver.c'
    driver.write_text(r'''
#include <slurm/spank.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
int slurm_spank_init(spank_t, int, char **);
int slurm_spank_init_post_opt(spank_t, int, char **);
int slurm_spank_task_post_fork(spank_t, int, char **);
int slurm_spank_task_init_privileged(spank_t, int, char **);
int slurm_spank_exit(spank_t, int, char **);
int slurm_spank_job_epilog(spank_t, int, char **);
static char *task_arguments[] = { "/bin/sh", "-c", "printf native-shell-choice", NULL };
static spank_context_t context = S_CTX_REMOTE;
int spank_remote(spank_t sp) { (void)sp; return context == S_CTX_REMOTE; }
spank_context_t spank_context(void) { return context; }
int spank_get_item(spank_t sp, spank_item_t item, ...)
{
    va_list args;
    (void)sp;
    if (context == S_CTX_JOB_SCRIPT && item != S_JOB_ID)
        return -1;
    va_start(args, item);
    switch (item) {
    case S_JOB_ID: *va_arg(args, uint32_t *) = context == S_CTX_JOB_SCRIPT ? 43 : 42; break;
    case S_JOB_STEPID: *va_arg(args, uint32_t *) = 0; break;
    case S_TASK_ID: case S_TASK_GLOBAL_ID: *va_arg(args, int *) = 0; break;
    case S_TASK_PID: *va_arg(args, pid_t *) = getpid(); break;
    case S_JOB_ARGV:
        *va_arg(args, int *) = 3;
        *va_arg(args, char ***) = task_arguments;
        break;
    default: va_end(args); return -1;
    }
    va_end(args);
    return 0;
}
int main(int argc, char **argv)
{
    char configuration[512];
    char *options[2];
    int number_of_options = argc - 2;
    FILE *work;
    if (argc != 3 && argc != 4)
        return 20;
    if (strcmp(task_arguments[0], "/bin/sh") != 0 ||
        strcmp(task_arguments[2], "printf native-shell-choice") != 0)
        return 25;
    if (snprintf(configuration, sizeof(configuration), "notice-socket=%s", argv[1]) < 0)
        return 21;
    options[0] = configuration;
    options[1] = argc == 4 ? argv[3] : NULL;
    if (slurm_spank_init(NULL, number_of_options, options) != 0 ||
        slurm_spank_init_post_opt(NULL, number_of_options, options) != 0 ||
        slurm_spank_task_post_fork(NULL, number_of_options, options) != 0 ||
        slurm_spank_task_init_privileged(NULL, number_of_options, options) != 0 ||
        slurm_spank_exit(NULL, number_of_options, options) != 0 ||
        slurm_spank_job_epilog(NULL, number_of_options, options) != 0)
        return 22;
    context = S_CTX_LOCAL;
    if (slurm_spank_init_post_opt(NULL, number_of_options, options) != 0 ||
        slurm_spank_job_epilog(NULL, number_of_options, options) != 0)
        return 22;
    context = S_CTX_JOB_SCRIPT;
    if (slurm_spank_init_post_opt(NULL, number_of_options, options) != 0 ||
        slurm_spank_job_epilog(NULL, number_of_options, options) != 0)
        return 22;
    if (strcmp(task_arguments[0], "/bin/sh") != 0 ||
        strcmp(task_arguments[2], "printf native-shell-choice") != 0)
        return 26; /* Observation must not rewrite application argv. */
    work = fopen(argv[2], "wx");
    if (work == NULL)
        return 23;
    if (fputs("actual-work-result\n", work) < 0 || fclose(work) != 0)
        return 24;
    return 0;
}
''')
    source = ROOT / 'src/ambit/slurm_spank'
    transport = source / 'observer_notice_v01.c'
    if record:
        transport = root / 'recording_transport.c'
        transport.write_text('''
#include <stdio.h>
#include "observer_notice_v01.h"

enum ambit_observer_notice_result ambit_observer_notice_send(
    const char *socket_path, const void *payload, size_t length, int *diagnostic_errno)
{
    (void)socket_path;
    (void)diagnostic_errno;
    return fwrite(payload, 1, length, stdout) == length
        ? AMBIT_OBSERVER_NOTICE_LOCALLY_QUEUED : AMBIT_OBSERVER_NOTICE_DROPPED_OR_UNCERTAIN;
}
''')
    output = root / 'caller'
    result = subprocess.run([compiler, '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic',
        '-I', str(root), '-I', str(source), str(driver), str(source / 'observer_v01.c'),
        str(transport), '-o', str(output)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return output


@pytest.fixture(scope='module')
def hook_caller(tmp_path_factory):
    return build_hook_caller(tmp_path_factory)


@pytest.fixture(scope='module')
def recording_hook_caller(tmp_path_factory):
    return build_hook_caller(tmp_path_factory, record=True)


def call_hooks(hook_caller, path, work, *options):
    result = subprocess.run([str(hook_caller), path, str(work), *options], capture_output=True, timeout=3)
    assert result.returncode == 0, result.stderr
    assert work.read_bytes() == b'actual-work-result\n'
    return result.stdout


def test_real_callbacks_do_not_require_an_observer(hook_caller, endpoint, tmp_path):
    call_hooks(hook_caller, endpoint, tmp_path / 'work')


@pytest.mark.parametrize(("option", "expected"), [
    ("observed-job=42", [42, 42, 42, 42]),
    ("observed-job=43", [43]),
    ("observed-job=none", []),
    ("observed-job=+42", []),
    ("observed-job=4294967296", []),
])
def test_observed_job_filters_c_callbacks(recording_hook_caller, tmp_path, option, expected):
    lines = call_hooks(recording_hook_caller, '/unused/socket', tmp_path / 'work', option).splitlines()
    assert [json.loads(line)['job_id'] for line in lines] == expected


def test_invalid_observer_configuration_does_not_deny_native_work(hook_caller, tmp_path):
    call_hooks(hook_caller, 'relative-invalid-path', tmp_path / 'work')


def test_hook_emits_only_notices_for_the_slurm_context(recording_hook_caller, tmp_path):
    payload = call_hooks(recording_hook_caller, '/unused/socket', tmp_path / 'work')
    notices = [json.loads(line) for line in payload.splitlines()]
    assert [item['action'] for item in notices] == [
        'step-open', 'rank-fork', 'rank-entry', 'step-close', 'allocation-end']
    entry = notices[2]
    assert entry['argv_status'] == 'complete'
    assert [bytes.fromhex(item) for item in entry['argv_hex']] == [
        b'/bin/sh', b'-c', b'printf native-shell-choice']
    assert entry['task_pid'] == entry['emitter_pid']
    assert [item['job_id'] for item in notices] == [42, 42, 42, 42, 43]
    epilog = notices[-1]
    assert epilog['step_id'] is None
    assert epilog['task_pid'] is None
    assert epilog['argv_status'] == 'not-requested'
    assert [item['notice_sequence'] for item in notices] == [1, 2, 3, 4, 5]


@pytest.mark.environment_dependent
def test_saturated_observer_does_not_deny_any_callback(hook_caller, endpoint, tmp_path):
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
        receiver.bind(endpoint)
        receiver.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as filler:
            filler.setblocking(False)
            for _ in range(10000):
                try:
                    filler.sendto(b'x', endpoint)
                except OSError as error:
                    if error.errno not in {errno.EAGAIN, errno.EWOULDBLOCK, errno.ENOBUFS}:
                        raise
                    break
            else:
                pytest.fail('queue-full stimulus not established')
        call_hooks(hook_caller, endpoint, tmp_path / 'work')
