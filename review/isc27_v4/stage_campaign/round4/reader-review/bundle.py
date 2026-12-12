"""Build the offline replay from the committed reader, excluding workspace changes."""
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

here = Path(__file__).resolve().parent
repo = next(p for p in here.parents if (p/'.git').is_dir())
campaign = here.parents[1]
with tempfile.TemporaryDirectory() as tmp:
    tree = Path(tmp)
    with (tree/'source.tar').open('wb') as stream:
        subprocess.run(['git','-C',repo,'archive',sys.argv[1],'src/ambit','src/__init__.py'],
                       stdout=stream,check=True)
    with tarfile.open(tree/'source.tar') as frozen:
        frozen.extractall(tree)
    with tarfile.open(sys.argv[2],'w:gz') as archive:
        for path in sorted((tree/'src').rglob('*.py')):
            archive.add(path,arcname=path.relative_to(tree))
        for path in (campaign/'option_b/projects').glob('*/README.md'):
            archive.add(path,arcname=path.relative_to(repo))
        source = campaign/'round1/tree_reader/source'
        for path in [*source.glob('*/input-objects.json'), source/'gr4j-pretrial-site.json']:
            archive.add(path,arcname=path.relative_to(source.parent))
        archive.add(campaign/'round3/rescore/replay.py',arcname='replay.py')
