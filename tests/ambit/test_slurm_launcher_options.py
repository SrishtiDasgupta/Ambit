from src.ambit.isc_launcher_guard import launcher_input
from src.ambit.slurm_launcher_options import parse_options


def test_sbatch_operand_after_complete_or_abbreviated_dependency():
    for flags in (['--depend=afterok:16941'],['--dep','afterok:16941'],['-dafterok:16941']):
        args=['sbatch',*flags,'prod.sbatch','--dependency=afterok:42']
        parsed=parse_options('sbatch',args)
        assert parsed.values('dependency')==['afterok:16941']
        op=dict(ordinal=4,path='/project/prod.sbatch',requested='prod.sbatch',object=[1,2,3],flags=0)
        assert launcher_input(dict(filename='/usr/bin/sbatch',argv=args,accounting_workdir='/project',opens=[op]))==4


def test_ambiguous_and_optional_options():
    assert parse_options('sbatch',['sbatch','--de=afterok:3','x']) is None
    assert parse_options('sbatch',['sbatch','--exclusive','x']).operand=='x'
    assert parse_options('sbatch',['sbatch','--bad','x']) is None
    assert parse_options('srun',['srun','-Qn2','--','app']).operand=='app'
    assert parse_options('sbatch',['sbatch','--dependency']) is None
