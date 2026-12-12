"""Use an isolated extraction of the committed source and tests, with local sealed inputs."""
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tarfile
import tempfile

base = Path(__file__).resolve().parent
repo = next(parent for parent in base.parents if (parent / "src/ambit").is_dir())
rev = subprocess.check_output(["git", "rev-parse", sys.argv.pop(1) + "^{commit}"], cwd=repo, text=True).strip()
out = base / rev[:8]
out.mkdir(exist_ok=True)
os.chdir(repo)
with tempfile.TemporaryDirectory() as work:
    tree = Path(work)
    data = subprocess.check_output(["git", "archive", rev, "src", "tests/ambit"])
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        archive.extractall(tree)
    sys.path.insert(0,str(tree))
    import src
    assert Path(src.__file__).parent == tree / "src"
    import run
    run.HERE = out
    original_pin = run.pin
    def pinned(path):
        rel = path.absolute().relative_to(repo)
        return original_pin(tree/rel if rel.parts[0] == "src" else path)
    run.pin = pinned
    # run.py enumerates workspace names; all enumerated campaign modules must exist at the commit.
    campaign = "src/ambit/isc_campaign*.py"
    assert {p.name for p in repo.glob(campaign)} == {p.name for p in tree.glob(campaign)}
    if sys.argv[1:] == ["frozen"]:
        (out/"revision.json").write_text(json.dumps(dict(commit=rev, git_archive_sha256=hashlib.sha256(data).hexdigest(),
                                      sources="git archive src tests/ambit", inputs="local frozen archives"), indent=2)+"\n")
        run.main()
    elif sys.argv[1:] == ["projected"]:
        runpy.run_path(str(base/"submission_projection.py"), run_name="__main__")
    elif sys.argv[1:] == ["control"]:
        runpy.run_path(str(base/"control.py"), run_name="__main__")
    elif sys.argv[1:] == ["nested"]:
        import contextlib
        with io.StringIO() as capture, contextlib.redirect_stdout(capture):
            runpy.run_path(str(run.CAMPAIGN/"round1/tree_reader/qualification.py"), run_name="__main__")
            results = json.loads(capture.getvalue())
        (out/"nested.json").write_text(json.dumps(results, indent=2)+"\n")
        assert results == json.loads((run.CAMPAIGN/"round1/tree_reader/qualification.json").read_bytes())
        print("Three nested submissions match their accepted owners.")
    elif sys.argv[1:] == ["tests"]:
        import pytest
        tests = ["test_campaign_q3_submissions", "test_campaign_submission_guard",
                 "test_isc_campaign_transitive", "test_campaign_worker_tree"]
        raise SystemExit(pytest.main(["-q", "-p", "no:cacheprovider", *(str(tree/"tests/ambit"/(t+".py")) for t in tests)]))
    else:
        raise SystemExit("use frozen, projected or tests")
