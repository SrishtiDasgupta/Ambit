import pytest


def test_ablation_keeps_wrong_unknown_and_extra_answers_distinct():
    from src.ambit.study_source_ablation import score_answers

    oracle = {"job/accepted": True, "socket/probe": 8, "socket/science": 0}
    ordinary = {"job/accepted": True, "socket/science": 2, "job/unknown": True}
    result = score_answers(oracle, ordinary)
    assert result["counts"] == {"correct": 1, "wrong": 1, "unresolved": 1, "unscored": 1}
    assert result["questions"]["socket/science"]["expected"] == 0


@pytest.mark.parametrize("module,reader,run", [
    ("trajectory_replay", "recount", "ambit-worker-profiles-traj-t001"),
    ("ensemble_replay", "replay", "ambit-worker-profiles-ens-e004"),
])
def test_masked_fixed_reader_skips_native_host_evidence(monkeypatch, module, reader, run):
    from importlib import import_module
    from pathlib import Path

    root = Path("temp") / run
    if not root.is_dir():
        pytest.skip("requires sealed White Lion qualification")
    tool = import_module("src.ambit." + module)
    def withheld(*args, **kwargs):
        pytest.fail("masked reader used native host file")
    monkeypatch.setattr(tool, "file_host", withheld)
    monkeypatch.setattr(tool, "_login", withheld)
    report = getattr(tool, reader)(root, include_native=False)
    assert report["hosts"] == {}
    assert all(row["science"]["passed"] for row in report["cases"])
