"""Preserve each completed attempt with hashes. Never follow links out of the evidence tree."""
from pathlib import Path
import hashlib,json,shutil,sys,tarfile,re,zipfile
here=Path(__file__).parent
tokens=re.compile(rb'-----BEGIN (?:OPENSSH |RSA |EC |DSA )?PRIVATE KEY-----|(?:gh[pousr]_[A-Za-z0-9]{36,}|AKIA[A-Z0-9]{16}|sk-(?:proj-)?[a-zA-Z0-9_-]{40,}|Bearer [A-Za-z0-9_=-]{32,}\.[A-Za-z0-9_=-]{16,}\.)')
def safe(archive):
    with tarfile.open(archive,mode='r|gz') as f:
        for m in f:
            if not m.isfile():
                continue
            if re.search(r'(?:^|/)(?:id_(?:rsa|ed25519)|blablador\.key|\.env)$',m.name):
                raise ValueError(f'Credential-like file in {archive.name} at {m.name}')
            stream=f.extractfile(m)
            tail=b''
            while block:=stream.read(1<<20):
                buf=tail+block
                if tokens.search(buf):
                    raise ValueError(f'Potential secret in {archive.name}, member {m.name}')
                tail=buf[-256:]
def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        while block:=f.read(1<<20):h.update(block)
    return h.hexdigest()
for slot in sys.argv[1:]:
    source=Path('temp')/('isc-campaign-shell-f23rh'+slot)
    dest=here/'evidence'/slot
    paths=[]
    for src in sorted(source.rglob('*')):
        if src.is_symlink():raise ValueError(src)
        if not src.is_file():continue
        rel=src.relative_to(source)
        if src.name.endswith('.tar.gz'):
            safe(src)
        elif src.suffix not in ('.pyz',) and tokens.search(src.read_bytes()):
            raise ValueError(f'Potential secret in {src}')
        dst=dest/rel
        dst.parent.mkdir(parents=True,exist_ok=True)
        names=[]
        if src.stat().st_size>94*(1<<20):
            with src.open('rb') as f:
                while block:=f.read(64*(1<<20)):
                    part=dst.with_name(dst.name+f'.part{len(names):03}')
                    part.write_bytes(block);names.append(str(part.relative_to(dest)))
        else:
            shutil.copyfile(src,dst);names=[str(rel)]
        paths.append(dict(file=str(rel),sha256=digest(src),bytes=src.stat().st_size,stored_as=names))
    for src in sorted(Path('temp/isc-f23-prolog').glob('f23rh'+slot+'-gates*.json')):
        rel=Path('scheduler-site')/src.name
        (dest/rel).parent.mkdir(exist_ok=True)
        shutil.copyfile(src,dest/rel)
        paths.append(dict(file=str(rel),sha256=digest(src),bytes=src.stat().st_size,stored_as=[str(rel)]))
    (dest/'manifest.json').write_text(json.dumps(paths,indent=2)+'\n')
