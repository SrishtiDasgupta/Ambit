"""Freeze an operation-count prediction before opening any measured E2 arm."""
import argparse
import hashlib
from pathlib import Path
from statistics import median

from .isc_e_headroom_review import P3B
from .isc_e_writer_review import load, save

ROOT = Path('review/isc27_v4/stage_e')
HEADROOM = ROOT/'headroom/results.json'
TARGET_SECONDS = 240
ROUTES = {'NOAA':(15152,2), 'LAMMPS':(14894,2), 'GR4J':(15157,1)}
MATCH = {'existing_open_close':'existing_open_close','missing_open':'missing_open',
         'fork_exec_wait':'fork_exec_wait','tcp_connect':'tcp_connect',
         'tcp_send':'tcp_send','tcp_receive':'tcp_recv','udp_send':'udp_sendto','udp_receive':'udp_recvfrom',
         'unix-stream_send':'unix_write','unix-stream_receive':'unix_read'}


def predict(data: dict, costs: dict, steps: int) -> dict:
    if steps<0:
        raise ValueError('negative integration length')
    by_job={j['job']:j for j in data['jobs']}
    result={}
    for route,(job,ranks_per_host) in ROUTES.items():
        modes={}
        for profile in ('default','full'):
            prices={r['operation']:r['paired_delta_ns']['median'] for r in costs['costs'] if
                    (r['host'],r['profile'],r['placement'])==('white-lion-node1',profile,'shared')}
            totals={}
            detail={}
            for host,counts in by_job[job]['operations_by_host'].items():
                units={op:counts.get(op,0) for op in MATCH}
                if route=='LAMMPS':
                    # Use the same host's median S3 parent slope where the transfer source closed cleanly.
                    # Node4 is censored. Forecast from the median of the three complete host estimates.
                    slopes={}
                    steady_hosts=['white-lion-node5','white-lion-node6','white-lion-node7']
                    for op in ('tcp_send','tcp_receive'):
                        series=[]
                        for h in steady_hosts:
                            parent=median(by_job[j]['operations_by_host'][h].get(op,0)
                                          for j in (15266,15268,15270,15272,15274))
                            slope=max(0,(parent-by_job[job]['operations_by_host'][h].get(op,0))/1988)
                            series.append(slope)
                            if h==host:
                                slopes[op]=slope
                        units[op]+=steps*slopes.get(op,median(series))
                per_op={op:n*prices[MATCH[op]] for op,n in units.items()}
                detail[host]=dict(units=units,added_ns_by_operation=per_op)
                totals[host]=sum(per_op.values())/1e9
            seconds=max(totals.values())/ranks_per_host
            modes[profile]=dict(expected_extra_seconds=seconds,expected_slowdown_percent=100*seconds/TARGET_SECONDS,
                                no_rank_overlap_seconds=max(totals.values()),cost_ns=prices,hosts=detail)
        result[route]=modes
    return result


def publish(dest: Path, steps: int) -> None:
    data=predict(load(HEADROOM),load(P3B),steps)
    dest.mkdir(parents=True,exist_ok=True)
    save(dest/'prediction.json',dict(target_seconds=TARGET_SECONDS,extra_lammps_steps=steps,
         sources={str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in (HEADROOM,P3B)},
         routes=data))
    lines=['# E2 pre-registered overhead prediction', '',
           'The forecast uses a 240-second OFF application phase. The table gives predicted added wall time per job '
           'and the corresponding percentage of that phase. The nominal LAMMPS row assumes 2,000 additional steps. '
           'Before measuring any arm, the OFF workload-sizing pilots will determine the fixed step count. '
           'The equation and coefficients below are frozen for that update. Each route uses one launch per rank.', '',
           '| Route | DEFAULT, extra s | DEFAULT, % | FULL, extra s | FULL, % |',
           '|---|---:|---:|---:|---:|']
    for route,modes in data.items():
        cells=[route]
        for mode in ('default','full'):
            row=modes[mode]
            cells += [f"{row['expected_extra_seconds']:.6f}",f"{row['expected_slowdown_percent']:.6f}"]
        lines.append('| '+' | '.join(cells)+' |')
    lines+=['','For each compute host, multiply attributed operation counts by the median P3b paired '
            'ON-minus-adjacent-OFF cost on node1 at 128 MiB and shared placement. Sum those products on each host. '
            'The point estimate takes the largest host total and divides it by the number of ranks there. '
            'This assumes balanced ranks working concurrently. The JSON also reports the estimate when local ranks '
            'serialize their overhead. P3b costs include the effects of enabled hooks even for operations without '
            'a dedicated source in DEFAULT.', '',
            'NOAA uses the eight-rank RF914 login-fetch job 15152. GR4J uses the single-rank E912 grouped job 15157. '
            'Both use their historical startup and input counts once. The longer in-memory calculations are assumed to '
            'add negligible counted operating-system calls. LAMMPS starts with the eight-rank T001 in-run job 14894. '
            'For TCP sends and receives, every additional step adds the median 2,000-step Stage D parent count '
            'minus the 12-step T001 count, divided by 1,988. The five parent job IDs and every coefficient are '
            'in the generator. Node4 had incomplete transfer evidence, so its slope uses the median over nodes 5–7. '
            'Changes in message fragmentation, rank waiting and instrumentation under MPI can change actual costs.', '',
            'Successful opens use the open/close control, ENOENT the missing-open control, and successful execs '
            'the fork/exec/wait control. UNIX stream operations use the UNIX socketpair rates. Failed non-ENOENT '
            'opens, non-TCP connects, file and pipe read/write counts, unclassified socket families, login preparation, '
            'queue wait and archive closure have no matching job count and price in this model. Their incremental '
            'cost is set to zero in the point prediction. This makes the forecast falsifiable but incomplete, '
            'especially for FULL. Comparison uses the observed per-run timings and retained failures.', '',
            'Each route uses six four-arm blocks. For DEFAULT or FULL, each block runs OFF, profile, profile, OFF. '
            'Blocks alternate their ordering across profiles as DEFAULT/FULL, FULL/DEFAULT, DEFAULT/FULL. '
            'This yields twelve OFF, six DEFAULT and six FULL arms per route. Work, host placement and instrument '
            'configuration are frozen before measurement. Retain every assigned slot and its actual duration, '
            'including phases outside 180–300 seconds. Report timing with each channel’s evidence closure and guest steal.']
    (dest/'prediction.md').write_text('\n'.join(lines)+'\n')


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('dest',type=Path)
    args=cli.parse_args()
    publish(args.dest,2000)
