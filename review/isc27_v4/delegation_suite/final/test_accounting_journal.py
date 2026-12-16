import re
from pathlib import Path

def test_controller_submission_formats():
    play=Path(__file__).resolve().parents[2]/'stage_campaign/final_freeze/e2e/accounting.yml'
    pattern=play.read_text().split("regex_findall('",1)[1].split("')",1)[0]
    journal=("_slurm_rpc_allocate_resources JobId=17104 NodeList=(null)\n"
             "_slurm_rpc_submit_batch_job: JobId=17105 InitPrio=1\n"
             "_slurm_rpc_kill_job: REQUEST_KILL_JOB JobId=17104 uid 39200065")
    assert re.findall(pattern,journal)==['17104','17105']
