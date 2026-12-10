"""Generate ten independent fixed-controller fixtures from the F2 S3 inputs."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OUT = ROOT / "temp/s3-slurm-links"
BASE = ROOT / "temp/isc-scope/contain/s2-inputs"


def replace(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise ValueError(f"source anchor changed: {old}")
    return source.replace(old, new)


def prepare(family: str, index: int) -> None:
    case = f"s3-{index:02}"
    label = f"ambit-worker-profiles-isc-{family}-scoped-{case}-f2"
    directory = OUT / f"{family}-{index:02}"
    directory.mkdir(parents=True, exist_ok=True)
    original = BASE / f"{case}-f2"
    data = json.loads((original / "s2-control-input.json").read_bytes())
    code = (original / "s2-control.py").read_text()
    assert data["sources"]["chain.py"] == code
    code = code.replace(label.replace(family, "s3"), label)
    if family == "s3c":
        code = replace(code, "scheduler_argv(case, \"child\", parent))",
                       '[arg for arg in scheduler_argv(case, "child", parent) if not arg.startswith("--dependency=")])')
        code = replace(code, "shlex.join(nested)", "shlex.join(nested[4:])")
        code = replace(code, ' or os.environ["SLURM_PROCID"] != "0"', "")
        code = replace(code, 'submit_step=os.environ["SLURM_STEP_ID"], rank=0',
                       'submit_step="batch", rank=None')
    else:
        code = replace(code, '            row["parent_state"]',
            '''            post = case / "post.sbatch"
            write(post, "#!/bin/bash\\nset -eu\\n/usr/bin/sha256sum -- " +
                  shlex.quote(str(case / "parent/final.restart")) + "\\n")
            args = [arg.replace(f"isc-{name}-child", f"isc-{name}-post").replace("/child-", "/post-")
                    for arg in scheduler_argv(case, "child", parent)]
            args[-1] = str(post)
            publish(case / "post-tool-call.json", {"call": "post-process", "argv": args})
            post_job = helpers["submit"](case, "post", args)
            publish(case / "post-tool-result.json", {"stdout": post_job + "\\n"})
            row["post"] = post_job
            row["post_state"] = helpers["wait_terminal"](case, post_job)
            row["parent_state"]''')
    compile(code, str(directory / "control.py"), "exec")
    data["sources"]["chain.py"] = code
    (directory / "control.py").write_text(code)
    (directory / "control-input.json").write_text(json.dumps(data, sort_keys=True))


def playbook() -> None:
    source = (ROOT / "deploy/ansible/isc_scope_s2_slot.yml").read_text()
    source = source.replace("{{ slot.split(\"-\")[0] }}", "{{ family_name }}")
    source = replace(source, '{{ family }}-scoped-{{ slot }}', '{{ family }}-scoped-s3-{{ slot[-2:] }}-f2')
    source = replace(source, "if family == \"s3\"", 'if family in ["s3b", "s3c", "s3d"]')
    source = replace(source, "^(s2b?|s3)-0[1-5](-f[12])?(-r2)?$", "^s3[bcd]-0[1-5]$")
    source = replace(source, '- ansible_play_hosts_all | sort', '- family_name == slot.split("-")[0]\n          - ansible_play_hosts_all | sort')
    source = source.replace("{{ playbook_dir }}/../..", str(ROOT))
    source = source.replace("../../review/", str(ROOT / "review") + "/")
    source = source.replace("files/slurm_observer_session", str(ROOT / "deploy/ansible/files/slurm_observer_session"))
    source = source.replace('stage-f{{ "2" if "-f2" in slot else "" }}', "stage-f2")
    source = replace(source, "{src: '{{ sources }}/isc_scope_s2_live.py', name: live.py}",
                     "{src: '" + str(HERE / "slot_site.py") + "', name: live.py}\n        - {src: '{{ sources }}/isc_scope_s2_live.py', name: isc_scope_s2_live.py}")
    source = replace(source, "{{ local }}/s2-inputs/{{ slot }}/{{ item.src }}", str(OUT) + "/{{ slot }}/{{ item.name }}")
    source = source.replace("'returned-tool-result.json'", "'returned-tool-result.json','post-tool-call.json','post-tool-result.json'")
    start = "    - ansible.builtin.command:\n        argv: [/usr/bin/python3.10, -I, -S, -B, '{{ work }}/live.py']"
    source = replace(source, start, """    - name: Verify idle hook and frozen predecessor on every worker before submission
      ansible.builtin.command:
        argv: [/usr/bin/python3.10, -I, -S, -B, '{{ work }}/live.py', --check]
      when: inventory_hostname != 'white-lion-login'
""" + start)
    (OUT / "slot.yml").write_text(source)
    diagnostic_play = source[source.index("- name: Run one scoped"): ]
    setup = diagnostic_play.index("    - ansible.builtin.command:")
    check = diagnostic_play.index("    - name: Verify idle hook")
    (OUT / "diagnostic-resume.yml").write_text(diagnostic_play[:setup] + diagnostic_play[check:])


if __name__ == "__main__":
    release = json.loads((HERE.parents[1] / "stage_f2/release.json").read_bytes())
    for leaf, pin in release["launchers_sha256"].items():
        assert hashlib.sha256((ROOT / "src/ambit" / leaf).read_bytes()).hexdigest() == pin
    for group in ("s3b", "s3c"):
        for n in range(1, 6):
            prepare(group, n)
    prepare("s3d", 1)
    playbook()
