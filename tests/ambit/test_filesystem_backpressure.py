"""Hold a real pipe full while the ring-consumer thread waits for writer space."""
from pathlib import Path
import subprocess
import shutil

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS = r"""
#define _POSIX_C_SOURCE 200809L
#include "src/ambit/sensors/collector_async_output_v01.h"
#include <assert.h>
#include <stdio.h>
#include <sys/wait.h>

static volatile sig_atomic_t stop;
static void terminate(int sig) { (void)sig; stop = 1; }
static ssize_t sink(void *fd, const void *buf, size_t n) {
    return write(*(int *)fd, buf, n > 3 ? 3 : n);
}
int main(int argc, char **argv) {
    int p[2], sync[2], status, mode = argc == 2 ? atoi(argv[1]) : -1;
    char data[4096] = {0}, out[8], token;
    size_t preload = 0;
    struct ambit_async_output_v01 q;
    struct sigaction action = {0};
    action.sa_handler = terminate;
    assert(sigaction(SIGTERM, &action, NULL) == 0);
    assert(signal(SIGPIPE, SIG_IGN) != SIG_ERR);
    assert(pipe(p) == 0 && pipe(sync) == 0);
    assert(fcntl(p[1], F_SETFL, O_NONBLOCK) == 0);
    ssize_t n;
    while ((n = write(p[1], data, sizeof(data))) > 0) preload += (size_t)n;
    while (write(p[1], data, 1) == 1) ++preload;
    assert(errno == EAGAIN && preload);
    pid_t pid = fork();
    assert(pid >= 0);
    if (!pid) {
        close(p[1]); close(sync[1]);
        assert(read(sync[0], &token, 1) == 1);
        struct timespec delay = {0, 90000000};
        assert(nanosleep(&delay,NULL)==0);
        if (mode == 2) {
            assert(kill(getppid(), SIGTERM) == 0);
            /* Keep the reader connected until the collector closes on timeout. */
            assert(read(sync[0], &token, 1) == 0);
        } else if (mode == 0) {
            while (preload) {
                n = read(p[0], data, preload > sizeof(data) ? sizeof(data) : preload);
                assert(n > 0); preload -= (size_t)n;
            }
            size_t i = 0;
            while (i < sizeof(out)) { n = read(p[0], out+i, sizeof(out)-i); assert(n>0); i+=(size_t)n; }
            assert(memcmp(out,"abcdefgh",8)==0);
        }
        close(p[0]); _exit(0);
    }
    close(p[0]); close(sync[0]);
    assert(ambit_async_start_v01(&q, p[1], 4, 4, 80, sink, &p[1])==0);
    q.stop_requested = &stop;
    assert(ambit_async_append_v01(&q, "abcd", 4)==0);
    assert(write(sync[1],"x",1)==1);
    assert(ambit_async_append_v01(&q, "efgh", 4)==(mode==0 ? 0 : -1));
    assert(ambit_async_finish_v01(&q)==0);
    assert(q.pressure_waits==1 && q.overflow_failures==0);
    assert(q.write_failed==(mode!=0) && q.shutdown_timeouts==(mode==2));
    assert(q.accepted_bytes==(mode==0 ? 8U : 4U));
    assert(q.bytes_written==(mode==0 ? 8U : 0U));
    close(sync[1]); close(p[1]);
    assert(waitpid(pid,&status,0)==pid && WIFEXITED(status) && WEXITSTATUS(status)==0);
    ambit_async_destroy_v01(&q);
    return 0;
}
"""

@pytest.fixture(scope="module")
def executable(tmp_path_factory):
    cc = shutil.which("cc")
    if not cc:
        pytest.skip("C compiler required")
    root = tmp_path_factory.mktemp("writer-pressure")
    src = root / "witness.c"
    src.write_text(HARNESS)
    exe = root / "witness"
    subprocess.run([cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-pedantic",
                    "-pthread", "-I", str(ROOT), str(src), "-o", str(exe)], check=True)
    return exe


@pytest.mark.parametrize("mode", [0, 1, 2], ids=["delayed-reader-short-writes", "broken-pipe", "stop-while-full"])
def test_blocked_admission_preserves_bytes_or_reports_storage_failure(executable, mode):
    subprocess.run([executable, str(mode)], check=True, timeout=4)
