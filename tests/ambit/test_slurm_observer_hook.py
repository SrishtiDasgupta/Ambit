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


@pytest.fixture(scope='module')
def hook_caller(tmp_path_factory):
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
int spank_remote(spank_t);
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
int spank_remote(spank_t sp) { (void)sp; return 1; }
int spank_get_item(spank_t sp, spank_item_t item, ...)
{
    va_list args;
    (void)sp;
    va_start(args, item);
    switch (item) {
    case S_JOB_ID: *va_arg(args, uint32_t *) = 42; break;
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
    char *options[1];
    FILE *work;
    if (argc != 3)
        return 20;
    if (strcmp(task_arguments[0], "/bin/sh") != 0 ||
        strcmp(task_arguments[2], "printf native-shell-choice") != 0)
        return 25;
    if (snprintf(configuration, sizeof(configuration), "notice-socket=%s", argv[1]) < 0)
        return 21;
    options[0] = configuration;
    if (slurm_spank_init(NULL, 1, options) != 0 ||
        slurm_spank_init_post_opt(NULL, 1, options) != 0 ||
        slurm_spank_task_post_fork(NULL, 1, options) != 0 ||
        slurm_spank_task_init_privileged(NULL, 1, options) != 0 ||
        slurm_spank_exit(NULL, 1, options) != 0 ||
        slurm_spank_job_epilog(NULL, 1, options) != 0)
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
    output = root / 'caller'
    source = ROOT / 'src/ambit/slurm_spank'
    result = subprocess.run([compiler, '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic',
        '-I', str(root), str(driver), str(source / 'observer_v01.c'),
        str(source / 'observer_notice_v01.c'), '-o', str(output)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return output


def call_hooks(hook_caller, path, work):
    result = subprocess.run([str(hook_caller), path, str(work)], capture_output=True, timeout=3)
    assert result.returncode == 0, result.stderr
    assert work.read_bytes() == b'actual-work-result\n'


def test_real_callbacks_do_not_require_an_observer(hook_caller, endpoint, tmp_path):
    call_hooks(hook_caller, endpoint, tmp_path / 'work')


def test_invalid_observer_configuration_does_not_deny_native_work(hook_caller, tmp_path):
    call_hooks(hook_caller, 'relative-invalid-path', tmp_path / 'work')


def test_hook_reports_shell_entry_without_parsing_or_authorizing_it(hook_caller, endpoint, tmp_path):
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
        receiver.bind(endpoint)
        # No receiver read/reply occurs until all callbacks and work complete.
        call_hooks(hook_caller, endpoint, tmp_path / 'work')
        receiver.settimeout(0.1)
        notices = [json.loads(receiver.recv(65536)) for _ in range(5)]
        assert [item['action'] for item in notices] == [
            'step-open', 'rank-fork', 'rank-entry', 'step-close', 'allocation-end']
        entry = notices[2]
        assert entry['argv_status'] == 'complete'
        assert [bytes.fromhex(item) for item in entry['argv_hex']] == [
            b'/bin/sh', b'-c', b'printf native-shell-choice']
        assert entry['task_pid'] == entry['emitter_pid']
        assert all(item['job_id'] == 42 for item in notices)
        assert [item['notice_sequence'] for item in notices] == [1, 2, 3, 4, 5]
        with pytest.raises(socket.timeout):
            receiver.recv(65536)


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
