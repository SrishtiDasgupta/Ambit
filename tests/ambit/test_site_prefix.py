from src.ambit.isc_launcher_guard import generation_guard, merge_inventories
from src.ambit.isc_site_prefix import project_catalog


def sample():
    path = "/usr/lib/test.so"
    key = [8, 1, 200]
    prefix = dict(status="verified", object=[8, 1, 10])
    entry = dict(status="verified", kind="site-library", object=key, ctime_ns=20, resolved=path)
    pre = dict(schema=1, host="host", boot="boot", tag="trial", captured_boot_ns=11,
               prefixes={"/usr/lib": prefix}, files={path: [*key, 20]})
    current = dict(host="host", boot="boot", objects={path: entry})
    row = dict(host="host", boot="boot", start=12, earliest=100, complete=True,
               opens=[dict(object=key, ordinal=5)])
    return pre, current, row


def test_prefix_membership_requires_same_object_and_trial_scope():
    pre, current, row = sample()
    def score(snapshot, roots):
        projection = project_catalog(snapshot, current["objects"], roots, "trial", "host", "boot")
        merged = merge_inventories([current, projection])
        return generation_guard(row, merged, require_site_prefix=True)["status"]
    assert score(pre, pre["prefixes"]) == "pass"
    for change in (dict(host="wrong"), dict(boot="other"), dict(tag="other"), dict(captured_boot_ns=12),
                   dict(files={}), dict(files={"/usr/lib/test.so": [8, 1, 200, 21]})):
        assert score(dict(pre, **change), pre["prefixes"]) != "pass"
    assert score(pre, {"/usr/lib": dict(status="verified", object=[8, 1, 11])}) != "pass"
    assert score(pre, {"/usr/lib": dict(status="untrusted")}) != "pass"
    current["objects"]["/usr/lib/test.so"]["resolved"] = "/usr/lib-other/test.so"
    assert score(pre, pre["prefixes"]) != "pass"


def test_v2_stays_replayable_and_v3_fails_without_prefix_catalog():
    _, current, row = sample()
    merged = merge_inventories([current])
    assert generation_guard(row, merged)["status"] == "pass"
    assert generation_guard(row, merged, require_site_prefix=True)["status"] != "pass"


def test_conflicting_prefix_windows_and_outside_library_are_rejected():
    pre, current, row = sample()
    projected = project_catalog(pre, current["objects"], pre["prefixes"], "trial", "host", "boot")
    merged = merge_inventories([current, projected, projected])
    assert generation_guard(row, merged, require_site_prefix=True)["status"] == "missing-pretrial-prefix-catalog"
    current["objects"]["/usr/lib/test.so"]["kind"] = "outside-library"
    merged = merge_inventories([current, projected])
    assert generation_guard(row, merged, require_site_prefix=True)["status"] == "outside-library"
