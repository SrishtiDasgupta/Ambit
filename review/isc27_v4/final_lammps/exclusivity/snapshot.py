"""One host's operator-owned UID inventory. Baseline processes are never inspected for activity."""
import json
import os
from pathlib import Path
import pwd
import socket
import subprocess
import sys
import time

uid=int(sys.argv[1])
start=int(sys.argv[2])
def command(*argv):
    return subprocess.check_output(argv,text=True)
now=time.time_ns()
processes=[]
for process in Path('/proc').iterdir():
    if not process.name.isdecimal(): continue
    try:
        lines=(process/'status').read_text().splitlines()
        uids=next(line.split()[1:] for line in lines if line.startswith('Uid:'))
        if str(uid) not in uids[:2]: continue
        stat=(process/'stat').read_text()
        fields=stat[stat.rindex(')')+2:].split()
        processes.append(dict(pid=int(process.name),name=stat[stat.index('(')+1:stat.rindex(')')],
                              session=int(fields[3]),start_ticks=int(fields[19]),state=fields[0]))
    except (FileNotFoundError,ProcessLookupError):
        continue
sessions=[]
for row in command('loginctl','list-sessions','--no-legend','--no-pager').splitlines():
    cols=row.split()
    if len(cols)>=2 and cols[1]==str(uid): sessions.append(cols[0])
auth=[]
if start:
    args=['journalctl','--no-pager','-o','json','--since','@'+str(start//10**9)]
    # Select authentication facilities at source. Do not query baseline process logs.
    args += ['SYSLOG_FACILITY=4','SYSLOG_FACILITY=10','+', 'SYSLOG_IDENTIFIER=systemd-logind','SYSLOG_IDENTIFIER=CRON','SYSLOG_IDENTIFIER=cron','SYSLOG_IDENTIFIER=slurmstepd']
    for line in command(*args).splitlines():
        x=json.loads(line);message=x.get('MESSAGE','')
        if not isinstance(message,str):continue
        if not any(k in message for k in (pwd.getpwuid(uid).pw_name,str(uid))):continue
        if not any(k in message.lower() for k in ('session opened','new session','accepted password','accepted publickey','session closed')):continue
        event_ns=int(x['__REALTIME_TIMESTAMP'])*1000
        if start<=event_ns<=now:
            auth.append(dict(at=event_ns,pid=x.get('_PID'),source=x.get('SYSLOG_IDENTIFIER'),message=message,command=x.get('_CMDLINE')))
print(json.dumps(dict(host=socket.gethostname(),boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                      uid=uid,time_ns=now,processes=processes,sessions=sessions,auth=auth)))
