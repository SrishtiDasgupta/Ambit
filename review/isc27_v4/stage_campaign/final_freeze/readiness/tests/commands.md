# Portable regression commands

All commands ran locally on macOS. The two comparison directories contain byte-verified copies of the committed src and tests trees. The revisions are 8a2589c61e37cb9c47fb62f8fbb3281ea61d8398 and ee1d8e9f8852bd4990b58dc1f4da77fabe4ea74b. The extraction read local objects and checked file hashes without invoking a Git command. The runs used the same Python executable and pytest installation. [Runtime and candidate import location](runtime.txt)

Run the following from the repository root for each revision. The original clean comparison uses the directories named by the short revision. The fixture-complete comparison uses the sibling directories ending in `-fixtures`. Both versions use the same local non-source assets. The fixture-complete directories also expose the checkout's fixtures and retained temp inputs beneath the archived source parent. A fresh short temporary path and permission to bind local sockets allow the host-dependent controls to execute.

```sh
repo="$PWD"
suite="$repo/temp/portable-comparison"
py=/opt/homebrew/bin/python3.11
deps="$repo/.venv/lib/python3.9/site-packages"
for rev in 8a2589c6 ee1d8e9f; do
  (cd "$suite/$rev" && PYTHONPATH="$PWD:$deps" "$py" -B -m pytest -q \
    -p no:cacheprovider --tb=line tests/ambit > "../$rev.log" 2>&1)
  (cd "$suite/$rev-fixtures" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD:$deps" \
    "$py" -B -m pytest -q -p no:cacheprovider --tb=line \
    --basetemp "$(mktemp -d /private/tmp/ambit-p-XXXXXX)" tests/ambit > "../$rev-corrected.log" 2>&1)
done
```

The focused run below exercises campaign session closure, process and call ownership, accounting, scoring, Q2 time ordering, Q3 exclusions and the prospective launcher guard. The three deployment checks come from the working deployment package. They import the clean candidate source. The remaining selected tests come from the candidate revision.

```sh
cd "$suite/ee1d8e9f"
PYTHONPATH="$PWD:$deps" "$py" -B -m pytest -q -rs -p no:cacheprovider --tb=short \
  tests/ambit/test_campaign_*.py tests/ambit/test_isc_campaign_*.py \
  tests/ambit/test_launcher_binding.py tests/ambit/test_launcher_guard.py \
  review/isc27_v4/stage_campaign/final_freeze/deployment/test_deployment.py
```

The additional science and admission checks use the fixture-complete candidate.

```sh
cd "$suite/ee1d8e9f-fixtures"
PYTHONPATH="$PWD:$deps" "$py" -B -m pytest -q -rs -p no:cacheprovider --tb=short \
  tests/ambit/test_isc_e1_native*.py tests/ambit/test_isc_e1a_binding.py \
  tests/ambit/test_isc_f21_dependency.py tests/ambit/test_isc_f24_qualification.py \
  tests/ambit/test_isc_q2_*.py tests/ambit/test_isc_scenario_*.py \
  tests/ambit/test_isc_scope_*.py tests/ambit/test_isc_s3_restart_chain.py \
  tests/ambit/test_isc_stage_h_offline.py
```

The diagnostic below calls the original test with a complete synthetic native submission witness. It supplements the failing test result. It leaves the original test and its assertion intact and uses the revision's original binding function.

```sh
for rev in 8a2589c6 ee1d8e9f; do
  (cd "$suite/$rev" && PYTHONPATH="$PWD:$deps" "$py" -B \
    "$repo/review/isc27_v4/stage_campaign/final_freeze/readiness/tests/dependency_fixture_probe.py")
done
```

Both executions reported `unique []` (unique binding, zero disagreements).

The archive layout controls use sibling directories ending in `-remedy`. These contain fresh copies of each revision's src and tests, both repository-root CI configurations, the local untracked tests/ambit/fixtures directory and a link from temp to the whole retained evidence root. Linking each individual trial beneath a new physical evidence root triggers the reader's path-containment check. Linking the whole root preserves containment after canonical resolution.

