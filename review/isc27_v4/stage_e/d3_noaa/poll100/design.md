# D3c NOAA at 100 ms

Repeat the D3b two-rank RF914 job on node2 with the same E2 rank 2 and 3 inputs and 4,569,000 regions per rank. Run three OFF–DEFAULT–DEFAULT–OFF blocks after a short control in each mode. Observe login and nodes 1–3 as in D3b. Use the same binary and BPF artifacts, channel sets, priority, ring sizes and archive path. The collector launch adapter sets the process, successful-exec, filesystem and DNS nominal idle waits to 100 ms. The two socket collectors already use 100 ms in the main loop, with shorter waits during drain or delivery. Record the launch and native DNS adapter digests on each observed host. Keep the delivery deadlines.

Report the slower rank wall time, all six adjacent pair percentages, median and IQR. Collector CPU and steal use the same before/after interval as D3b. Set the timing noise band before measurement to the median absolute symmetric difference between the two OFF runs within each ABBA block, with a 1% minimum and a 2% maximum. The timing criterion is six valid comparisons and an absolute median slowdown within that band.

After publication, rerun the previous 128 MiB shared open-rate grid on node1 at 100 ms for DEFAULT and FULL. Report the highest achieved zero-loss rate and the complete outcomes for every offered rate. E2b uses the 100 ms cadence only after D3c meets its timing criterion and the rate check completes.
