import hashlib
import json
from pathlib import Path
import re
import sys
import tarfile
import zipfile

here = Path(__file__).resolve().parent
root = here.parents[4]
tag = sys.argv[1]
assert re.fullmatch(r'f23e2e[0-9]+', tag)
out = root/'temp'/('isc-campaign-shell-'+tag)
out.mkdir(mode=0o700)
pin = 'c5f528f9ab5548ecf44c17c38ce0f99fa7308b1a0ba31336c20c649d4547cc1a'
package = root/'temp/final-freeze-ee1d8e9f8852bd4990b58dc1f4da77fabe4ea74b/source.tar.gz'
assert hashlib.sha256(package.read_bytes()).hexdigest() == pin
with tarfile.open(package) as t, zipfile.ZipFile(root/'temp/isc-campaign-shell-f23uid04/controls.pyz') as old, zipfile.ZipFile(out/'controls.pyz','x',zipfile.ZIP_DEFLATED) as z:
    names = set(t.getnames())
    for name in old.namelist():
        if name in ('network.sh','udp_control.py','entry.py'):
            continue
        if name.startswith('src/ambit/') and name.endswith('.py'):
            assert name in names, name
            z.writestr(name,t.extractfile(name).read())
        else:
            z.writestr(name,old.read(name))
    for name,path in [('entry.py',here/('positive_entry.py' if '--positive' in sys.argv else 'entry.py')),('network.sh',here.parents[1]/'readiness_round1/network.sh'),
                      ('udp_control.py',here.parents[1]/'option_b/udp_control.py')]:
        z.write(path,name)
    import re as rx
    for name in set(rx.findall(r'src/ambit/[\w]+\.py',(root/'deploy/ansible/isc_campaign_shell_control.yml').read_text())) | {'src/ambit/isc_campaign_proxy_evidence.py'}:
        assert (root/name).read_bytes() == t.extractfile(name).read(), name
candidate=json.loads((here.parent/'deployment/capture.json').read_bytes())
assert candidate['capture_scope']=='observed-uid'
candidate['enrolled_qualification']=True
(out/'candidate.json').write_text(json.dumps(candidate,sort_keys=True))
print(json.dumps(dict(tag=tag,source_archive=pin,bundle_sha256=hashlib.sha256((out/'controls.pyz').read_bytes()).hexdigest())))
