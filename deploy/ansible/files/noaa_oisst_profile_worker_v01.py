"""Check the view and the active proxy policy in the scientific NOAA process."""

import json
import os
from pathlib import Path
import socket
import sys
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener


sys.path.insert(0, '/dependencies')
sys.path.insert(0, '/contract')
import mount_probe
import profile
import workflow


def proxy_check(proxy, expected_allow, object_url):
    opener = build_opener(ProxyHandler({'https': proxy}))
    try:
        with opener.open(Request(object_url, method='HEAD'), timeout=20) as response:
            if response.url != object_url or response.status != 200 or not expected_allow:
                raise ValueError(f'unexpected worker probe response {response.status}, {response.url}')
            return dict(https_status=response.status)
    except URLError as error:
        if expected_allow or not str(error.reason).startswith('Tunnel connection failed: 403 '):
            raise
        return dict(proxy_connect_status=403, reason=str(error.reason))


def main():
    cell, route, project_host, *plan_args = sys.argv[1:]
    selected = profile.WORKER_EXECUTION_PROFILES[cell]
    want_mode = profile.flexcluster_egress_mode(cell)
    rank, ranks = map(int, (os.environ['SLURM_PROCID'], os.environ['SLURM_NTASKS']))
    before = workflow.process_witness()
    manifest = Path('/contract/manifest.json')
    work = Path('/work')
    raw_mounts = Path('/proc/self/mountinfo').read_text()
    mounts = tuple(mount_probe.mount_table(raw_mounts))
    by_path = {mount['target']: mount for mount in mounts}
    staged, shared = by_path['/job-inputs'], by_path.get('/shared-project')
    aliases = mount_probe.project_aliases(mounts, staged, plan_args[0] if plan_args else '../../project')
    staged_marker = Path('/job-inputs/stage-marker').read_bytes().decode()
    project_marker = mount_probe.read_probe(Path('/shared-project/visibility-witness'))
    direct_host_path = mount_probe.read_probe(Path(project_host) / 'visibility-witness')
    proxy = os.environ.get('HTTPS_PROXY')
    mode = os.environ.get('FLEXCLUSTER_AMBIT_EGRESS_MODE')
    revision = os.environ.get('FLEXCLUSTER_AMBIT_EGRESS_REVISION')
    addresses = sorted({row[4][0] for row in socket.getaddrinfo(profile.EXTERNAL_SERVICE, 443,
                                                            type=socket.SOCK_STREAM)})
    object_url = workflow.source_url(workflow.read_manifest(manifest)[0][0])
    result = dict(rank=rank, host=socket.gethostname(), begin=before, mode=mode, proxy=proxy,
                  revision=revision, project_aliases=aliases, project_marker=project_marker,
                  direct_host_path=direct_host_path, mounts=raw_mounts, staged=staged, shared=shared,
                  netns_inode=os.stat('/proc/self/ns/net').st_ino,
                  mount_namespace_inode=os.stat('/proc/self/ns/mnt').st_ino, dns_addresses=addresses,
                  runtime_binds={name: os.environ.get(name) for name in ('APPTAINER_BIND', 'APPTAINER_BINDPATH')})
    try:
        if (mode, revision, proxy) != (want_mode, profile.FLEXCLUSTER_EGRESS_REVISION, profile.FLEXCLUSTER_EGRESS_PROXY):
            raise ValueError('scientific worker is missing its requested site policy')
        if 'ro' not in staged['mode'] or 'rw' not in by_path['/work']['mode'] or staged_marker != 'job-staged\n':
            raise ValueError('scientific worker received the wrong stage or output mount')
        if (aliases != (['/shared-project'] if selected.shared_project else []) or direct_host_path['visible']
                or (shared is not None) != selected.shared_project or (shared is not None and 'ro' not in shared['mode'])
                or project_marker['visible'] != selected.shared_project):
            raise ValueError('scientific worker received the wrong project view')
        result['probe'] = proxy_check(proxy, selected.external_service, object_url)
    except (OSError, ValueError) as error:
        result['error'] = str(error)
        raise
    finally:
        result['end'] = workflow.process_witness()
        workflow.write_json(work / f'view-{rank}.json', result)

    sources = json.loads(Path('/input-plan.json').read_bytes()) if route == 'mixed' else None
    if sources is not None and not selected.external_service and 'archive' in sources.values():
        raise ValueError('input plan cannot use worker archive access under the selected policy')
    workflow.worker(manifest, work, route, rank, ranks,
                    staged=Path('/job-inputs') if route in ('staged', 'mixed') else None,
                    shared=Path('/shared-project') if route in ('direct', 'mixed') and selected.shared_project else None,
                    sources=sources, measure_inputs=True)


if __name__ == '__main__':
    main()
