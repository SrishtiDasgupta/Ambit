"""Generate isolated E1 and three-job qualification harnesses for the pinned candidate."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORK = ROOT / "temp/isc-f21"
CONTAIN = ROOT / "temp/isc-scope/contain"
ANSIBLE = ROOT / "deploy/ansible"
E1 = "ambit-worker-profiles-isc-e1-scoped-f21"
CHAIN = "isc-transit-f21"


def prepare(kind: str) -> None:
    e1 = kind == "e1"
    name = E1 if e1 else CHAIN
    out = WORK / kind
    out.mkdir(exist_ok=True)
    (out / "qualification").mkdir(exist_ok=True)
    site = (HERE.parent / "stage_h/s3_slurm_links/slot_site.py").read_text()
    worker = site[site.index("    from isc_scope_e1_live import BASE"):site.index("else:\n    raise ValueError")]
    worker = worker.replace("s2.worker(host)", "live.compute(root)" if e1 else "live.operator()")
    caller = "live.login(root)" if e1 else "live.operator()"
    site = f"""import fcntl, hashlib, json, os, sys
from pathlib import Path
root = Path(__file__).resolve().parent
if root != Path('/var/tmp/{name}') or os.geteuid() != 0:
    raise ValueError('unexpected qualification workspace')
sys.path[:0] = [str(root / 'runtime.pyz'), str(root)]
from isc_scope_e1_live import digest
import {'isc_scope_e1_live' if e1 else 'control'} as live
if digest(root / 'runtime.pyz') != {json.loads((WORK/'pins.json').read_text())['runtime.pyz']!r}:
    raise ValueError('runtime pin differs')
if os.uname().nodename == 'white-lion-login':
    with Path('/run/isc-hermes-login-burst.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = {caller}
else:
""" + worker + "print(json.dumps(result, sort_keys=True))\n"
    (out / "site.py").write_text(site)
    template = "isc_scope_e1_live" if e1 else "isc_transitive_qualification"
    play = (ANSIBLE / (template + ".yml")).read_text()
    play = play.replace("{{ playbook_dir }}/../..", str(ROOT))
    play = play.replace("files/slurm_observer_session_v01.py", str(ANSIBLE / "files/slurm_observer_session_v01.py"))
    play = play.replace("../../review/isc27_v4", str(HERE.parent))
    play = play.replace("      loop:\n", "      loop:\n        - {src: '" + str(out / "site.py") + "', name: site.py}\n", 1)
    if e1:
        previous = "ambit-worker-profiles-isc-e1-scoped-01"
        operator = (ROOT / "src/ambit/isc_scope_e1_live.py").read_text()
        (out / "live.py").write_text(operator.replace(previous, E1))
        control = (CONTAIN / "e1-control.py").read_text().replace(previous, E1)
        (out / "control.py").write_text(control)
        pins = json.loads((WORK / "pins.json").read_bytes())
        pins["control.py"] = hashlib.sha256(control.encode()).hexdigest()
        (out / "pins.json").write_text(json.dumps(pins))
        play = play.replace(previous, E1).replace("{{ sources }}/isc_scope_e1_live.py", str(out/"live.py"))
        play = play.replace("name: live.py", "name: isc_scope_e1_live.py")
        play = play.replace("{{ smoke }}/runtime-contain.pyz", str(WORK/"runtime.pyz"))
        play = play.replace("{{ local }}/e1-input-pins.json", str(out/"pins.json"))
        play = play.replace("{{ local }}/e1-control.py", str(out/"control.py"))
        play = play.replace("dest: '{{ local }}/e1-", "dest: '" + str(out) + "/e1-")
    else:
        control = (ROOT / "src/ambit/isc_transitive_qualification.py").read_text()
        control = control.replace('        if role in {"first", "second"}:', '        if role == "outside":\n            body = "sleep 15\\nprintf \'unbound job ran\\\\n\'\\n"\n        if role in {"first", "second"}:')
        (out / "control.py").write_text(control)
        play = play.replace('{{ sources }}/isc_transitive_qualification.py', str(out/"control.py"))
        play = play.replace('isc-transit-f{{ stage_f_control | default("01") }}', CHAIN)
        play = play.replace("{{ local }}/runtime.pyz", str(WORK/"runtime.pyz")).replace("{{ local }}/pins.json", str(WORK/"pins.json"))
        play = play.replace("{{ local }}/qualification", str(out/"qualification"))
    command = "/usr/bin/python3.10, -I, -S, -B, '{{ work }}/" + ("live" if e1 else "control") + ".py'"
    original = "    - ansible.builtin.command:\n        argv: [" + command + "]"
    assert play.count(original) == 1
    command = command.replace("live.py", "site.py").replace("control.py", "site.py")
    play = play.replace(original, "    - ansible.builtin.command:\n        argv: [" + command + ", --check]\n      when: inventory_hostname != 'white-lion-login'\n    - ansible.builtin.command:\n        argv: [" + command + "]")
    (out / "run.yml").write_text(play)


if __name__ == "__main__":
    for kind in ("e1", "chain"):
        prepare(kind)
