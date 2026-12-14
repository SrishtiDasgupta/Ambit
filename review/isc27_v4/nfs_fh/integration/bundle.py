from pathlib import Path
import sys
import tarfile
here=Path(__file__).resolve().parent
repo=here.parents[3]
with tarfile.open(sys.argv[1],'w:gz') as archive:
    for source in sorted((repo/'src/ambit').rglob('*.py')):
        archive.add(source,arcname=source.relative_to(repo))
    archive.add(repo/'src/__init__.py',arcname='src/__init__.py')
    archive.add(here/'job.py',arcname='job.py')
