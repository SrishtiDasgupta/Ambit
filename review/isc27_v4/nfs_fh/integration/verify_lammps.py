"""Cross-check restart identity and independent LAMMPS thermo output."""
import json
from pathlib import Path
import sys


def thermo(path, step):
    matches = [line.split() for line in path.read_text().splitlines()
               if line.split()[:2] == [str(step), "256"]]
    result, = matches
    return result


def compare(directory):
    writer, reader = (json.loads((directory / (case + ".json")).read_text())
                      for case in ("writer", "reader"))
    assert writer["host"] != reader["host"] and writer["path"] != reader["path"]
    assert writer["identity"] == reader["identity"]
    original = thermo(directory / "writer.science.log", 20)
    resumed = thermo(directory / "reader.science.log", 20)
    assert original == resumed
    copied = json.loads((directory / "replacement.json").read_text())
    assert copied["path"] == writer["path"]
    assert copied["identity"][:-2] == writer["identity"][:-2]
    assert copied["identity"] != writer["identity"]
    assert thermo(directory / "replacement.science.log", 20) == original
    assert thermo(directory / "replacement.science.log", 40) == thermo(directory / "reader.science.log", 40)
    return dict(jobs=[writer["job"], reader["job"], copied["job"]], copied_identity=copied["identity"], identity=writer["identity"],
                writer_final=original, reader_initial=resumed,
                reader_final=thermo(directory / "reader.science.log", 40))


if __name__ == "__main__":
    print(json.dumps(compare(Path(sys.argv[1])), indent=2))
