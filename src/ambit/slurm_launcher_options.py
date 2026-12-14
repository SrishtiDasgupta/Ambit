"""Decode the installed Slurm 25.05.3 client getopt_long tables up to the operand."""
from dataclasses import dataclass
import json
from pathlib import Path
import re

TABLES = json.loads(Path(__file__).with_name('slurm_25_05_options.json').read_bytes())


@dataclass
class ParsedOptions:
    table: dict
    seen: list
    operand: str | None

    def values(self, name: str) -> list:
        descriptor = self.table.get(name)
        return [v for code,v in self.seen if descriptor and code == descriptor[1]]


def parse_options(launcher: str, argv: list) -> ParsedOptions | None:
    table = TABLES.get(launcher)
    if not table or not argv or Path(argv[0]).name != launcher:
        return None
    names = table['long']
    short = {letter: len(colons) for letter,colons in re.findall(r'([^+:])(:*)',table['short'])}
    args = iter(argv[1:])
    seen = []
    for arg in args:
        if arg == '--':
            return ParsedOptions(names,seen,next(args,None))
        if arg == '-' or not arg.startswith('-'):
            return ParsedOptions(names,seen,arg)
        if arg.startswith('--'):
            key, equals, attached = arg[2:].partition('=')
            hits = {tuple(v) for n,v in names.items() if n.startswith(key)}
            if key in names:
                arity,code = names[key]
            elif key and len(hits)==1:
                arity,code = hits.pop()
            else:
                return None
            if equals and not arity:
                return None
            value = attached if equals else next(args,None) if arity==1 else None
            if arity==1 and value is None:
                return None
            seen.append((code,value))
        else:
            for i,letter in enumerate(arg[1:],2):
                arity=short.get(letter)
                if arity is None:
                    return None
                if arity:
                    value=arg[i:] or (next(args,None) if arity==1 else None)
                    if arity==1 and value is None:
                        return None
                    seen.append((ord(letter),value))
                    break
                seen.append((ord(letter),None))
    return ParsedOptions(names,seen,None)
