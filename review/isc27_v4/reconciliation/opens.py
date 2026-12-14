"""Time repeated warm file opens inside one short Slurm control."""
import json
import os
import sys
from time import perf_counter_ns

samples=[]
for batch in range(5):
    start=perf_counter_ns()
    for i in range(200):
        os.close(os.open(sys.argv[1],os.O_RDONLY))
    samples.append((perf_counter_ns()-start)/200)
print(json.dumps(dict(opens=1000,ns_per_open_close=samples)))
