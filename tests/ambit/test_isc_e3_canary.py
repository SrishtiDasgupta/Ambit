from src.ambit.isc_e1a_binding import argv_fields
from src.ambit.isc_e3_canary import LABEL, SPOOL, submission_argv


def test_e3_canary_parent_and_child_have_native_e1_identity():
    for role, parent in [('parent', ''), ('child', '15885')]:
        argv = submission_argv(role, parent)
        identity = argv_fields(tuple(argv))
        assert identity == dict(name=f'{LABEL}-{role}', command=str(SPOOL / f'{role}.sbatch'),
                                workdir=str(SPOOL), dependency=f'afterok:{parent}' if parent else None)
        assert argv_fields(tuple([*argv[:-1], '--exclusive', argv[-1]])) is None
