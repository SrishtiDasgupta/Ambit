"""Verify the submitted, assigned and accounted wall time on the unlimited partition."""
from decimal import Decimal, InvalidOperation


def matches(job: dict, cohort_limit: int | str = "UNLIMITED") -> bool:
    infinite = Decimal(4294967295)
    try:
        request, assignment, ceiling = job['submission_time_limit']
        assigned = Decimal(assignment)
        defaulted = request == 'nil' or Decimal(request) == 4294967294
        if cohort_limit != "UNLIMITED":
            return (job['partition']=='ambit' and Decimal(ceiling)==cohort_limit and 0 < assigned <= cohort_limit
                    and Decimal(job['time_limit_raw'])==assigned)
        expected = infinite if defaulted else Decimal(request)
        raw = job['time_limit_raw']
        accounted = infinite if raw == 'UNLIMITED' else Decimal(raw)
        return (job['partition'] == 'ambit' and Decimal(ceiling) == infinite
                and 0 < assigned <= infinite and assigned == expected == accounted)
    except (InvalidOperation, TypeError, KeyError, ValueError):
        return False


def ceiling_verdict(job: dict, ceiling: int) -> str:
    """Distinguish a demonstrated policy violation from incomplete accounting."""
    try:
        effective = Decimal(job['time_limit_raw']) if job['time_limit_raw']!='UNLIMITED' else Decimal('Infinity')
        if effective>ceiling:
            return 'setup deviation'
        _,assigned,active = job['submission_time_limit']
        assigned,active=Decimal(assigned),Decimal(active)
        if effective>ceiling or assigned>ceiling or active!=ceiling or job['partition']!='ambit':
            return 'setup deviation'
        if effective==assigned and assigned>0:
            return 'within ceiling'
    except (InvalidOperation,KeyError,ValueError,TypeError):
        pass
    return 'ceiling unverified'
