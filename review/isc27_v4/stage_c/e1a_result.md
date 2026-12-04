# E1a live scheduler qualification

The fixed login job 15246 and in-job child 15248 each matched one native `sbatch` exec. The child exec belonged to step 0 rank 0 of parent job 15247. For contention jobs 15249 and 15250, Slurm reported the same submitting host, allocation session, submit second, user, job name, command, working directory and dependency. Both rows retained the same two native candidates and returned ambiguous. All five jobs completed. [Qualification records](e1a_qualification.json)

The reader compares live scheduler fields against native executable and argument evidence and calibrated realtime bounds on the observed host and boot. It uses no native exec-time session ID. The successful-exec stream lacks UID, but the existing process lifecycle exec event carries UID. The reader admitted that UID for these controls through a unique same-task, same-cgroup and same-filename event near the successful-exec timestamp. Missing or unmatched UID remains explicit. The sensor releases and schemas were unchanged.

The join uses bounded latency and clock-calibration assumptions. It preserves multiple surviving candidates and makes neither a general scheduler-uniqueness claim nor an allocation-session inference from the native sample. [Replay implementation](../../../src/ambit/isc_e1a_replay.py)
