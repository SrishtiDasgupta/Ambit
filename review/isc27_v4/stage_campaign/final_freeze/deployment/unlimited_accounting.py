"""Verify the submitted, assigned and accounted wall time on the unlimited partition."""
from decimal import Decimal, InvalidOperation


def matches(job: dict, cohort_limit: int | str = "UNLIMITED") -> bool:
    infinite = Decimal(4294967295)
    try:
        request, assignment, ceiling = job['submission_time_limit']
        assigned = Decimal(assignment)
        defaulted = request == 'nil' or Decimal(request) == 4294967294
        if cohort_limit != "UNLIMITED":
            return (job['partition']=='ambit' and assigned==Decimal(ceiling)==cohort_limit
                    and int(job['time_limit_raw'])==cohort_limit and (defaulted or Decimal(request)==assigned))
        expected = infinite if defaulted else Decimal(request)
        raw = job['time_limit_raw']
        accounted = infinite if raw == 'UNLIMITED' else Decimal(raw)
        return (job['partition'] == 'ambit' and Decimal(ceiling) == infinite
                and 0 < assigned <= infinite and assigned == expected == accounted)
    except (InvalidOperation, TypeError, KeyError, ValueError):
        return False
