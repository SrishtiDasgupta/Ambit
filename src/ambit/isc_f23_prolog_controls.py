"""Small fixed workloads for the allocation-prolog latency qualification."""
from __future__ import annotations

from pathlib import Path
import shlex


def first_operation(root: Path) -> str:
    source = root/"first-input.txt"
    source.write_text("first scientific input\n")
    witness = root/"first-operation.py"
    witness.write_text('''import json, os, socket, sys, time
from pathlib import Path
root = Path(sys.argv[1])
job = os.environ["SLURM_JOB_ID"]
before = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
fd = os.open(root/"first-input.txt", os.O_RDONLY)
os.close(fd)
after = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
payload = dict(job=job, host=socket.gethostname(), pid=os.getpid(), boottime_ns=before,
               boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
               open_return_ns=after, path=str(root/"first-input.txt"))
(root/f"body-{job}.json").write_text(json.dumps(payload) + "\\n")
''')
    return shlex.join(["/usr/bin/python3", "-I", "-B", str(witness), str(root)])


def cases(root: Path, *, arbitrary_names: bool = False) -> list:
    tag = root.name.removeprefix("isc-campaign-shell-")
    first = first_operation(root)

    def submit(name, node, script):
        job_name = "ordinary-" + name if arbitrary_names else "acq-" + tag + "-" + name
        directory = "/var/tmp" if arbitrary_names and name == "short" else str(root)
        return shlex.join(["/usr/bin/sbatch", "--parsable", "--requeue", "--nodes=1",
                           "--ntasks=1", "--mem=128M", "--time=00:03:00", f"--nodelist=white-lion-node{node}",
                           "--job-name=" + job_name, "--chdir=" + directory,
                           "--output=" + str(root/"%j.out"), "--error=" + str(root/"%j.err"),
                           "--wrap", script])

    # Distinct worker nodes for the origin and continuation isolate latency
    # from same-host observer contention during this capability check.
    child = submit("injob-child", 2, first+"; /usr/bin/sleep 3")
    variants = [
        ("short", submit("short", 1, first)),
        ("normal", submit("normal", 2, first+"; /usr/bin/sleep 8")),
        ("injob", submit("injob-parent", 3, first+"; "+child+"; /usr/bin/sleep 8")),
        ("delayed", submit("delayed", 4, first)),
    ]
    rows = []
    for name, script in variants:
        if arbitrary_names and name == "delayed":
            continue
        command = (
            "j=$(" + script + ') || exit $?; j="${j%%;*}"; '
            'case "$j" in *[!0-9]*|"") exit 65;; esac; printf "%s\\n" "$j"; '
            'while [ -n "$(squeue -h -j "$j" 2>/dev/null)" ]; do sleep 0.3; done; '
            'sacct -n -P -j "$j" -o JobIDRaw,State,ExitCode,ElapsedRaw'
        )
        rows.append((name, command, {"timeout": 150}))
    return rows


def concurrency_cases(root: Path, *, globally_limited: bool = False) -> list:
    tag = root.name.removeprefix("isc-campaign-shell-")
    first = first_operation(root)
    rows = []
    waves = [(level, node) for level in (1, 2, 3) for node in range(1, 5)] if globally_limited else [
        (level, None) for level in (1, 2, 3)]
    for level, pinned_node in waves:
        labels = []
        commands = ["set -eu"]
        for node in (pinned_node,) if pinned_node else range(1, 5):
            for member in range(1, level + 1):
                label = f"wave{level}-node{node}-{member}"
                destination = shlex.quote(str(root / (label + ".job")))
                labels.append(destination)
                argv = ["/usr/bin/sbatch", "--parsable", "--nodes=1", "--ntasks=1", "--mem=128M",
                        "--time=00:04:00", f"--nodelist=white-lion-node{node}",
                        f"--job-name=acq-{tag}-{label}", f"--chdir={root}",
                        f"--output={root}/%j.out", f"--error={root}/%j.err",
                        "--wrap", first + "; /usr/bin/sleep 8"]
                commands.append(f"{shlex.join(argv)} > {destination}")
        commands.extend(("ids=()", f"for path in {' '.join(labels)}; do",
                         '  read -r job < "$path"; job="${job%%;*}"',
                         '  case "$job" in *[!0-9]*|"") exit 65;; esac; ids+=("$job")',
                         'done', 'joined=$(IFS=,; echo "${ids[*]}")',
                         'while [ -n "$(squeue -h -j "$joined" 2>/dev/null)" ]; do sleep 0.3; done',
                         'sacct -n -P -j "$joined" -o JobIDRaw,JobName,NodeList,State,ExitCode,ElapsedRaw'))
        identifier = f"concurrency-{level}" + (f"-node{pinned_node}" if pinned_node else "")
        rows.append((identifier, "\n".join(commands), {"timeout": 210}))
    return rows
