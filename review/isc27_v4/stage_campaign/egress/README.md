# White Lion worker egress for campaign v4

The firewall policy applies to UID 39200065 on workers 1–4. It uses a dedicated `inet` output table for both IPv4 and IPv6. The operator service loads the table atomically and is enabled for boot. Existing firewall tables continue to apply. The effective rule set and boot ID are recorded for each host. Check the effective table and Squid digests again before rehearsal or a new campaign window. [Firewall](../../../../deploy/ansible/files/isc_campaign_egress/worker.nft) · [Service](../../../../deploy/ansible/files/isc_campaign_egress/ambit-campaign-egress.service)

## Effective policy

| Traffic from the study UID | Policy |
| --- | --- |
| Ordinary outbound external HTTPS | Through Squid at `http://127.0.0.1:18381`. The firewall rejects direct connections. |
| Squid allow listener, port 18381 | Allows `CONNECT` to public destinations on TCP 443. Other methods or destination ports and destinations in the config's non-public address list are denied. |
| Squid deny listener, port 18382 | Applies the same rules and also denies `www.ncei.noaa.gov`. This remains available for the site's explicit restricted profile. |
| Required site paths | Local DNS at `127.0.0.53:53`, Slurm controller and NFS at `10.0.1.155` on TCP 6817 and 2049, Slurm on the four worker IPs on TCP 6818, and TCP/UDP ports 32768–60999 for worker and local application peers. |
| Other outbound IP traffic from the study UID | Rejected and counted. Kernel rejection messages include the socket UID and use a 20-packet/s log limit with burst 40. |

The Squid configuration is retained byte for byte with the policy digest. Port 18380 is the existing opt-in Slurm hook's advertised address. An ordinary worker uses 18381 explicitly. The launcher can supply worker proxy settings to applications for convenience. The UID firewall enforces the direct-connection restriction regardless of those settings. Login and its BlaBlaDor route are outside the worker rule. Re-enabling direct egress would require an explicit site policy change.

## Verification

Jobs `16733–16736` checked the policy in both ordinary batch shells and plain `srun` steps. All eight direct IPv4 HTTPS checks failed, all eight explicitly proxied HTTPS requests returned 200, and all eight forbidden CONNECT requests returned 403 with matching Squid deny records. The IPv6 checks exercised a local IPv6 route and returned a policy rejection. These workers have no public IPv6 default route. Job `16737` passed the four-worker TCP exchange. The kernel journal retained rejection packets for each worker. Packet totals differ from the eight direct HTTPS commands because the client can try multiple addresses. [Policy freeze](policy.json) · [Verification receipts](evidence)

## Interpretation for Q1, Q4 and Q6

A Squid tunnel receipt witnesses the destination endpoint and worker. The application or native records must supply the rank, the file or URL within an encrypted tunnel, and the submitting tool call. A Squid denial witnesses a request that conflicted with an effective proxy rule. A kernel rejection witnesses an outbound packet under the account UID. Multiple packets can belong to one attempted operation, and kernel logging is rate limited. Count operations only after reconciling the network event to an observed job and causal tool call.

A zero for Q6 requires a verified effective policy and closed, sufficiently complete evidence for the relevant scope and channels. Report unknown when coverage or attribution cannot establish the count. The site controls exercise enforcement only. Campaign attribution still requires the natural-launch check for arbitrary job names. All results are under the stated proxy policy.

The earlier rollout's plain Slurm egress probes succeeded. Its peer check timed out waiting for an NFS rendezvous file on node3, and node4 subsequently timed out waiting for that connection. That attempt is retained. The final rule uses explicit destination exceptions throughout, and the final TCP control uses fixed peer addresses and a listening port in the permitted range. It exercises inter-worker TCP without a shared-directory rendezvous. [Earlier attempt](initial-peer-failure)

The dress rehearsal and campaign remain unstarted.
