"""Validate the composite's foreground calls in one authenticated login boot."""
def validate(rows,calls,login_boot,trial):
    header=rows[0]
    calls=set(calls)
    if (header.get('record')!='enroll' or not login_boot or header.get('boot')!=login_boot
            or header.get('trial')!=trial or header.get('host')!='white-lion-login'
            or rows[-1].get('record')!='closed' or rows[-1].get('complete') is not True
            or rows[-1].get('controller_rc')!=0):
        raise ValueError('incomplete or inconsistent journal enrollment and closure')
    groups={call:[] for call in calls}
    for seq,row in enumerate(rows[1:-1],1):
        event=row.get('event',{})
        if (row.get('record')!='event' or event.get('seq')!=seq or
                (row.get('sender_pid'),row.get('sender_uid'))!=(header['pid'],header['uid']) or
                any(record.get(field,login_boot)!=login_boot for record in (row,event) for field in ('boot','boot_id'))):
            raise ValueError('journal sender, boot or sequence mismatch')
        if event.get('kind')=='finish' and seq==len(rows)-2:continue
        if event.get('call') not in calls:raise ValueError('unexpected journal call')
        groups[event['call']].append(event)
    if rows[-2].get('event',{}).get('kind')!='finish':raise ValueError('missing journal finish')
    for call,events in groups.items():
        kinds=[e.get('kind') for e in events]
        if kinds not in (['dispatch','executor','hermes-return'],['dispatch','executor','executor','hermes-return']):
            raise ValueError('invalid call boundaries '+call)
        start,*workers,end=events
        roles=[e.get('role') for e in workers]
        if sorted(roles)!=sorted(['foreground']+(['session_init'] if len(workers)==2 else [])):
            raise ValueError('invalid executor roles '+call)
        if any(e.get('request')!=start['request'] or type(e.get('pid'))!=int or e['pid']<=0 or
               not start['boot_ns']<=e['begin']<=e['boot_ns']<=end['boot_ns'] for e in workers) or end['request']!=start['request']:
            raise ValueError('executor outside authenticated call '+call)
