import json
from pathlib import Path
import resource
import subprocess
import sys
import tempfile

sys.path.insert(0, "/var/tmp/isc-e2b-208-tools-v06")
from isc_e2b_counters import Counters

soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
resource.setrlimit(resource.RLIMIT_NOFILE, (hard, hard))

with tempfile.TemporaryDirectory(prefix="ambit-e2b-counter-fixture-") as directory:
    path = Path(directory)
    source = path / "witness.c"
    source.write_text(r"""#define _GNU_SOURCE
#include <stdlib.h>
#include <sys/syscall.h>
#include <unistd.h>
int main(int argc, char **argv) {
    if (argc != 2) return 2;
    for (long i = 0; i < strtol(argv[1], 0, 10); ++i)
        if (syscall(SYS_getpgid, 0) < 0) return 3;
    return 0;
}
""")
    executable = path / "witness"
    subprocess.run(["cc", "-O2", "-Wall", "-Wextra", "-Werror", str(source), "-o", str(executable)], check=True)
    cgroup = Path("/sys/fs/cgroup") / path.name
    cgroup.mkdir()
    witness = Counters(path, cgroup)

    def enroll():
        (cgroup / "cgroup.procs").write_text("0")

    try:
        witness.start()
        subprocess.run([executable, "20"], preexec_fn=enroll, check=True, timeout=10)
        subprocess.run([executable, "11"], check=True, timeout=10)
        report = witness.finish()
        print(json.dumps(report, sort_keys=True))
        if report["named_syscalls"].get("getpgid") != 20:
            raise ValueError("the cgroup counter did not separate the 20 enrolled calls from 11 outside calls")
    except Exception:
        stderr = path / "perf.stderr"
        if stderr.is_file():
            print(stderr.read_text()[-4000:], file=sys.stderr)
        raise
    finally:
        witness.close()
        cgroup.rmdir()
