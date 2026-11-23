"""Build the prospective socket reader from the exact retained NOAA observer runtime."""
import argparse
import hashlib
import io
from pathlib import Path
import zipfile


BASE_SHA256 = "86f9e42fdb8ac1d552ab231f99673773ab6a204b65dfcf6d487a3c0acd0a6759"
MODULES = ("src/ambit/network_socket_operation_v03.py", "src/ambit/schemas/network_sensor_records.py")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    original = args.base.read_bytes()
    if hashlib.sha256(original).hexdigest() != BASE_SHA256:
        parser.error("base runtime differs from the retained worker-profile release")
    root = Path(__file__).resolve().parents[1]
    modules = {name: (root / name).read_bytes() for name in MODULES}
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(original)) as old:
        # Preserve the executable preamble and all original member metadata.
        buffer.write(original[:min(info.header_offset for info in old.infolist())])
        with zipfile.ZipFile(buffer, "w") as new:
            new.comment = old.comment
            for info in old.infolist():
                payload = old.read(info)
                new.writestr(info, modules.get(info.filename, payload))
    result = buffer.getvalue()
    with zipfile.ZipFile(io.BytesIO(original)) as old, zipfile.ZipFile(io.BytesIO(result)) as new:
        if old.namelist() != new.namelist() or {
            name for name in old.namelist() if old.read(name) != new.read(name)
        } != set(MODULES):
            raise ValueError("unexpected change to observer runtime members")
    with args.output.open("xb") as target:
        target.write(result)
    args.output.chmod(0o555)
    print(hashlib.sha256(result).hexdigest(), args.output)


if __name__ == "__main__":
    main()
