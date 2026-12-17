from pathlib import Path
import sys
import zipfile
from bundle import prepare, REPO, HERE

def build(tag,label):
    prepare(tag,label)
    target=REPO/'temp'/('isc-campaign-shell-'+tag)/'controls.pyz'
    updated=target.with_suffix('.burst')
    with zipfile.ZipFile(target) as src,zipfile.ZipFile(updated,'x',zipfile.ZIP_DEFLATED) as out:
        for item in src.infolist():
            if item.filename!='entry.py':
                out.writestr(item,src.read(item))
        out.write(HERE/'burst_entry.py','entry.py')
        out.write(HERE/'cpu_record.py','cpu_record.py')
        out.write(HERE/'burst.py','burst.py')
        out.write(REPO/'src/ambit/isc_hermes_login_burst.py','burst_mix.py')
    updated.replace(target)
if __name__=='__main__':
    build(*sys.argv[1:])
