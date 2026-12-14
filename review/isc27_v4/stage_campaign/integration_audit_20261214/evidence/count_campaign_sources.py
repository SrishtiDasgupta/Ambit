import ast,json,re,hashlib,subprocess
from pathlib import Path
base=Path('src/ambit'); sensor=base/'sensors'; p=sensor/'process_lifecycle'; f=sensor/'filesystem'; n=sensor/'network'; s=base/'slurm_spank'
roots=[p/name for name in ['process_lifecycle_v01.bpf.c','collector_main_v01.c','readiness_v01.c','collector_v01.c','linux_metadata_system_provider_v01.c','linux_metadata_system_v01.c','linux_metadata_v01.c','metadata_v01.c','bpf_runtime_v01.c','bpf_load_v01.c','decoder_v01.c','health_builder_v01.c','stream_writer_v01.c','control_jsonl_v01.c','event_jsonl_v01.c','json_writer_v01.c','successful_exec_identity_v01.bpf.c','successful_exec_collector_v01.c','calibration_cgroup_id_v01.c']]
roots += [f/name for name in ['filesystem_open_v01.bpf.c','filesystem_collector_v01.c','filesystem_runtime_v01.c','filesystem_bpf_load_v01.c']]
roots += [n/name for name in ['network_socket_shutdown_v03.bpf.c','network_socket_shutdown_collector_v03.c','network_dns_dynamic_v02.bpf.c','network_dns_dynamic_collector_v02.c']]
roots += [s/name for name in ['observer_v01.c','observer_notice_v01.c','launcher_receipt.c']]
seen=set();todo=roots[:]
while todo:
    x=todo.pop()
    if x in seen:continue
    assert x.is_file(),x
    seen.add(x)
    for name in re.findall(r'^\s*#\s*include\s*"([^"]+)"',x.read_text(),re.M):
        y=x.parent/name
        if y.is_file():todo.append(y)
cnative=seen
seeds=['isc_campaign_v4_launcher','isc_campaign_shell_agent','isc_campaign_call_witness','isc_campaign_trial_lifecycle','isc_campaign_shell_site','isc_campaign_pinned_plugin','isc_campaign_provider_proxy','hermes_science_trial','isc_campaign_v4_normalize','isc_campaign_v4_analysis','isc_scope_e1_live','isc_f23_prolog','slurm_observer_capture','slurm_observer_service']
seen=set();todo=[base/(x+'.py') for x in seeds]
while todo:
    x=todo.pop()
    if x in seen or not x.is_file():continue
    seen.add(x)
    for node in ast.walk(ast.parse(x.read_text())):
        names=[]
        if isinstance(node,ast.ImportFrom):
            if node.level:
                origin=x.parent
                for _ in range(node.level-1):origin=origin.parent
                if node.module:origin=origin.joinpath(*node.module.split('.'))
                names=[origin,*[origin/name.name for name in node.names]]
            elif node.module and node.module.startswith('src.ambit'):
                origin=Path(*node.module.split('.'));names=[origin,*[origin/name.name for name in node.names]]
        elif isinstance(node,ast.Import):names=[Path(*i.name.split('.')) for i in node.names if i.name.startswith('src.ambit')]
        for y in names:
            if y.with_suffix('.py').is_file():todo.append(y.with_suffix('.py'))
            elif (y/'__init__.py').is_file():todo.append(y/'__init__.py')
def rows(paths):return {str(p):dict(lines=len(p.read_bytes().splitlines()),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(paths)}
r=dict(revision=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),method='Physical lines including comments and blanks. C: selected DEFAULT translation units plus recursively included local C/headers; conditional branches counted, vendor/generated headers excluded. Python: static local import closure from named campaign/capture/composition entrypoints, including optional imports; excludes Hermes dependencies, tests, and review orchestration.',native_roots=[str(x) for x in roots],python_seeds=seeds,native=rows(cnative),python=rows(seen))
Path('temp/campaign-code-size.json').write_text(json.dumps(r,indent=2)+'\n')
for key in ['native','python']:
 print(key,len(r[key]),sum(x['lines'] for x in r[key].values()))
print('C/BPF .c only',sum(v['lines'] for k,v in r['native'].items() if k.endswith('.c')))
