"""Restrict traversals of closed, operator-owned control staging. Verify access under the workload UID."""
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import socket
import stat

audit = Path("/nfshome/ambit-final-inventory-20261212")
host = socket.gethostname()
standalone = json.loads((audit / (host+".summary.json")).read_bytes())
packages = json.loads((audit / (host+".packages.json")).read_bytes())
paths = {Path(p) for p,_ in standalone["matches"] + packages["matches"]}
# The root-pinned receipt adapter is imported by same-UID Hermes.
plugin = Path("/opt/ambit/hermes-plugins/ambit-campaign-receipt/__init__.py")
expected = "5b2379d9f0131205135cd9e9a5c45fcfd817a9e59a8ba17ceecb81eead9b0e2d"
if plugin in paths:
    assert hashlib.sha256(plugin.read_bytes()).hexdigest() == expected
closed = re.compile(r"isc-campaign-shell-f23(?:r3drain01|r3limit0[123]|uid0[1-6])")
changed = {}
for path in sorted(paths - {plugin}):
    directory = None
    if len(path.parts) >= 5 and path.parts[:3] == ("/", "var", "tmp") and closed.fullmatch(path.parts[3]):
        directory = Path(*path.parts[:4])
    if path.is_relative_to("/opt/ambit/launcher-receipt-q1/src"):
        directory = Path("/opt/ambit/launcher-receipt-q1/src")
    if directory is None or directory in changed:
        continue
    info = directory.lstat()
    assert stat.S_ISDIR(info.st_mode) and info.st_uid == 0
    original = stat.S_IMODE(info.st_mode)
    directory.chmod(original & ~0o077)
    changed[directory] = original

account = pwd.getpwnam("user_srishti")
os.initgroups(account.pw_name,account.pw_gid)
os.setgid(account.pw_gid)
os.setuid(account.pw_uid)
readable = [str(p) for p in sorted(paths - {plugin}) if os.access(p,os.R_OK)]
print(json.dumps(dict(host=host, changed=[dict(path=str(p),prior_mode=oct(mode)) for p,mode in changed.items()],
                      examined=len(paths), required_adapter_readable=plugin in paths and os.access(plugin,os.R_OK),
                      adapter_writable=os.access(plugin,os.W_OK), residual=readable,
                      scan_errors=standalone["errors"],package_errors=packages["errors"])))
assert not readable and not os.access(plugin,os.W_OK)
