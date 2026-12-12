"""Reproduce the Round 2 comparison categories for each Round 3 view and question."""
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

here = Path(__file__).parent
columns = ['agree', 'AMBIT only', 'view only', 'conflicting', 'both unknown', 'unresolved_pair', 'N/A']
resolved = {'resolved', 'declared'}
with (here/'agreement.csv').open('w', newline='') as stream:
    writer = csv.writer(stream)
    writer.writerow(['trial', 'question', 'view', 'units', *columns])
    for slot in sorted(here.parent.glob('h-v4-*-03')):
        units = defaultdict(dict)
        for row in json.loads((slot/'reader.json').read_bytes())['questions']['rows']:
            units[row['question'], tuple(row['unit'])][row['view']] = row
        counts = defaultdict(Counter)
        for (question, _), views in units.items():
            for view in ('V1','V2','V3','V4'):
                value = views[view]
                if value['label'] == 'not_applicable':
                    category = 'N/A'
                elif views['AMBIT']['label'] in resolved:
                    category = value['agreement'] if value['label'] in resolved else 'AMBIT only'
                else:
                    category = 'view only' if value['label'] in resolved else 'both unknown'
                assert category in columns
                counts[question,view][category] += 1
        for n in range(1,9):
            for view in ('V1','V2','V3','V4'):
                c = counts['Q'+str(n),view]
                writer.writerow([slot.name,'Q'+str(n),view,sum(c.values()),*[c[k] for k in columns]])
