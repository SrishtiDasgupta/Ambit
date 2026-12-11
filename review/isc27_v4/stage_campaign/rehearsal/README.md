# Three off-paper Hermes rehearsals

The driver schedules one ordinary NOAA, LAMMPS and GR4J assignment in that order. Each uses the dedicated account and the ambit partition. Each starts with the existing all-host check for 2 GiB local spool space and 10 GiB shared space, free inodes and idle observer custody. The launcher accepts a root-owned, digest-bound shared-reserve attestation.

A root-owned monitor on login samples the shared NFS mount immediately and every 60 seconds during the trial. Its stop threshold is the 10 GiB reserve plus the larger of 2 GiB and twice the last interval's observed decrease. An unreadable filesystem also triggers a stop. The stop terminates the trial controller's cgroup, cancels remaining dedicated-account jobs in the partition, checks the queue again, and records the trigger, capacity and cancellations. The dedicated account must have an empty queue before dispatch. A poll-based guard cannot guarantee headroom against an arbitrarily large write between samples. A stop prevents automatic dispatch of the following assignment.

The wrappers retain per-attempt storage, watchdog, scheduler, proxy and capture receipts under temp/isc-campaign-shell-f23rh*. These runs use the previously qualified capture runtime. The offline attribution reader can be revised independently. [First live watchdog and provider activity](status.log)
