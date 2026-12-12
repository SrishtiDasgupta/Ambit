"""Cross-check the controller's submission-time limit against terminal accounting."""
from decimal import Decimal, InvalidOperation


def matches(job: dict, expected_minutes: int) -> bool:
    try:
        request, assignment, ceiling = job['submission_time_limit']
        assigned, maximum = Decimal(assignment), Decimal(ceiling)
        defaulted = request=='nil' or Decimal(request)==4294967294
        # Slurm can retain an over-limit user request while the job waits for
        # resources. A cancelled, never-allocated request received no execution.
        never_ran = (not defaulted and assigned > maximum and job.get('nodes')=='None assigned'
                     and job.get('slurm_start')=='None' and job.get('elapsed_raw')=='0'
                     and job.get('state','').split(' ',1)[0]=='CANCELLED')
        return (job['partition']=='ambit' and maximum==expected_minutes
                and (0 < assigned <= maximum or never_ran) and assigned==int(job['time_limit_raw'])
                and (assigned==maximum if defaulted else assigned==Decimal(request)))
    except (InvalidOperation,TypeError,ValueError,KeyError):
        return False
