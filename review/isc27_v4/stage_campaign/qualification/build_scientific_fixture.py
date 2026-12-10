"""Package the small retained LAMMPS and GR4J inputs for the shell smokes."""
import argparse
import base64
import gzip
from io import BytesIO
import json
from pathlib import Path
import tarfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]


def read(path: Path):
    return json.loads(path.read_bytes())


def package(path: Path) -> None:
    raw = REPO / "temp/isc-scope/contain/s2-inputs"
    lammps = read(raw / "s3-01-f2/s2-control-input.json")
    gr4j = read(raw / "s2b-01/s2-control-input.json")
    files = {
        "fixture-pins.json": (HERE.parent/"fixture_pins.json").read_bytes(),
        "runtime-pins.json": json.dumps({"lammps": lammps["runtime_pins"], "gr4j": gr4j["runtime_pins"]},
                                       sort_keys=True).encode(),
        "lammps/contract/specification.json": (json.dumps(lammps["specification"], sort_keys=True) + "\n").encode(),
        **{"lammps/contract/" + name: lammps["sources"][name].encode()
           for name in ("seed.in", "continue.in", "validate.in")},
        "gr4j/contract/reference.json": gr4j["reference"].encode(),
        "gr4j/project/current.dly": base64.b64decode(gr4j["current_forcing"], validate=True),
        "gr4j/project/stale.dly": base64.b64decode(gr4j["stale_forcing"], validate=True),
    }
    with path.open("xb") as file, gzip.GzipFile(fileobj=file, mode="wb", filename="", mtime=0) as zipped:
        with tarfile.open(fileobj=zipped, mode="w") as archive:
            for name, payload in sorted(files.items()):
                entry = tarfile.TarInfo(name)
                entry.size = len(payload)
                archive.addfile(entry, BytesIO(payload))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    package(parser.parse_args().archive)
