"""Exercise the same bounded writer compiled into the delivery collectors."""
from pathlib import Path
import subprocess
import shutil

import pytest


@pytest.fixture(scope="module")
def batch_witness(tmp_path_factory):
    cc = shutil.which("cc")
    if cc is None:
        pytest.skip("C compiler unavailable")
    out = tmp_path_factory.mktemp("delivery")
    source = out / "witness.c"
    source.write_text(r'''
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "collector_delivery_batch_v01.h"
static unsigned char sink[131072];
static size_t used, calls;
static int scenario;
static ssize_t capture(void *unused, const void *data, size_t size) {
    (void)unused;
    ++calls;
    if (scenario == 1 && calls == 1) { errno = EINTR; return -1; }
    if (scenario == 2 && calls == 2) { errno = ENOSPC; return -1; }
    if (scenario == 3) return 0;
    if ((scenario == 1 || scenario == 2) && size > 3) size = 3;
    memcpy(sink + used, data, size);
    used += size;
    return (ssize_t)size;
}
int main(int argc, char **argv) {
    struct ambit_delivery_batch_v01 b = {0};
    static unsigned char full[AMBIT_DELIVERY_CAPACITY];
    (void)argc;
    scenario = atoi(argv[1]);
    if (scenario == 4) {
        assert(ambit_delivery_append(&b, full, sizeof(full), capture, NULL) == 0);
        assert(calls == 1 && used == sizeof(full) && !b.used);
        return 0;
    }
    assert(ambit_delivery_append(&b, "abcde", 5, capture, NULL) == 0);
    assert(ambit_delivery_append(&b, "fg", 2, capture, NULL) == 0 && !used);
    assert(ambit_delivery_wait(&b, 900) <= 100);
    if (!scenario) {
        struct timespec delay = {0, 101000000L};
        nanosleep(&delay, NULL);
        assert(ambit_delivery_tick(&b, capture, NULL) == 0 && used == 7);
    }
    int rc = ambit_delivery_flush(&b, capture, NULL);
    if (scenario == 2 || scenario == 3) {
        assert(rc < 0 && b.error == (scenario == 2 ? ENOSPC : EIO));
        assert(b.written == (scenario == 2 ? 3U : 0U));
        size_t prior = calls;
        assert(ambit_delivery_flush(&b, capture, NULL) < 0 && calls == prior);
        assert(ambit_delivery_append(&b, "x", 1, capture, NULL) < 0 && calls == prior);
    } else {
        assert(!rc && used == 7 && !memcmp(sink,"abcdefg",7) && b.written == 7);
        if (scenario == 1) assert(b.short_writes == 2);
    }
    return 0;
}
''')
    binary = out / "witness"
    subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic", "-I",
                    "src/ambit/sensors", str(source), "-o", str(binary)], check=True)
    return binary


@pytest.mark.parametrize("case", range(5), ids=["idle-timeout", "interrupted-short-close",
                                                "partial-then-enospc", "zero-write", "full-batch"])
def test_delivery_witness(batch_witness, case):
    subprocess.run([batch_witness, str(case)], check=True)


def test_delivery_schedule_uses_identical_profile_population_in_inverse_order():
    from src.ambit.isc_perf_micro_schedule import fixed_cells
    assert fixed_cells("p3") == [
        ("white-lion-login", "off"), ("white-lion-login", "full"), ("white-lion-login", "default"),
        ("white-lion-node4", "default"), ("white-lion-node4", "full"), ("white-lion-node4", "off")]


@pytest.mark.environment_dependent
def test_rate_driver_counts_completed_pairs_in_each_interval(tmp_path):
    import json
    cc = shutil.which("cc")
    if not cc:
        pytest.skip("C compiler unavailable")
    binary = tmp_path / "rate"
    subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
                    "src/ambit/isc_perf_delivery_rate.c", "-o", binary], check=True)
    rows = json.loads(subprocess.check_output([binary, "1000", "50"]))
    assert len(rows) == 3
    for row in rows:
        assert row["elapsed_ns"] >= 50_000_000 and row["round_trips"] > 0
    assert subprocess.run([binary, "-1", "50"]).returncode != 0


def test_snapshot_excludes_exited_and_reused_collector_pids(monkeypatch):
    from src.ambit import isc_perf_probe as probe
    monkeypatch.setattr(probe, "_start_ticks", lambda pid: {10:100, 11:None, 12:999}.get(pid))
    monkeypatch.setattr(probe, "proc_metrics", lambda pid: {"pid": pid, "start_ticks": 100})
    monkeypatch.setattr(probe, "bpf_state", lambda pids, _: dict(pids))
    bpf, metrics = probe.live_snapshot({"process":10, "success":11, "filesystem":12},
                                       {"process":100, "success":101, "filesystem":102}, "tool")
    assert bpf == {"process":10}
    assert set(metrics) == {"process"}
