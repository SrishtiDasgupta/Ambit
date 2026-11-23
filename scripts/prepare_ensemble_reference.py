"""Compile the pinned airGR reference outside the worker and check the frozen fixture."""
import ctypes as ct
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.ambit.ensemble_science import EVALUATE, MEMBERS, average, check, forcing, run_gr4j

SOURCE_SHA256 = "0af32c697d5f7830f41fdd4cf188fc2ca0132dc97d414c4a1707ea54cc1daa4f"
STATION_SHA256 = "fc1e34a6ebeda131ca432a31895fbe6ddb3a0cd7e26b9aa0b4382d782afe1b01"


def save_record(path, data):
    import os
    from tempfile import NamedTemporaryFile
    with NamedTemporaryFile(dir=path.parent, mode="w") as pending:
        json.dump(data, pending, sort_keys=True, allow_nan=False)
        pending.write("\n")
        pending.flush()
        os.fsync(pending.fileno())
        os.fchmod(pending.fileno(), 0o400)
        os.link(pending.name, path)


def reference(root: Path, compiler: str) -> None:
    raw = (root / "USW00014739.dly").read_bytes()
    source = root / "airGR_1.7.6.tar.gz"
    if sha256(source.read_bytes()).hexdigest() != SOURCE_SHA256 or sha256(raw).hexdigest() != STATION_SHA256:
        raise ValueError("forcing or source snapshot changed")
    executable = shutil.which(compiler)
    if executable is None:
        raise FileNotFoundError(f"Fortran compiler unavailable: {compiler}")
    weather = forcing(raw)
    rows = [(day, rain, pet) for day, rain, pet in weather if day >= EVALUATE.isoformat()]
    with TemporaryDirectory(prefix="ambit-airgr-") as temporary:
        build = Path(temporary)
        names = ["frun_GR4J.f90", "utils_D.f90"]
        with tarfile.open(source) as bundle:
            for name in names:
                (build / name).write_bytes(bundle.extractfile("airGR/src/" + name).read())
        library = build / "airgr.so"
        commands = [[executable, "-O2", "-c", "-fPIC", *names]]
        objects = [str(Path(name).with_suffix(".o")) for name in names]
        if sys.platform == "darwin":
            commands.append([executable, "-shared", "-Wl,-undefined,error", "-o", str(library), *objects])
        else:
            paths = ["-L" + p for p in os.environ.get("LIBRARY_PATH", "").split(":") if p]
            commands.append(["/usr/bin/gcc", "-shared", "-Wl,--no-undefined", "-o", str(library),
                             *objects, *paths, "-lgfortran", "-lm"])
        for command in commands:
            proc = subprocess.run(command, cwd=build, capture_output=True, text=True)
            if proc.returncode:
                raise RuntimeError(f"{Path(command[0]).name} failed: {proc.stderr}")
        routine = ct.CDLL(str(library)).frun_gr4j_
        routine.restype = None
        count = len(weather)
        dates = [day for day, _, _ in weather]
        rain = (ct.c_double * count)(*(rain for _, rain, _ in weather))
        pet = (ct.c_double * count)(*(pet for _, _, pet in weather))
        expected = {}
        actual = {}
        for member, params in MEMBERS.items():
            output = (ct.c_double * count)()
            state = (ct.c_double * 67)()
            end_state = (ct.c_double * 67)()
            routine(ct.byref(ct.c_int(count)), rain, pet, ct.byref(ct.c_int(4)), (ct.c_double * 4)(*params),
                    ct.byref(ct.c_int(67)), state, ct.byref(ct.c_int(1)), ct.byref(ct.c_int(18)), output, end_state)
            expected[member] = {day:value for day,value in zip(dates,output) if day >= EVALUATE.isoformat()}
            prediction = run_gr4j(((rain, pet) for _, rain, pet in weather), params)
            actual[member] = {day:value for day,value in zip(dates,prediction) if day >= EVALUATE.isoformat()}
        verdict = check(expected, list(actual.items()), average(actual))
        receipt = dict(verdict=verdict, forcing_sha256=STATION_SHA256,
                       converted_sha256=sha256(json.dumps(weather, separators=(",", ":")).encode()).hexdigest(),
                       airgr_sha256=SOURCE_SHA256, airgr_binary_sha256=sha256(library.read_bytes()).hexdigest(),
                       compiler=subprocess.check_output([executable,"--version"], text=True).splitlines()[0],
                       evaluation_dates=len(rows), members=MEMBERS)
        save_record(root / "first-reference-check.json", receipt)
        if not verdict["passed"]:
            raise ValueError(f"production recurrence differed from independent airGR: {verdict}")
        save_record(root / "private-reference.json", dict(series=expected, summary=average(expected), receipt=receipt))
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    reference(Path(sys.argv[1]).resolve(), sys.argv[2])
