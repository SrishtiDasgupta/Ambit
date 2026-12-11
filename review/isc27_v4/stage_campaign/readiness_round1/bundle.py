from pathlib import Path
import sys
import zipfile
root=Path(__file__).resolve().parent
with zipfile.ZipFile('temp/campaign-site/admission/controls.pyz') as original, zipfile.ZipFile(sys.argv[1],'x',zipfile.ZIP_DEFLATED) as out:
    for name in original.namelist():
        if name=='__main__.py':
            out.write(root/'control_entry.py',name)
        elif name=='src/ambit/isc_campaign_shell_receipts.py':
            out.write(name,name)
        else:
            out.writestr(name,original.read(name))
    out.write(root/'network.sh','network.sh')
    out.write(root.parent/'option_b/udp_control.py','udp_control.py')
