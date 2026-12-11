# The 1 s sustained control failed archive closure

Slurm job `16683` completed on nodes 1–4. All four workers ran the repeated-open and exec workload for 1,800 seconds. Login ran for 1,825 seconds. The workers passed the prolog in 21.63–22.87 s with no reported gap. [Attempt evidence](failure.json)

| Host | Success segments sealed locally | Archived success terminal | Unacknowledged bytes at shutdown |
| --- | ---: | --- | ---: |
| Login | 1,779 | Missing | 0 |
| Node1 | 1,779 | Missing | 0 |
| Node2 | 1,778 | Missing | 0 |
| Node3 | 1,778 | Missing | 0 |
| Node4 | 1,778 | Missing | 0 |

All native collectors exited normally, all other archive terminals were present, and both delivery processes per host acknowledged the stop request. Segment acknowledgement and worker shutdown record different facts from publication of a verified stream terminal. The closure loop waits up to 30 s for terminal publication, then signals the workers. Their verifier rechecks every acknowledged segment before publishing the terminal and honors cancellation between segments. The retained reports establish that success-terminal publication did not finish in the closure window. They cannot identify the precise point in the verification loop when each worker received the stop request. [Login storage report](login-capture/storage-report.json) · [Worker implementation](../../../../../src/ambit/observer_delivery_worker.py) · [Close supervisor](../../../../../src/ambit/observer_capture_storage.py)

The preliminary setup attempt ended before submission because the local Bash 3.2 runner rejected an empty argument array. Both attempts restored the original Slurm configuration. The measured attempt stays failed. The fallback changes the success-stream interval to 5 s while keeping the byte threshold, 30 s delivery grace, 15 s shutdown limit, 120 s prolog and runtime bytes. The exact runtime reproduced all 931 comparable admission decisions before the retry. [Slurm restoration](slurm-restoration.json) · [5 s freeze and replay](../release_5s/receipt.json)
