"""Prepare isolated F2.1 controls from the retained F2 harness fixtures."""
import json
import runpy
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORK = ROOT / "temp/isc-f21"
S3 = HERE.parent / "stage_h/s3_slurm_links"


def prepare() -> None:
    baseline = runpy.run_path(str(S3 / "prepare.py"))
    baseline["playbook"]()
    play = (baseline["OUT"] / "slot.yml").read_text()
    site = (S3 / "slot_site.py").read_text().replace(
        "isc-s3[bcd]-scoped-(s3-0[1-5])-f2", "isc-s3c?-scoped-(s3-0[1-5])-f21")
    (WORK / "slot_site.py").write_text(site)
    play = play.replace(str(S3 / "slot_site.py"), str(WORK / "slot_site.py"))
    play = play.replace(str(baseline["OUT"]), str(WORK))
    play = play.replace(str(ROOT / "temp/isc-scope/stage-f2"), str(WORK))
    play = play.replace("{{ family }}-scoped-s3-{{ slot[-2:] }}-f2", "{{ family }}-scoped-s3-{{ slot.split('-')[1] }}-f21")
    play = play.replace("title: 'ambit-worker-profiles-isc-{{ family }}-scoped-s3-{{ slot.split('-')[1] }}-f21'",
                        'title: "ambit-worker-profiles-isc-{{ family }}-scoped-s3-{{ slot.split(\'-\')[1] }}-f21"')
    play = play.replace('["s3b", "s3c", "s3d"]', '["s3", "s3c"]').replace("^s3[bcd]-0[1-5]$", "^s3c?-0[1-5]-f21$")
    (WORK / "s3.yml").write_text(play)
    for family, n in [("s3", 1), *(("s3c", i) for i in range(1, 6))]:
        case = f"s3-{n:02}"
        old = f"ambit-worker-profiles-isc-s3-scoped-{case}-f2"
        label = f"ambit-worker-profiles-isc-{family}-scoped-{case}-f21"
        frozen = baseline["BASE"] / f"{case}-f2"
        data = json.loads((frozen / "s2-control-input.json").read_bytes())
        if family == "s3":
            code = data["sources"]["chain.py"].replace(old, label)
        else:
            baseline["prepare"](family, n)
            code = (baseline["OUT"] / f"{family}-{n:02}/control.py").read_text().replace(
                f"ambit-worker-profiles-isc-{family}-scoped-{case}-f2", label)
        data["sources"]["chain.py"] = code
        out = WORK / f"{family}-{n:02}-f21"
        out.mkdir(exist_ok=True)
        (out / "control.py").write_text(code)
        (out / "control-input.json").write_text(json.dumps(data, sort_keys=True))

    repeat = WORK / "repeat"
    repeat.mkdir(exist_ok=True)
    (repeat / "slot_site.py").write_text(site.replace("-f21)", "-f21r2)"))
    repeat_play = play.replace(str(WORK / "slot_site.py"), str(repeat / "slot_site.py"))
    repeat_play = repeat_play.replace("-f21$", "-f21r2$").replace("-f21\"", "-f21r2\"")
    (repeat / "s3.yml").write_text(repeat_play)
    for n in (1, 2):
        slot = f"s3c-{n:02}-f21"
        target = WORK / (slot + "r2")
        target.mkdir(exist_ok=True)
        for leaf in ("control.py", "control-input.json"):
            (target / leaf).write_text((WORK / slot / leaf).read_text().replace("-f21", "-f21r2"))


if __name__ == "__main__":
    prepare()
