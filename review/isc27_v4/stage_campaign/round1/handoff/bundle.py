"""Build the controller's deterministic private zip, including nested packages."""
import ast
from importlib.util import resolve_name
from pathlib import Path
import sys
import zipfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
OPTION = HERE.parent.parent/'option_b'


def build(target: Path) -> None:
    sources = {name: OPTION/name for name in ('entry.py', 'placement.py')}
    pending = ['src.ambit.isc_campaign_shell_agent']
    seen = set()
    while pending:
        module = pending.pop()
        if module in seen or not (module == 'src' or module.startswith('src.ambit')):
            continue
        seen.add(module)
        base = REPO.joinpath(*module.split('.'))
        path = base/'__init__.py' if base.is_dir() else base.with_suffix('.py')
        if not path.is_file():
            continue
        sources[str(path.relative_to(REPO))] = path
        parent = module.rpartition('.')[0]
        if parent:
            pending.append(parent)
        package = module if path.name == '__init__.py' else parent
        for node in ast.walk(ast.parse(path.read_bytes())):
            if isinstance(node, ast.Import):
                pending.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                name = resolve_name('.'*node.level + (node.module or ''), package)
                pending.append(name)
                pending.extend(name+'.'+alias.name for alias in node.names)
    with zipfile.ZipFile(target, 'x') as out:
        for name, path in sorted(sources.items()):
            member = zipfile.ZipInfo(name)
            member.compress_type = zipfile.ZIP_DEFLATED
            out.writestr(member, path.read_bytes())


if __name__ == '__main__':
    build(Path(sys.argv[1]))
