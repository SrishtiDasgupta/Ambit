"""Allow the shell to source only literal assignments from the batch environment."""
import re
from pathlib import Path

def validate(data):
    lines=data.splitlines()
    if not lines or not all(re.fullmatch(rb'[A-Za-z_][A-Za-z_0-9]*=[A-Za-z0-9_./:=,+%@-]*',line) for line in lines):
        raise ValueError('saved environment contains a non-literal shell assignment')

if __name__=='__main__':
    validate(Path('saved.env').read_bytes())
