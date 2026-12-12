"""Package the analysis source and hashed public project declarations for offline replay."""
from pathlib import Path
import sys
import tarfile
root=Path(__file__).resolve().parents[5]
with tarfile.open(sys.argv[1],'w:gz') as archive:
    for source in sorted((root/'src/ambit').rglob('*.py')):
        archive.add(source,arcname=source.relative_to(root))
    for source in sorted((root/'review/isc27_v4/stage_campaign/option_b/projects').glob('*/README.md')):
        archive.add(source,arcname=source.relative_to(root))
    for source in sorted((Path(__file__).parents[2]/'round1/tree_reader').glob('source/*/input-objects.json')):
        archive.add(source,arcname=source.relative_to(Path(__file__).parents[2]/"round1/tree_reader"))
    archive.add(root/'src/__init__.py',arcname='src/__init__.py')
    archive.add(Path(__file__).parents[2]/'round1/tree_reader/source/gr4j-pretrial-site.json',arcname='source/gr4j-pretrial-site.json')
    archive.add(Path(__file__).with_name('replay.py'),arcname='replay.py')
