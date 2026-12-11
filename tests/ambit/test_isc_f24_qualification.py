import json
from pathlib import Path

from src.ambit import isc_f24_sustained_publication as publication
from src.ambit.isc_f23_prolog_controls import concurrency_cases


def test_concurrency_wave_respects_global_limit_and_covers_each_worker(tmp_path: Path):
    root = tmp_path / "isc-campaign-shell-test"
    root.mkdir()
    waves = concurrency_cases(root, globally_limited=True)
    assert len(waves) == 12
    for level in range(1, 4):
        for node in range(1, 5):
            name, command, options = waves[(level - 1) * 4 + node - 1]
            assert name == f"concurrency-{level}-node{node}"
            assert command.count("/usr/bin/sbatch") == level
            assert command.count(f"--nodelist=white-lion-node{node}") == level
            assert options["timeout"] > 120


def test_sustained_activity_reports_duration_and_real_operation_count(tmp_path, monkeypatch):
    (tmp_path / "publication-input.txt").write_text("input")
    times = iter((0, 0, 1799.5, 1800.1, 1800.2))
    executed = []
    monkeypatch.setattr(publication.time, "monotonic", lambda: next(times))
    monkeypatch.setattr(publication.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(publication.socket, "gethostname", lambda: "white-lion-node1")
    monkeypatch.setattr(publication.subprocess, "run", lambda command, **_options: executed.append(command))
    monkeypatch.setenv("SLURM_JOB_ID", "42")
    publication.activity(tmp_path, "worker")
    sample = json.loads((tmp_path / "publication-worker-white-lion-node1.json").read_bytes())
    assert sample["seconds"] >= 1800
    assert sample["ticks"] == len(executed) == 3
    assert executed == [["/usr/bin/true"]] * 3
    assert sample["job"] == "42"


def test_external_traffic_question_applies_only_to_archive_capable_workflows(tmp_path):
    from src.ambit.isc_campaign_v4_normalize import make_units

    fixture = tmp_path / "fixture.json"
    manifest = {"files": {"fixture.json": {}}}
    for name in ("noaa", "gr4j", "lammps"):
        fixture.write_text(json.dumps({"workflow": name}))
        row, = make_units(tmp_path, manifest, {}, [], [], [], {}, {})
        assert row["question"] == "Q4"
        assert row["eligible"] is (name != "lammps")
