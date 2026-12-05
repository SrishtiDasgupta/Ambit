"""Preserve experiment sidecars even if a measured block failed partway."""
from pathlib import Path
import sys
import tarfile


def export(work: Path) -> None:
    with tarfile.open(work/'export.tar.gz','x:gz') as archive:
        for path in sorted((work/'results').rglob('*')):
            queue_stdout = path.parent.name == 'filesystem' and path.name == 'collector.stdout'
            sidecar = path.suffix in ('.json','.stderr','.jsonl') and path.name != 'events.jsonl'
            if path.is_file() and (sidecar or queue_stdout):
                archive.add(path,path.relative_to(work),recursive=False)


if __name__ == '__main__':
    export(Path(sys.argv[1]))
