"""Produce the revised design matrices without contacting White Lion."""
import json
from pathlib import Path
import sys


SHAPES = ((1,8),(2,8),(4,8),(8,8),(8,1))
ABBA = ("off","default","default","off")


def schedules():
    scaling, opened, submissions, placement, darshan, hermes = [], [], [], [], [], []
    for replication in range(1,4):
        offset = replication-1
        for nodes, ranks in SHAPES[offset:]+SHAPES[:offset]:
            for member,mode in enumerate(ABBA,1):
                scaling.append(dict(replication=replication,nodes=nodes,ranks_per_node=ranks,
                                    total_ranks=nodes*ranks,eight_node_series=nodes==8,member=member,mode=mode))
        for concurrency in (10,50,100):
            submissions.append(dict(replication=replication, concurrency=concurrency,
                                    login=concurrency//2, inside_admitted_jobs=concurrency//2,
                                    required_exact_e1_and_admission=concurrency))
    for pair in (1,2):
        for nodes in (1,2,4,8):
            order=("off","default") if pair==1 else ("default","off")
            for member,mode in enumerate(order,1):
                opened.append(dict(pair=pair,nodes=nodes,offered_per_node_per_second=64000,
                                   member=member,mode=mode))
    for block in range(1,5):
        order=("node1","shared") if block%2 else ("shared","node1")
        for host in order:
            for member,mode in enumerate(ABBA if block%2 else ABBA[::-1],1):
                placement.append(dict(block=block,host=host,member=member,mode=mode))
    for route in ("noaa-s1","gr4j-s2b"):
        for member in range(1,5):
            darshan.append(dict(route=route,member=member,kind="smoke" if member==1 else "evidence",
                                capture=["darshan","ambit"]))
    for block in range(1,7):
        for member,mode in enumerate(ABBA,1):
            hermes.append(dict(block=block,member=member,mode=mode,scenarios=["s1-01","s2-01","s3-01","s4-01"]))
    return dict(status="design-only",e3_scaling=scaling,e3_open_rate=opened,e3_submission_storm=submissions,
                t6=placement,e4=darshan,hermes=hermes)


if __name__=="__main__":
    Path(sys.argv[1]).write_text(json.dumps(schedules(),indent=2,sort_keys=True)+"\n")
