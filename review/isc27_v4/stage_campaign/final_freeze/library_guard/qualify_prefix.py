"""Filesystem-only control. Substitute direct descriptor evidence for a native archive in this test."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time

from src.ambit.isc_launcher_guard import generation_guard, merge_inventories
from src.ambit.isc_launcher_object_catalog import inspect_site_object
from src.ambit.isc_site_prefix import identity, prefix_roots, project_catalog, seal

directory = Path(sys.argv[1])
tag = "f23prefix" + str(time.time_ns())
seal(directory, tag)
raw = (directory/(tag+".prefix.json")).read_bytes()
pre = json.loads(raw)
# glibc's ELF mapping is present on all supported Linux site nodes.
path = next(name for name in pre["files"] if name.endswith("/libc.so.6"))
start = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
now = time.time_ns()
with open(path, "rb") as stream:
    assert stream.read(4) == b"\x7fELF"
    observed = identity(os.fstat(stream.fileno()))
row = dict(host=pre["host"], boot=pre["boot"], earliest=now, start=start,
           opens=[dict(object=observed, ordinal=1)], complete=True)
post = {path: inspect_site_object(path)}
roots = prefix_roots()


def verdict(snapshot):
    projected = project_catalog(snapshot, post, roots, tag, pre["host"], pre["boot"])
    merged = merge_inventories([dict(host=pre["host"], boot=pre["boot"], objects=post), projected])
    return generation_guard(row, merged, require_site_prefix=True)["status"]


outcomes = dict(matched=verdict(pre), wrong_boot=verdict(dict(pre, boot="other")),
                foreign_trial=verdict(dict(pre, tag="other")), missing_identity=verdict(dict(pre, files={})),
                late=verdict(dict(pre, captured_boot_ns=start)))
assert outcomes["matched"] == "pass" and all(v != "pass" for k,v in outcomes.items() if k != "matched")
try:
    seal(directory, tag)
except FileExistsError:
    assert (directory/(tag+".prefix.json")).read_bytes() == raw
else:
    raise AssertionError("Replaced a pre-trial seal")
# Controlled alternate prefix set, restricted to this disposable directory.
# Exercise the exact production walker on writable entries and a symlink.
from src.ambit import isc_site_prefix as scanner
probe = directory/"protected"
probe.mkdir(mode=0o755)
for name in ("immutable", "writable"):
    (probe/name).write_bytes(b"fixture")
(probe/"writable").chmod(0o666)
(probe/"alias").symlink_to(probe/"immutable")
untrusted = probe/"writable-dir"
untrusted.mkdir()
untrusted.chmod(0o777)
(untrusted/"hidden").write_bytes(b"fixture")
scanner.LIBRARY_ROOTS = (probe,)
sampled = scanner.snapshot(tag)
assert set(sampled["files"]) == {str(probe/"immutable")}
probe.chmod(0o777)
try:
    seal(directory, tag+"bad")
except ValueError:
    assert not (directory/(tag+"bad.prefix.json")).exists()
else:
    raise AssertionError("Published untrusted prefix")
print(json.dumps(dict(host=pre["host"], boot=pre["boot"], tag=tag, file_count=len(pre["files"]),
                      prefixes=roots, library=path, identity=observed, outcomes=outcomes,
                      digest=hashlib.sha256(raw).hexdigest(), exclusive_create=True, writable_prefix_refused=True, writable_entries_excluded=True), sort_keys=True))
