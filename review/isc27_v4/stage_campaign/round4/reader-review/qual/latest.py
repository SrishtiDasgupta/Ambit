"""Write a second qualification for the transcript-state change, preserving the initial replay."""
import runpy
import sys
import run

base = run.HERE
run.HERE = base / "transcript-state"
if sys.argv[1:] == ["frozen"]:
    run.main()
elif sys.argv[1:] == ["projected"]:
    import json
    pins = json.loads((run.HERE / "source-pins.json").read_bytes())
    def check():
        assert all(run.pin(run.ROOT / name) == sha for name, sha in pins.items())
    check()
    runpy.run_path(str(base / "submission_projection.py"), run_name="__main__")
    check()
else:
    raise SystemExit("use frozen or projected")
