"""Freeze the Re=100 derivative of the retained cavity numerical contract."""

from hashlib import sha256
import json
from pathlib import Path
from textwrap import indent


FILES = Path('deploy/ansible/files')
BASE = Path('temp/ambit-cavity-re400-v01')
DESTINATION = Path('temp/ambit-cavity-re100-v01')
PARENTS = {
    'adapter.c': FILES / 'cavity_petsc_ex19_v01.c',
    'checker.py': Path('src/ambit/cavity_qualification.py'),
    'driver.py': FILES / 'cavity_fixed_v01.py',
    'petsc.options': FILES / 'cavity_petsc_options_v01.txt',
    'worker.py': FILES / 'cavity_worker_v01.py',
    'mount_probe.py': FILES / 'lammps_profile_worker_v01.py',
    'profile.py': Path('src/ambit/worker_execution_profiles.py'),
}


def replace_once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise ValueError(f'expected one versioned source anchor: {old}')
    return source.replace(old, new, 1)


def sources() -> dict[str, str]:
    data = {key: path.read_text() for key, path in PARENTS.items()}
    data['adapter.c'] = replace_once(data['adapter.c'], 'user.lidvelocity == 400.0', 'user.lidvelocity == 100.0')
    data['adapter.c'] = replace_once(data['adapter.c'], r'\"lid\":400', r'\"lid\":100')
    data['adapter.c'] = replace_once(data['adapter.c'], 'grid <= 513', 'grid <= 129')
    data['checker.py'] = replace_once(data['checker.py'], 'LID = 400.0', 'LID = 100.0')
    data['checker.py'] = replace_once(data['checker.py'], '(17, 33, 65, 129, 257, 513)', '(17, 33, 65, 129)')
    data['petsc.options'] = replace_once(data['petsc.options'], '-lidvelocity 400\n', '-lidvelocity 100\n')
    driver = data['driver.py']
    start = driver.index("group = Path(data['scope'])")
    end = driver.index("user = pwd.getpwnam('user_srishti')", start)
    data['driver.py'] = driver[:start] + "if data['scope'] is not None:\n" + indent(driver[start:end], '    ') + driver[end:]
    data['reference.csv'] = (FILES / 'cavity_ghia_re100_v01.csv').read_text()
    data['screen.py'] = (FILES / 'cavity_re100_screen_v01.py').read_text()
    return data


def main() -> None:
    image = 'a603452f44502f82bf92e295d137df8f8bfbab522f04c628c7fd3d32871f9cd4'
    reports = sorted(BASE.glob('preflight-re100-001-*.json'))
    capacity = {}
    for path in reports:
        data = json.loads(path.read_bytes())
        filesystems = {line.split()[-1]: int(line.split()[-3]) for line in data['stdout'].splitlines()
                       if line.startswith(('/dev/', '10.')) and len(line.split()) == 6}
        if data['rc'] or image not in data['stdout'] or filesystems['/'] < 536870912 or filesystems['/nfshome'] < 67108864:
            raise ValueError(f'current free-space or image gate failed on {data["host"]}')
        capacity[data['host']] = dict(free_bytes=filesystems, preflight_sha256=sha256(path.read_bytes()).hexdigest())
    hosts = ['white-lion-login', *(f'white-lion-node{i}' for i in range(4, 8))]
    if set(capacity) != set(hosts):
        raise ValueError('missing current capacity receipts')
    paper = sha256((BASE / 'ghia-1982.pdf').read_bytes()).hexdigest()
    if paper != '1d76e4636d24d0fad41c7bdb5ed383e9b224b0bfe3aa0317ce7dfc50619f2d93':
        raise ValueError('unexpected Table I paper digest')
    data = sources()
    pins = {key: sha256(value.encode()).hexdigest() for key, value in data.items()}
    plan = dict(version='ambit-cavity-re100-v01', source_pins=pins,
                parent_source_pins={key: sha256(path.read_bytes()).hexdigest() for key, path in PARENTS.items()},
                selected_grids=[17, 33, 65, 129], reynolds=100, lid=100, grashof=0, prandtl=1,
                centreline_max_error=0.02, residual_l2_limit=1e-7, paper_sha256=paper, image_sha256=image,
                reference='Ghia et al. Table I, Re=100, page 398, 15 interior points',
                pet_sc_release='3.24.4', upstream_build_job='14819',
                original_link_sha256=sha256((BASE / 'link-002.json').read_bytes()).hexdigest(),
                worker_profile='D', observer='ordinary Slurm workflow with no AMBIT recorder activation',
                allocation=dict(nodes=hosts[1:], ranks=8, cpus_per_rank=1, minutes=10, memory_mb_per_node=3072),
                capacity=capacity, seed_rule='first adjacent converged miss and pass, followed by one staged warm repeat')
    DESTINATION.mkdir(mode=0o700)
    for name, content in data.items():
        (DESTINATION / name).write_text(content)
        (DESTINATION / name).chmod(0o400)
    path = DESTINATION / 'plan.json'
    path.write_text(json.dumps(plan, sort_keys=True, indent=2) + '\n')
    path.chmod(0o400)


if __name__ == '__main__':
    main()
