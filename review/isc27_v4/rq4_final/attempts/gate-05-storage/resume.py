"""Re-enter the frozen gate loop at the pre-dispatch storage stop."""
import ast
import json
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(here))
import followup

def main():
    followup.run('shasum', '-a', '256', '-c', here/'followup.sha256')
    plan = json.loads((here/'assignment.json').read_bytes())
    completed = {width: 0 for width in (1, 2, 3, 4, 8)}
    for index, width in enumerate(plan['gate_waves'][:4], 1):
        path = here/'results/gates'/f'wave-{index:02}-{width}'/'results.json'
        published = subprocess.check_output(['git', 'show', 'refs/remotes/private/isc27-v4-scenarios:'+str(path.relative_to(followup.REPO))],cwd=followup.REPO)
        assert path.read_bytes() == published
        assert json.loads(published)['width'] == width
        completed[width] += 1
    assert plan['gate_waves'][4] == 8
    assert not (here/'results/gates/wave-05-8').exists()
    source = here/'followup.py'
    function = next(n for n in ast.parse(source.read_bytes()).body if isinstance(n, ast.FunctionDef) and n.name == 'execute')
    start = next(i for i, n in enumerate(function.body) if isinstance(n, ast.For) and isinstance(n.target, ast.Tuple) and n.target.elts[-1].id == 'width')
    # Preserve the frozen gate loop, stop rules, fallback and final report.
    body = function.body[start:]
    body[0].body.insert(0, ast.parse('if i <= 4: continue').body[0])
    program = ast.fix_missing_locations(ast.Module(body=body, type_ignores=[]))
    scope = dict(vars(followup), plan=plan, completed=completed, fallback=False)
    exec(compile(program, str(source), 'exec'), scope)

if __name__ == '__main__':
    main()
