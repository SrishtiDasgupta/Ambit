"""Publish measured cost only after all fresh output digests match the locked ledger."""
import csv
from collections import Counter
import gzip
import json
from gr4j_extension import OUT, LEDGER, table
from validate_final import csv_rows

def main():
    timings=json.loads((OUT/'measurements.json').read_bytes())
    totals=csv_rows('cost.csv')
    assert [r['slot'] for r in timings]==[r['slot'] for r in totals]==[r['slot'] for r in LEDGER]
    for measured,source,r in zip(timings,LEDGER,totals):
        assert measured['sha256']==source['sha256']
        assert measured['composer_wall_ns']>0 and measured['composer_process_peak_kib']>0
        r.update(composer_wall_s=measured['composer_wall_ns']/1e9,composer_peak_rss_bytes=measured['composer_process_peak_kib']*1024,
                 replay_sha256=source['sha256'],reason='fresh process; peak RSS through end of normalize')
    table('measured-cost.csv',totals)
    with gzip.open(OUT/'verdicts.jsonl.gz') as new, gzip.open(OUT/'original-verdicts.jsonl.gz') as original:
        for i,j in zip(new,original,strict=True):
            left,right=map(json.loads,(i,j))
            assert all(right[k]==v for k,v in left.items())
    print('validated',len(totals),'fresh composer measurements and every original verdict')

if __name__=='__main__':main()
