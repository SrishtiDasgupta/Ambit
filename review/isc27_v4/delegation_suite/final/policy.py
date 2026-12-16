"""Decode the dedicated partition and account's actual scheduler limits."""
def site_policy(text):
    partition={}
    node={}
    select=None
    assoc=[]
    for line in text.splitlines():
        if line.startswith(('PartitionName=','NodeName=')):
            fields=dict(f.split('=',1) for f in line.split() if '=' in f)
            if fields.get('PartitionName')=='ambit':partition=fields
            if fields.get('NodeName')=='white-lion-node1':node=fields
        elif line.split('=',1)[0].strip()=='SelectType':
            select=line.split('=',1)[1].strip()
        elif '|' in line:
            cols=line.split('|')
            if len(cols)>=9 and cols[1:4]==['user_srishti','ambit-campaign','ambit']:
                assoc.append(cols)
    if len(assoc)!=1 or assoc[0][4]!='3' or select!='select/cons_tres' or partition.get('State')!='UP':
        raise ValueError('unverified three-job limit or partition')
    if partition.get('OverSubscribe') not in ('NO','YES') or int(node.get('CPUEfctv','0'))<2 or int(node.get('RealMemory','0'))<256:
        raise ValueError('node1 cannot accommodate two one-core 128 MiB jobs')
    return dict(limit=3,partition='ambit',sharing=partition['OverSubscribe'],selection=select,
                cores=int(node['CPUEfctv']),real_memory_mib=int(node['RealMemory']))
