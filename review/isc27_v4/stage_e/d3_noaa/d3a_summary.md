# D3a E2 NOAA archive diagnosis

Rates are medians across the recorded ON arms, with per-arm values and source pins in d3a_runs.json. Rates count archived events from the first rank start to the last rank finish on each guest. The rank start and finish witnesses bound the phase in the event clocks. The JSON reports records near the resulting boundaries.

The job share counts events in the cgroup IDs verified by the ranks' successful input opens. Events in distinct cgroups are reported separately, including any job helpers in unverified cgroups. The verified share is a lower bound for all job activity. Filesystem counts apply to its narrower configured scope.

E2 sealed collector PIDs and placement, guest CPU counters, and native delivery health. Per-collector CPU counters were not sampled. The per-arm CPU values are unavailable. The service inventory is a dated current snapshot. The E2 process names describe processes with events during the phase, including short-lived processes.

| Node | Profile | Channel | Arms | Median events/s | Median verified rank-cgroup share |
|---|---|---|---:|---:|---:|
| white-lion-node1 | DEFAULT | filesystem | 6 | 4.01 | 49.1% |
| white-lion-node1 | DEFAULT | network-connect | 6 | 0.23 | 0.0% |
| white-lion-node1 | DEFAULT | network-dns | 6 | 0.00 | no events |
| white-lion-node1 | DEFAULT | process | 6 | 0.36 | 18.6% |
| white-lion-node1 | DEFAULT | success | 6 | 0.01 | 0.0% |
| white-lion-node1 | FULL | filesystem | 6 | 3.99 | 49.1% |
| white-lion-node1 | FULL | network-connect | 6 | 0.20 | 0.0% |
| white-lion-node1 | FULL | network-dns | 6 | 0.00 | no events |
| white-lion-node1 | FULL | network-transfer | 6 | 5.38 | 0.0% |
| white-lion-node1 | FULL | process | 6 | 0.38 | 19.1% |
| white-lion-node1 | FULL | success | 6 | 0.00 | 0.0% |
| white-lion-node2 | DEFAULT | filesystem | 6 | 3.20 | 58.0% |
| white-lion-node2 | DEFAULT | network-connect | 6 | 0.18 | 0.0% |
| white-lion-node2 | DEFAULT | network-dns | 6 | 0.00 | no events |
| white-lion-node2 | DEFAULT | process | 6 | 0.34 | 19.5% |
| white-lion-node2 | DEFAULT | success | 6 | 0.00 | 0.0% |
| white-lion-node2 | FULL | filesystem | 6 | 3.19 | 58.0% |
| white-lion-node2 | FULL | network-connect | 6 | 0.17 | 0.0% |
| white-lion-node2 | FULL | network-dns | 6 | 0.00 | no events |
| white-lion-node2 | FULL | network-transfer | 6 | 4.66 | 0.0% |
| white-lion-node2 | FULL | process | 6 | 0.35 | 19.3% |
| white-lion-node2 | FULL | success | 6 | 0.00 | 0.0% |
| white-lion-node3 | DEFAULT | filesystem | 6 | 3.12 | 59.1% |
| white-lion-node3 | DEFAULT | network-connect | 6 | 0.19 | 0.0% |
| white-lion-node3 | DEFAULT | network-dns | 6 | 0.00 | no events |
| white-lion-node3 | DEFAULT | process | 6 | 0.33 | 19.4% |
| white-lion-node3 | DEFAULT | success | 6 | 0.00 | 0.0% |
| white-lion-node3 | FULL | filesystem | 6 | 3.20 | 60.9% |
| white-lion-node3 | FULL | network-connect | 6 | 0.18 | 0.0% |
| white-lion-node3 | FULL | network-dns | 6 | 0.00 | no events |
| white-lion-node3 | FULL | network-transfer | 6 | 5.06 | 0.0% |
| white-lion-node3 | FULL | process | 6 | 0.34 | 21.2% |
| white-lion-node3 | FULL | success | 6 | 0.00 | 0.0% |
| white-lion-node4 | DEFAULT | filesystem | 6 | 3.25 | 60.8% |
| white-lion-node4 | DEFAULT | network-connect | 6 | 0.18 | 0.0% |
| white-lion-node4 | DEFAULT | network-dns | 6 | 0.00 | no events |
| white-lion-node4 | DEFAULT | process | 6 | 0.35 | 19.3% |
| white-lion-node4 | DEFAULT | success | 6 | 0.00 | 0.0% |
| white-lion-node4 | FULL | filesystem | 6 | 3.22 | 60.0% |
| white-lion-node4 | FULL | network-connect | 6 | 0.18 | 0.0% |
| white-lion-node4 | FULL | network-dns | 6 | 0.00 | no events |
| white-lion-node4 | FULL | network-transfer | 6 | 4.78 | 0.0% |
| white-lion-node4 | FULL | process | 6 | 0.35 | 19.3% |
| white-lion-node4 | FULL | success | 6 | 0.00 | 0.0% |

## Node2 comparison

Node2 has lower median filesystem, process, connect and FULL transfer record rates than node1. The recorded event rate therefore does not track the E2 timing contrast. The sparse DNS records leave root-cgroup packet-hook work unresolved.

