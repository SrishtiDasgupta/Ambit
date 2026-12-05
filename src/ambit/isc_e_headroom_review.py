"""Summarize attributed single-host rates against observed zero-loss controls."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys

from .isc_e_headroom import CAMPAIGNS, CHANNELS, bin_peaks, job_index
from .isc_e_writer_review import load, save

P3B = Path('review/isc27_v4/stage_p/p3b/results.json')
WRITER = Path('review/isc27_v4/stage_e/writer/results.json')


def denominators(writer: dict, p3b: dict) -> dict:
    result = {}
    for mode in ('default', 'full'):
        grid = next(r for r in writer['rates'] if r['profile'] == mode)
        result[mode] = {'opens': dict(rate=grid['highest_tested_lossless']['achieved_opens_s'],
                                      source='Stage E shared 128 MiB node1 open grid')}
        clean = [a for a in p3b['arms'] if a['host']=='white-lion-node1' and a['placement']=='shared'
                 and a['phase']=='micro' and a['qualified'] and a['mode']==mode]
        for kind, family, op in (('execs','exec','fork_exec_wait'),('connects','connect','tcp_connect')):
            samples = []
            for a in clean:
                cell = a['operations'][op]
                n = cell['iterations'] + cell['warmup']
                channel = a['channels'][CHANNELS[kind]]
                if (not cell['profile_present'] or channel['status']!='clean' or channel['records_archived']<n
                        or channel['ring_reservation_failures']!=0):
                    continue
                elapsed = a['resource_costs'][family]['elapsed_ns']
                samples.append(dict(index=a['index'], completed=n, elapsed_ns=elapsed, rate=n*1e9/elapsed))
            best = max(samples, key=lambda x:x['rate'])
            result[mode][kind] = dict(rate=best['rate'], fastest_arm=best['index'], samples=samples,
                                     source='P3b shared 128 MiB node1 completed zero-loss microbenchmark arm')
    return result


def summarize(label: str, rows: list[dict], bounds: dict) -> list[dict]:
    index = rows[0]['job_index']
    if any(d['job_index']!=index for d in rows):
        raise ValueError('host job inventories disagree')
    expected_hosts = {f'white-lion-node{n}' for n in ([4] if label=='ens-e912' else range(4,8))}
    if {r['host'] for r in rows}!=expected_hosts:
        raise ValueError('missing sealed host')
    out = []
    for job, info in sorted(index.items(),key=lambda item:int(item[0])):
        hosts = {d['host']: d['jobs'][job] for d in rows if job in d['jobs']}
        identities = [tuple(rank) for h in hosts.values() for rank in h['joined_ranks']]
        if len(set(identities))!=len(identities):
            raise ValueError('rank identity appears on multiple hosts')
        metrics = {}
        for kind, channel in CHANNELS.items():
            coverage = {}
            totals, peaks, utc = {}, {}, Counter()
            for d in rows:
                host = d['host']
                item = hosts.get(host)
                if not item:
                    coverage[host] = ['no rank notice']
                    continue
                issues = []
                if item['rank_notices']!=item['joined_ranks']:
                    issues.append('some rank lifetimes unbound')
                for dependency in sorted({'process','success',channel}):
                    if d['health'].get(dependency)!='clean':
                        issues.append(dependency+' native source incomplete')
                    if not d['delivery_terminals'].get(dependency):
                        issues.append(dependency+' archive terminal missing')
                coverage[host]=issues
                bins={int(k):v for k,v in item['boot_bins'][kind].items()}
                if bin_peaks(bins)!=item['peaks'][kind]:
                    raise ValueError('per-host peak differs from observed bins')
                if item['joined_ranks']:
                    totals[host]=sum(bins.values())
                    peaks[host]=item['peaks'][kind]['peak_events_per_second']
                    utc.update({int(k):v for k,v in item['estimated_utc_bins'][kind].items()})
            worst=max(peaks.values(),default=None)
            metrics[kind]=dict(observed_events=sum(totals.values()) if totals else None, by_host=peaks,
                               highest_single_host_per_second=worst,
                               peak_hosts=[h for h,v in peaks.items() if v==worst],
                               estimated_all_host_peak_per_second=bin_peaks(utc)['peak_events_per_second'] if totals else None,
                               ratio={p:worst/b[kind]['rate'] if worst is not None else None for p,b in bounds.items()},
                               coverage_issues={h:i for h,i in coverage.items() if i})
        out.append(dict(campaign=label,job=int(job),**info,joined_rank_steps=len(identities),metrics=metrics,
                        operations_by_host={h:d['operations'] for h,d in hosts.items()}))
    return out


def publish(work: Path, dest: Path) -> None:
    dest.mkdir(parents=True,exist_ok=True)
    bounds=denominators(load(WRITER),load(P3B))
    jobs=[]
    sources={}
    for label in CAMPAIGNS:
        files=sorted(work.glob(label+'-white-lion-*.json'))
        rows=[load(f) for f in files]
        root=Path('temp/ambit-worker-profiles-'+label)
        index, pins=job_index(root,label)
        if any(d['index_sources']!=pins or d['job_index']!={str(k):v for k,v in index.items()} for d in rows):
            raise ValueError('ordinary controller job records changed')
        sources.update(pins)
        for d in rows:
            sources[d['archive']]=d['archive_sha256']
        jobs.extend(summarize(label,rows,bounds))
        (dest/(label+'.json.gz')).write_bytes(gzip.compress(json.dumps(rows,sort_keys=True,separators=(',',':')).encode(),mtime=0))
    if len({r['job'] for r in jobs})!=len(jobs):
        raise ValueError('job reused across campaigns')
    save(dest/'results.json',dict(bounds=bounds,jobs=jobs))
    lines=['# Observed application headroom', '',
           f"The sealed sources contain {len(jobs)} scientific and staging jobs in {len(CAMPAIGNS)} campaigns. "
           "Each peak is the greatest count in one 100 ms bin multiplied by ten. The capacity ratio uses "
           "the busiest observed compute host for that job. Native boot time sets the per-host bin edges. "
           "The JSON also gives an estimated job-wide peak using host UTC offsets. Cross-host clock alignment "
           "was not qualified to a fraction of a bin.", '',
           '| Node1 shared profile | Opens/s | Successful execs/s | Connects/s |',
           '|---|---:|---:|---:|']
    for p,b in bounds.items():
        lines.append(' | '.join(['| '+p.upper(),*(f"{b[k]['rate']:,.0f}" for k in CHANNELS)])+' |')
    lines+=['','Open rates come from the Stage E grid. Exec and connect references are the highest '
            'achieved rates of 101,000 successful workload operations over the entire timed cell in '
            'an accepted P3b microbenchmark with clean delivery. These are conservative reference '
            'rates. They cover fork/exec/wait and successful loopback TCP connect respectively. '
            'The application numerators cover all successful execs and connect results, including local UNIX sockets. '
            'The references do not establish saturation or a universal mixed-operation capacity.', '',
            '| Campaign | Slurm job | Case | Peak opens/s | Execs/s | Connects/s | Fractions of DEFAULT, open / exec / connect | Fractions of FULL | Delivery |',
            '|---|---:|---|---:|---:|---:|---|---|---|']
    for j in jobs:
        m=j['metrics']
        cols=[j['campaign'],str(j['job']),j['case']+' ('+j['role']+')']
        cols += [str(m[k]['highest_single_host_per_second']) for k in CHANNELS]
        for mode in ('default','full'):
            cols.append(' / '.join(f"{m[k]['ratio'][mode]:.3f}" if m[k]['ratio'][mode] is not None else 'unknown' for k in CHANNELS))
        cols.append('partial' if any(m[k]['coverage_issues'] for k in CHANNELS) else 'closed')
        lines.append('| '+' | '.join(cols)+' |')
    lines+=['','SPANK rank-entry records anchor native process lifetimes, including rank wrappers, container startup and descendants. '
            'Login orchestration and work outside those lifetimes have separate attribution. Counts on hosts with missing delivery '
            'terminals remain observed lower bounds. Empty channels with complete source evidence can support a measured zero. '
            'The per-host compressed JSON preserves all nonempty bins, membership, operation counts and source digests.',
            '', 'S3 includes both the Stage C and Stage D five-chain series. Its earlier pre-submission diagnostic had no application job. '
            'Fixed scientific controls include RF913, RF914, T001 and E912 with all their submitted fixed routes and retained failures.']
    (dest/'summary.md').write_text('\n'.join(lines)+'\n')
    def pin(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()
    save(dest/'receipt.json',dict(sealed_inputs=sources, reference_results={str(f):pin(f) for f in (WRITER,P3B)},
         files={f.name:pin(f) for f in sorted(dest.iterdir()) if f.name!='receipt.json'}))


if __name__=='__main__':
    publish(Path(sys.argv[1]), Path(sys.argv[2]))
