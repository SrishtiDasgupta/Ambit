# E2 incomplete channel audit

16 host-channel instances in 13 arms closed as detected-incomplete. 9 were on login, 5 were on allocated worker nodes, and 2 were on idle compute nodes. All had an archive receipt, zero ring reservation failures and zero reported userspace write failures. Each channel exited with status 1 after reporting its native completeness counters.

| Arm | Job | Host | Channel | Native finding | Allocated worker |
|---|---:|---|---|---|---|
| arm-noaa-03 | 15353 | white-lion-login | network-dns | 3 DNS packets lacked a sender witness | no |
| arm-noaa-10 | 15360 | white-lion-node3 | network-transfer | 1 IPv6 raw ICMPv6 socket operation had an unsupported socket type | yes |
| arm-noaa-11 | 15361 | white-lion-node1 | network-transfer | 1 IPv6 raw ICMPv6 socket operation had an unsupported socket type | yes |
| arm-noaa-18 | 15368 | white-lion-login | network-connect | 1 IPv4 shutdowns returned ENOTCONN with unresolved peer context | no |
| arm-noaa-22 | 15372 | white-lion-login | network-transfer | 1 IPv6 raw ICMPv6 socket operation had an unsupported socket type | no |
| arm-noaa-22 | 15372 | white-lion-node1 | network-transfer | 1 IPv6 raw ICMPv6 socket operation had an unsupported socket type | yes |
| arm-noaa-23 | 15373 | white-lion-node4 | network-transfer | 1 IPv6 raw ICMPv6 socket operation had an unsupported socket type | yes |
| arm-noaa-23 | 15373 | white-lion-node5 | network-transfer | 1 IPv6 raw ICMPv6 socket operation had an unsupported socket type | no |
| arm-lammps-06 | 15380 | white-lion-login | network-connect | 1 IPv4 shutdowns returned ENOTCONN with unresolved peer context | no |
| arm-lammps-07 | 15381 | white-lion-login | network-connect | 2 IPv4 shutdowns returned ENOTCONN with unresolved peer context | no |
| arm-lammps-11 | 15385 | white-lion-login | network-connect | 1 IPv4 shutdowns returned ENOTCONN with unresolved peer context | no |
| arm-lammps-23 | 15397 | white-lion-login | network-connect | 2 IPv4 shutdowns returned ENOTCONN with unresolved peer context | no |
| arm-lammps-23 | 15397 | white-lion-node3 | network-transfer | 1 IPv6 raw ICMPv6 socket operation had an unsupported socket type | no |
| arm-gr4j-11 | 15409 | white-lion-node1 | network-transfer | 1 IPv6 raw ICMPv6 socket operation had an unsupported socket type | yes |
| arm-gr4j-15 | 15413 | white-lion-login | network-connect | 5 IPv4 shutdowns returned ENOTCONN with unresolved peer context | no |
| arm-gr4j-23 | 15421 | white-lion-login | network-transfer | 1 IPv6 raw ICMPv6 socket operation had an unsupported socket type | no |

All five incomplete allocated-worker channels were network-transfer. Their whole-host transfer inventories are incomplete. The retained diagnostics identify the unsupported operation, but its process IDs alone cannot attribute that operation to an application rank. Every affected arm retained its expected worker input witnesses, and none had incomplete process, successful-exec or filesystem delivery. The login cases limit conclusions about login DNS, shutdown peer context or transfer activity. Positive witnesses remain available, including the independent science checks.

Each row binds its original compressed E2 record. The JSON includes the exact native terminal, archive receipt and diagnostic text.
