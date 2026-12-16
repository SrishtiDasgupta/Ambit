"""Surface controller and worker startup failures after site cleanup."""
import json
from pathlib import Path
import sys

HOSTS = ('white-lion-login', *(f'white-lion-node{i}' for i in range(1, 5)))


def verify_operators(directory: Path) -> None:
    failures = []
    for host in HOSTS:
        reply = json.loads((directory / (host + '-operator.json')).read_bytes())
        if reply.get('rc') != 0:
            detail = (reply.get('stderr') or reply.get('msg') or 'no diagnostic').strip()
            failures.append(f'{host}: {detail.splitlines()[-1]}')
    if failures:
        raise ValueError('operator startup or execution failed: ' + ' | '.join(failures))


if __name__ == '__main__':
    verify_operators(Path(sys.argv[1]))
