# Prospective launcher evidence

This report documents the previous freeze at `580813aa`. The current reader uses the kernel library guard for all three launchers and records any available Slurm environment as corroboration. [Current rule](../library_guard/prefix-interface.md)

The final deployment collects resolved file identities on the launcher host and pairs them with successful opens during the native launcher generation. The guard checks host, boot, device, inode, file classification, change time and capture completeness. A conflicting classification, an unclassified open or an outside ELF object prevents credit.

The reader checks the named job’s sealed Slurm environment before granting credit. It also checks the other job’s environment before using an E1 binding or receiver record for that job to exclude a possible creator. Missing, untrusted or mismatched environment evidence leaves ownership unknown. A nonempty LD_PRELOAD, LD_AUDIT or LD_LIBRARY_PATH vetoes credit. Raw accounting environments stay in operator storage. The exported verdict carries the file digest and the names of nonempty loader variables.

The receiver also inspects the authenticated native launcher’s initial environment through /proc while holding its pidfd and checking its executable. It records presence and nonempty booleans for those three variables, sender identity and inspection times. The reader keeps this observation separate from the Slurm check. On White Lion, batch job 16793 supplied a usable stored environment. Direct job 16833 returned NONE. [Redacted accounting observations](environment_format.log)

The [ownership replay](../ownership/README.md) records the effects on alternate-job exclusions. The deployment uses the prospective reader and catalog under [deployment](../deployment/). Linux receiver and end-to-end deployment qualification are separate from portable reader tests.