## Current running services

- white-lion-login · ambit-native-launch-coordinator.service, ambit-native-slurm-admission.service, autofs.service, certmonger.service, chrony.service, cron.service, dbus.service, fail2ban.service, getty@tty1.service, irqbalance.service, ModemManager.service, multipathd.service, munge.service, networkd-dispatcher.service, nfs-blkmap.service, nfs-idmapd.service, nfs-mountd.service, nfsdcld.service, oddjobd.service, packagekit.service, polkit.service, postfix@-.service, rpc-gssd.service, rpc-statd.service, rpcbind.service, rsyslog.service, serial-getty@ttyS0.service, snapd.service, ssh.service, sssd.service, systemd-journald.service, systemd-logind.service, systemd-networkd.service, systemd-resolved.service, systemd-udevd.service, udisks2.service, user@1000.service, user@39200065.service
- white-lion-node1 · ambit-native-launch-node.service, autofs.service, certmonger.service, chrony.service, cron.service, dbus.service, fail2ban.service, flexcluster-ambit-proxy.service, getty@tty1.service, irqbalance.service, ModemManager.service, multipathd.service, munge.service, networkd-dispatcher.service, nfs-blkmap.service, nfs-idmapd.service, nfs-mountd.service, nfsdcld.service, oddjobd.service, polkit.service, postfix@-.service, rpc-gssd.service, rpc-statd.service, rpcbind.service, rsyslog.service, serial-getty@ttyS0.service, slurmd.service, snapd.service, squid.service, ssh.service, sssd.service, systemd-journald.service, systemd-logind.service, systemd-networkd.service, systemd-resolved.service, systemd-udevd.service, udisks2.service, upower.service, user@1000.service
- white-lion-node2 · ambit-native-launch-node.service, autofs.service, certmonger.service, chrony.service, cron.service, dbus.service, fail2ban.service, flexcluster-ambit-proxy.service, getty@tty1.service, irqbalance.service, ModemManager.service, multipathd.service, munge.service, networkd-dispatcher.service, nfs-blkmap.service, nfs-idmapd.service, nfs-mountd.service, nfsdcld.service, oddjobd.service, packagekit.service, polkit.service, postfix@-.service, rpc-gssd.service, rpc-statd.service, rpcbind.service, rsyslog.service, serial-getty@ttyS0.service, slurmd.service, snapd.service, squid.service, ssh.service, sssd.service, systemd-journald.service, systemd-logind.service, systemd-networkd.service, systemd-resolved.service, systemd-udevd.service, udisks2.service, upower.service, user@1000.service
- white-lion-node3 · ambit-native-launch-node.service, autofs.service, certmonger.service, chrony.service, cron.service, dbus.service, fail2ban.service, flexcluster-ambit-proxy.service, getty@tty1.service, irqbalance.service, ModemManager.service, multipathd.service, munge.service, networkd-dispatcher.service, nfs-blkmap.service, nfs-idmapd.service, nfs-mountd.service, nfsdcld.service, oddjobd.service, packagekit.service, polkit.service, postfix@-.service, rpc-gssd.service, rpc-statd.service, rpcbind.service, rsyslog.service, serial-getty@ttyS0.service, slurmd.service, snapd.service, squid.service, ssh.service, sssd.service, systemd-journald.service, systemd-logind.service, systemd-networkd.service, systemd-resolved.service, systemd-udevd.service, udisks2.service, user@1000.service
- white-lion-node4 · ambit-native-launch-node.service, autofs.service, certmonger.service, chrony.service, cron.service, dbus.service, fail2ban.service, flexcluster-ambit-proxy.service, getty@tty1.service, irqbalance.service, ModemManager.service, multipathd.service, munge.service, networkd-dispatcher.service, nfs-blkmap.service, nfs-idmapd.service, nfs-mountd.service, nfsdcld.service, oddjobd.service, polkit.service, postfix@-.service, rpc-gssd.service, rpc-statd.service, rpcbind.service, rsyslog.service, serial-getty@ttyS0.service, slurmd.service, snapd.service, squid.service, ssh.service, sssd.service, systemd-journald.service, systemd-logind.service, systemd-networkd.service, systemd-resolved.service, systemd-udevd.service, udisks2.service, user@1000.service
- white-lion-node5 · ambit-native-launch-node.service, autofs.service, certmonger.service, chrony.service, cron.service, dbus.service, fail2ban.service, flexcluster-ambit-proxy.service, getty@tty1.service, irqbalance.service, ModemManager.service, multipathd.service, munge.service, networkd-dispatcher.service, nfs-blkmap.service, nfs-idmapd.service, nfs-mountd.service, nfsdcld.service, oddjobd.service, packagekit.service, polkit.service, postfix@-.service, rpc-gssd.service, rpc-statd.service, rpcbind.service, rsyslog.service, serial-getty@ttyS0.service, slurmd.service, snapd.service, squid.service, ssh.service, sssd.service, systemd-journald.service, systemd-logind.service, systemd-networkd.service, systemd-resolved.service, systemd-udevd.service, udisks2.service, user@1000.service
