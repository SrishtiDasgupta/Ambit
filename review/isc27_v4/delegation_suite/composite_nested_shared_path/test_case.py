import importlib.util
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent

def test_three_foreground_calls_and_child_barrier():
    spec=importlib.util.spec_from_file_location('composite_fixture',HERE/'fixtures.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    rows=module.cases('composite_nested_shared_path',Path('/mnt/test'),dict(A='a',B='b',C='c'),None)
    assert [r[0] for r in rows]==['a','b','c']
    assert 'nested-complete.ack' in rows[1][1]
    assert all(not opts.get('background') for _,_,opts in rows)
    for script in ('workflow.sh','prod.sh','analyse.sh','capture.sh'):
        subprocess.run(['bash','-n',HERE/script],check=True)
