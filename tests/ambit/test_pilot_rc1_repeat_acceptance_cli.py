from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from src.ambit import pilot_rc1_repeat_acceptance_cli


def test_cli_reports_qualified_pilot_spine(monkeypatch, tmp_path: Path, capsys) -> None:
    output = tmp_path / "acceptance.json"
    output.write_bytes(b"{}\n")
    result = SimpleNamespace(
        disposition="qualified",
        failures=(),
        repeat_count=3,
        process_event_counts=(133, 133, 133),
        filesystem_event_counts=(1315, 1328, 1321),
        filesystem_enriched_counts=(848, 861, 854),
        compatibility_scope="pilot-spine",
        experiment_epoch_eligible=False,
    )
    monkeypatch.setattr(
        pilot_rc1_repeat_acceptance_cli,
        "materialize_pilot_rc1_repeat_acceptance",
        lambda runs, destination: result,
    )

    status = pilot_rc1_repeat_acceptance_cli.main(
        [str(output), "/runs/one", "/runs/two", "/runs/three"]
    )

    assert status == 0
    assert capsys.readouterr().out.splitlines() == [
        f"output={output}",
        "disposition=qualified",
        "failures=none",
        "repeat_count=3",
        "process_event_counts=133,133,133",
        "filesystem_event_counts=1315,1328,1321",
        "filesystem_enriched_counts=848,861,854",
        "compatibility_scope=pilot-spine",
        "experiment_epoch_eligible=false",
        "sha256=ca3d163bab055381827226140568f3bef7eaac187cebd76878e0b63e9e442356",
    ]
