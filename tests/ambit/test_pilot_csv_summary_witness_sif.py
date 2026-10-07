from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).parents[2]
DEFINITION = ROOT / "containers" / "ambit" / "pilot_csv_summary_witness_v02.def"
AMD64_MANIFEST = (
    "sha256:08ea48a03a3e78ebc7cd526e6a275053223aadd88bfc09cc49b06d5281525fde"
)


def test_v02_sif_adds_only_the_frozen_witness_boundary() -> None:
    text = DEFINITION.read_text(encoding="utf-8")

    assert f"From: ubuntu@{AMD64_MANIFEST}" in text
    assert "ambit.image.version 0.2" in text
    assert "ambit.invocation.witness.protocol 0.1" in text
    for value in (
        "build/pilot-sif-v01/pilot-csv-summary /opt/ambit/bin/pilot-csv-summary",
        "build/pilot-apptainer-witness-v01/ambit-container-witness-v01 /opt/ambit/bin/ambit-container-witness-v01",
        "build/pilot-apptainer-witness-v01/witness-build-provenance.txt /opt/ambit/share/witness-build-provenance.txt",
        "src/ambit/pilot_apptainer_witness/witness_main_v01.c /opt/ambit/share/witness_main_v01.c",
        "src/ambit/pilot_apptainer_witness/witness_json_v01.c /opt/ambit/share/witness_json_v01.c",
    ):
        assert value in text
    assert "chmod 0555 /opt/ambit/bin/ambit-container-witness-v01" in text
    assert "/opt/ambit/bin/ambit-container-witness-v01 --help" in text
    assert "/opt/ambit/bin/pilot-csv-summary" in text
    assert "%runscript" not in text
    for forbidden in ("apt-get", "apt ", "curl", "wget", "pip ", "git clone"):
        assert forbidden not in text
