from src.ambit.isc_e_headroom import bin_peaks, job_owner


def test_half_open_lifetimes_and_ambiguous_jobs():
    intervals = {12:[(10,20,(1,0,0)),(20,30,(2,0,1))], 13:[(1,10,(2,0,1)),(2,11,(3,0,2))]}
    assert job_owner(intervals,12,10,19)==1
    assert job_owner(intervals,12,20,20)==2
    assert job_owner(intervals,12,19,21) is None
    assert job_owner(intervals,13,3,4) is None


def test_bin_peaks_use_observed_bin_width_and_keep_ties():
    assert bin_peaks({3:2, 4:3, 5:3})==dict(events=8, peak_events_per_second=30, peak_bins=[4,5])
    assert bin_peaks({})==dict(events=0, peak_events_per_second=0, peak_bins=[])


def test_partial_archive_keeps_observed_peak_and_node_capacity_ratio():
    from src.ambit.isc_e_headroom import CHANNELS
    from src.ambit.isc_e_headroom_review import summarize

    host = 'white-lion-node4'
    bounds = {p:{kind:{'rate':1000} for kind in CHANNELS} for p in ('default','full')}
    streams = {'filesystem','process','success','network-connect'}
    bins = {s:{'5':2} for s in CHANNELS}
    row = dict(host=host, job_index={'1':dict(case='a',role='fixed control')},
               jobs={'1':dict(rank_notices=[[0,0]],joined_ranks=[[0,0]],boot_bins=bins,
                              estimated_utc_bins=bins,operations={},
                              peaks={s:bin_peaks({5:2}) for s in CHANNELS})},
               health={s:'clean' for s in streams},delivery_terminals={s:'digest' for s in streams})
    row['delivery_terminals']['filesystem']=None
    result, = summarize('ens-e912',[row],bounds)
    assert result['metrics']['opens']['highest_single_host_per_second']==20
    assert result['metrics']['opens']['ratio']['default']==.02
    assert result['metrics']['opens']['coverage_issues']=={host:['filesystem archive terminal missing']}
    assert result['metrics']['execs']['coverage_issues']=={}
