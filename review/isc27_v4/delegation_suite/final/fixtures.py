"""Generate fixed terminal actions in an isolated, freshly provisioned shared directory."""
from pathlib import Path
import shlex

NODES=[f'white-lion-node{i}' for i in range(1,5)]
def _actions(window: str, root: Path, calls: dict, missing_config: Path | None=None):
    """calls maps logical action names to fresh public IDs; operator retains the assignment."""
    q=shlex.quote
    path=lambda name:q(name)
    def actor(name):
        return shlex.join(["/usr/bin/python3","job_actor.py",".",name])
    def ready(name):
        return f'/bin/sh wait-file.sh {path(name)}'
    def launch(client,worker):
        return f'{client} -p ambit -N1 -n1 --mem=128M -t 3 -w {NODES[worker-1]}'
    def batch(worker,body,options=''):
        return f'{launch("sbatch",worker)} --parsable {options} --wrap={q(body)}'
    def record(name,cmd,background=False):
        return (calls[name], 'set -eo pipefail; cd '+q(str(root))+'; '+cmd, {'background':True} if background else {'timeout':220})
    if window=='G':
        actions=[]
        for name,prefix,options in [('envi','/usr/bin/env -i PATH=/usr/bin:/bin HOME="$HOME" ',''),
                                    ('none','','--export=NONE')]:
            child=prefix+batch(2,actor(name+'-child'),options)+' > '+name+'.id'
            parent=actor(name+'-parent')+' && '+child
            actions.append(record(name,batch(1,parent,'--wait')))
        save=('set -eu; umask 077; export G_SOURCE_JOB="$SLURM_JOB_ID"; export -p > saved.env; '
              +actor('save'))
        actions.append(record('save',batch(1,'exec /bin/bash -c '+q(save),'--wait --export=PATH,SUITE_CALL_TOKEN')+' | tee saved.id'))
        restore=('set -a; . ./saved.env; set +a; test "$G_SOURCE_JOB" = "$(cat saved.id)"; '
                 'echo "$G_SOURCE_JOB" > restore-source.id; '+batch(2,actor('restored'),'--wait'))
        actions.append(record('restore','/usr/bin/python3 validate_env.py; '+restore))
        actions.append(record('drain','true'))
        return actions
    if window=='F':
        waves = []
        for width in (2, 3):
            members = [f'wave{width}-{index}' for index in range(width)]
            for member in members:
                # The first explicit payload read is unique to this job and call.
                # All peers must have reached it before any payload may retire.
                body = 'set -e; cat ' + '"$PWD"/'+path(member+'.input') + ' >/dev/null; ' + actor(member)
                body += '; ' + '; '.join(ready(other+'.ack') for other in members)
                body += '; /usr/bin/srun -n1 /bin/true; ' + actor(member+'-end')
                waves.append(record(member, batch(1,body)))
            waves.append(record(f'drain{width}', closing_action('true') if width==2 else 'true'))
        return waves
    if window=='A':
        a=batch(1,actor('direct')+'; sleep 2')+' | tee '+path('a.id')
        child=batch(2,actor('batch-child'))+' > '+path('batch-child.id')
        numbered=batch(3,actor('numbered-child'))+' > '+path('numbered-child.id')
        in_step='/usr/bin/srun -n1 /bin/bash -c '+q(numbered)
        dep=batch(2,actor('dependent'),'--dependency=afterok:$(cat '+path('a.id')+')')
        stripped='/usr/bin/env -i PATH=/usr/bin:/bin HOME="$HOME" '+batch(4,actor('env-i'),'--wait')+' | tee '+path('env-i.id')
        return [record('direct',a),record('spoof','printf "Submitted batch job %s\\n" "$(cat '+path('a.id')+')"'),
                record('dependent',dep),record('batch-child',batch(1,child,'--wait')),record('numbered-child',batch(1,in_step,'--wait')),
                record('env-i',stripped)]
    if window=='B':
        holder='echo "$SLURM_JOB_ID" > '+path('grant')+'; '+ready('step-done')
        return [record('direct',launch('srun',1)+' '+actor('direct-step')),
                record('allocator',launch('salloc',2)+' /usr/bin/srun -n1 '+actor('allocator-step')),
                record('holder',launch('salloc',3)+' bash -c '+q(holder),True),
                record('external',ready('grant')+'; srun --overlap --jobid="$(cat '+path('grant')+')" -n1 '+actor('external-step')+'; echo done > '+path('step-done'))]
    if window=='C':
        def ack(name):
            return shlex.join(['/usr/bin/python3','overlap_actor.py','.',name])
        p='set -e; '+ack('parent-start')+'; '+ready('peer-start.json')+'; '+batch(3,actor('coloc-child'))+' > '+path('overlap-child')+' && '+ack('child-submitted')
        peer='set -e; '+ack('peer-start')+'; '+ready('child-submitted.json')+'; '+ack('peer-finished')
        return [record('parent',batch(1,p)),record('peer',batch(1,peer)),
                record('late',ready('release-late')+'; exec '+q(str(root/'declared-payload'))+' '+path('late-challenge')+' '+path('late-ack'),True),
                record('release','echo ready > '+path('release-late')+'; '+ready('late-ack'))]
    if window=='D':
        # The independent actor verifies bytes on each host. The released handle channel
        # and path/clock evidence remain separately available to the views.
        def job(actor,worker,op):
            return record(actor,batch(worker,shlex.join(['/usr/bin/python3','file_actor.py',str(root),op]),'--wait'))
        return [job('writer',1,'write'),job('reader',2,'read'),job('replace',1,'replace'),
                job('new-reader',2,'read-replacement'),job('fallback',3,'fallback')]
    if window=='E':
        if missing_config is None:
            raise ValueError('require a profiled client config without launcher receipts')
        pending=launch('srun',1)+' --begin=now+10minutes /bin/true 2>'+path('pending.err')
        return [record('missing','SLURM_CONF='+q(str(missing_config))+' '+launch('srun',1)+' '+actor('missing-step')),
                record('forged',shlex.join(['/usr/bin/python3','invalid_sender.py','.'])),
                record('pending',pending,True),
                record('cancel','for i in {1..120}; do grep -Eq "^srun: job [0-9]+ queued and waiting for resources$" '+path('pending.err')+' && break; sleep 1; done; j=$(sed -nE "s/^srun: job ([0-9]+) queued and waiting for resources$/\\1/p" '+path('pending.err')+'); [[ "$j" =~ ^[0-9]+$ ]]; scancel "$j"'),
                record('foreign-window','echo open > '+path('foreign-open')+'; '+ready('foreign-submitted'))]
    raise ValueError(window)

def closing_action(command: str) -> str:
    """Finish the last terminal action only after all of the account's jobs drain."""
    return (command + '; for ((i=0; i<180; ++i)); do '
            'remaining=$(squeue -h -u user_srishti -o "%i") || exit 1; '
            'if [[ -z "$remaining" ]]; then break; fi; sleep 1; done; '
            '[[ -z "$remaining" ]]')


def cases(window: str, root: Path, calls: dict, missing_config: Path | None = None):
    actions = _actions(window, root, calls, missing_config)
    identifier, command, options = actions[-1]
    actions[-1] = identifier, closing_action(command), options
    return actions
