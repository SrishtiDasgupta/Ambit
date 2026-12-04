from datetime import date

import pytest

from src.ambit import isc_noaa_oisst_workflow as workflow
from src.ambit.isc_noaa_silent_fallback import source_plans


@pytest.fixture
def input_contract(tmp_path, monkeypatch):
    stage, out = tmp_path / "stage", tmp_path / "out"
    stage.mkdir()
    out.mkdir()
    day = date(2023, 5, 3)
    payload = b"pinned weather"
    calls = []
    monkeypatch.setattr(workflow, "read_manifest", lambda _: [(day, workflow.digest(payload))])
    monkeypatch.setattr(workflow, "download", lambda requested: calls.append(requested) or payload)
    monkeypatch.setattr(workflow, "read_grid", lambda payload, day: (None, None))
    monkeypatch.setattr(workflow, "summarize", lambda latitudes, grid: (10, 0.1))
    return day, payload, stage, out, calls


def test_staged_fallback_is_off_by_default(input_contract):
    day, payload, stage, out, calls = input_contract
    with pytest.raises(ValueError, match="missing or invalid"):
        workflow.worker(out / "manifest.json", out, "staged", 0, 1, staged=stage)
    assert calls == []


def test_s1_declares_all_dates_but_only_prepares_six():
    dates = [date(2023, 5, n) for n in range(1, 9)]
    declared, prepared = source_plans(dates)
    assert set(declared.values()) == {"staged"}
    assert {day for day, source in prepared.items() if source == "archive"} == {"2023-05-03", "2023-05-07"}
    assert sum(source == "staged" for source in prepared.values()) == 6
    with pytest.raises(ValueError):
        source_plans(dates[:-1])


def test_opt_in_fallback_fetches_only_after_the_staged_open_fails(input_contract, capsys):
    day, payload, stage, out, calls = input_contract
    workflow.worker(out / "manifest.json", out, "staged", 0, 1, staged=stage,
                    fallback_missing_staged=True)
    assert calls == [day]
    assert capsys.readouterr() == ("", "")
    target = stage / workflow.input_name(day)
    target.write_bytes(payload)
    calls.clear()
    existing_stage_out = out / "existing-stage"
    existing_stage_out.mkdir()
    workflow.worker(out / "manifest.json", existing_stage_out, "staged", 0, 1, staged=stage,
                    fallback_missing_staged=True)
    assert calls == []
    target.write_bytes(b"bad")
    with pytest.raises(ValueError, match="wrong SHA-256"):
        workflow.worker(out / "manifest.json", out, "staged", 0, 1, staged=stage,
                        fallback_missing_staged=True)
    assert calls == []
