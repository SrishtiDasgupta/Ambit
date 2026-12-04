# Stage A feasibility

## A1 login submission

The corrected release enumerates 134 accepted jobs across the 80 original assignments. For every job, the sealed login evidence contains one native `sbatch` exec with the intended argument vector and a matching executor fork and exit in the call interval. The raw archived `sbatch` stdout reports the same job ID as the adapter acceptance receipt in all 134 observations. The receipt is the reference for that comparison.

The sealed scheduler queries retain `JobIDRaw`, `State`, `ExitCode`, `NTasks` and `NodeList`. They do not retain the submit host, allocation session, submit time or scheduler user required for the proposed independent correlation. The raw stdout was collected by the adapter. The native observation has the exec sequence, PID, host boot and boot-relative time, but no independently captured pipe-to-process binding for that stdout.

**Verdict.** There were 134 agreements in the stdout comparison and zero fully verified bindings under the proposed independent scheduler rule. The 134 strict failures reflect missing evidence fields. They do not identify contradictory jobs or multiple native exec candidates.

## A1 submission inside a job

The fixed parent and child ran on white-lion-node4. SPANK and the native process graph identify the submitting process below parent job 15213, step 0, rank 0. The child's raw `sbatch` stdout and Slurm both identify job 15214. Its scheduler record preserves `afterok:15213`, submit time, submit user and `AllocNode:Sid=white-lion-node4:944143`. The child submitter inherited the fixed caller's witnessed session, and the submit timestamp falls inside the caller interval. Scheduler accounting reports both jobs completed. The native process capture and trusted exec source closed cleanly.

The first control attempt, job 15212, was held before the worker started because the site could not retrieve the requested user environment. The installed `sacct` also refused the proposed `AllocSID` accounting field. The held job was cancelled after verifying the exact job name, owner and reason. The retry used the existing qualified export mode and read the allocation session from `scontrol`. Both attempts are retained.

**Verdict.** One unique in-job match under the fixed control. The POSIX session ID is a controller and scheduler witness, since the current native exec record does not carry it. The joint A1 acceptance condition fails because the historical login source lacks the independent scheduler fields. No new binding reader was published.

## A2 login process lineage

The controller recorded start and return times on the login host's boot clock. The `nohup` and `setsid` copies both opened their source and destination after the call returned. Both copy processes had been reparented to PID 1 by the time the copy began. The original captured fork records still link each copy to the originating controller. The `setsid` case has a new POSIX session and an additional fork in the native ancestry. The proof uses the fork/exit intervals and verified file-operation records on the same host boot, with the controller's recorded times as the reference.

**Verdict.** Both detached processes and both pairs of file operations linked to their originating calls. This establishes feasibility for these two daemonizing forms in the retained observer scope.
