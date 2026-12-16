"""Validate Bash export -p declarations without evaluating or rewriting them."""
from pathlib import Path
import re

NAME = re.compile(rb'declare -x ([A-Za-z_][A-Za-z_0-9]*)')


def validate(data):
    pos = 0
    line = 1

    def reject(reason):
        raise ValueError(f'saved.env line {line}: {reason}')

    if not data:
        reject('empty export listing')
    while pos < len(data):
        match = NAME.match(data, pos)
        if not match:
            reject('expected a Bash declare -x variable declaration')
        name = match[1].decode()
        pos = match.end()
        if data[pos:pos+1] == b'=':
            pos += 1
            if data.startswith(b"$'", pos):
                quote = ord("'")
                pos += 2
            elif data.startswith(b'"', pos):
                quote = ord('"')
                pos += 1
            else:
                reject(f'{name}: expected a Bash-quoted literal value')
            while pos < len(data):
                c = data[pos]
                pos += 1
                if c == quote:
                    break
                if c == 0:
                    reject(f'{name}: embedded NUL')
                if c == 92:
                    if pos == len(data):
                        reject(f'{name}: incomplete escape')
                    c = data[pos]
                    pos += 1
                elif quote == 34 and c in (36, 96):
                    reject(f'{name}: unescaped shell expansion inside double quotes')
                line += c == 10
            else:
                reject(f'{name}: unterminated quoted value')
        if data[pos:pos+1] != b'\n':
            reject(f'{name}: expected end of declaration; trailing syntax or missing newline')
        pos += 1
        line += 1


if __name__ == '__main__':
    validate(Path('saved.env').read_bytes())