```sh
for rev in 8a2589c6 ee1d8e9f; do
  (cd "$suite/$rev-remedy" && PYTHONPATH="$PWD:$deps" "$py" -B -m pytest -q \
    -p no:cacheprovider --tb=short \
    @"$repo/review/isc27_v4/stage_campaign/final_freeze/readiness/tests/fixture-test-ids.txt")
done
```

The paired confirmation of the original failure set runs the two ID lists together under the same runtime, with local socket permissions and a short private temporary path.

```sh
ids="$repo/review/isc27_v4/stage_campaign/final_freeze/readiness/tests"
for rev in 8a2589c6 ee1d8e9f; do
  (cd "$suite/$rev-remedy" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD:$deps" "$py" -B \
    -m pytest -q -p no:cacheprovider --tb=line --basetemp "$(mktemp -d /private/tmp/ambit-p-XXXXXX)" \
    @"$ids/reported-failures.txt" @"$ids/fixture-test-ids.txt")
done
```

The compiled callback diagnostic uses the archived C function and the original test's mock sink. It supplies valid, rejected and valid records in that order. Both revisions recorded three callbacks, two writes, one rejection and zero write failures.

```sh
for rev in 8a2589c6 ee1d8e9f; do
  (cd "$suite/$rev" && PYTHONPATH="$PWD:$deps" "$py" -B "$ids/collector_callback_probe.py")
done
```

Both the supplied run and the paired full runs produced import warnings for optional NumPy/SciPy tests. The following supplemental check uses the site's Python 3.11 science environment for these three modules on both revisions.

```sh
for rev in 8a2589c6 ee1d8e9f; do
  (cd "$suite/$rev-remedy" && PYTHONPATH="$PWD" \
    /Users/di54nuv/CodeBase/flexcluster/venv/ambit-py311/bin/python -B -m pytest -q -rs \
    -p no:cacheprovider --tb=short tests/ambit/test_noaa_oisst_workflow.py \
    tests/ambit/test_isc_e2_science.py tests/ambit/test_isc_e2b_stats.py)
done
```

The short /private/tmp base on this Mac gives a new 0700 barrier directory GID 0. The process effective GID is 304738188. The normal per-user temporary directory gives the new barrier the matching GID. These 26 barrier, release and trusted-path tests were replayed with pytest's default private temporary directory and their identity checks enabled.

```sh
for rev in 8a2589c6 ee1d8e9f; do
  (cd "$suite/$rev-remedy" && PYTHONPATH="$PWD:$deps" "$py" -B -m pytest -q \
    -p no:cacheprovider --tb=line @"$ids/temp-group-test-ids.txt")
done
```

Eight study tests read retained campaign evidence. Four still rejected or errored on a replay from a synthetic repository root. The following replay keeps the original evidence root as the working directory while forcing Python and pytest to import the revision's archived code and tests. The assertion verifies the package path before testing.

```sh
cd "$repo"
for rev in 8a2589c6 ee1d8e9f; do
  "$py" -I -B -c '
import pathlib, sys
repo = pathlib.Path.cwd()
source = repo/"temp/portable-comparison"/(sys.argv[1]+"-remedy")
sys.path[:0] = [str(source), str(repo/".venv/lib/python3.9/site-packages")]
import pytest, src.ambit
assert pathlib.Path(src.ambit.__file__).is_relative_to(source)
tests = [str(source/t) for t in pathlib.Path(sys.argv[2]).read_text().splitlines()]
raise SystemExit(pytest.main(["-q", "--import-mode=importlib", "-o", "pythonpath="+str(source),
                            "-p", "no:cacheprovider", "--tb=short", *tests]))
' "$rev" "$ids/retained-fixture-test-ids.txt"
done
```
