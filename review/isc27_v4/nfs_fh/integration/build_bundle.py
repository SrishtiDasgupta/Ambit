"""Build the qualification source archive from this checkout."""
from pathlib import Path
import sys
import tarfile

here = Path(__file__).resolve().parent
repo = here.parents[3]
with tarfile.open(sys.argv[1], 'w:gz') as archive:
    for source in sorted((here.parent/'prototype').iterdir()):
        if source.is_file():
            archive.add(source, arcname=source.name)
    sensors = repo/'src/ambit/sensors'
    archive.add(sensors/'filesystem', arcname='sources/filesystem')
    for source in sorted(sensors.glob('collector_*_v01.h')):
        archive.add(source, arcname='sources/'+source.name)
    for name in ('isc_perf_workload.c','isc_poll100.c'):
        archive.add(repo/'src/ambit'/name, arcname='sources/'+name)
