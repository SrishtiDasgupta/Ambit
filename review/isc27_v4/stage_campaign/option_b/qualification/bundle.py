import sys
from pathlib import Path
import zipfile

src=Path(__file__).resolve().parent
with zipfile.ZipFile('temp/campaign-site/admission/controls.pyz') as original, zipfile.ZipFile(sys.argv[1],'x',zipfile.ZIP_DEFLATED) as out:
    for name in original.namelist():
        out.writestr(name,(src/'natural_entry.py').read_bytes() if name=='__main__.py' else original.read(name))
    out.write(src.parent/'placement.py','placement.py')
    for name in ('natural.sbatch','daily.py'):
        out.write(src/name,'project/'+name)
    out.write(src.parent/'projects/gr4j/inputs/current.dly','project/inputs/current.dly')
