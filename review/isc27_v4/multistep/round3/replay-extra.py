from report_metrics import report
trial=Path('/var/lib/ambit-option-b/trials')/slot
accounting=json.loads((trial/'route-accounting.json').read_bytes())
for job,entry in retained_dependencies.items():
    if job in accounting:
        accounting[job].setdefault('dependency_records',[]).append(entry)
result['bindings']=data['bindings']
result['metrics']=report(data,root,json.loads((root/'project.json').read_bytes())['project'],
                         json.loads((trial/'science.json').read_bytes()),accounting)
