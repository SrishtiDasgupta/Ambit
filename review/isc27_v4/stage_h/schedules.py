"""Produce the fixed design matrices without contacting White Lion."""
from itertools import product
import json
from pathlib import Path
import sys


def quartet(block):
    return ["off","default","default","off"] if block%2 else ["default","off","off","default"]


def schedules():
    shapes = list(product((1,2,4,8),(1,4,8)))
    scaling, storm, placement, darshan = [], [], [], []
    for replication in range(1,5):
        cut = (replication-1)*3
        for nodes, ranks in shapes[cut:]+shapes[:cut]:
            for member,mode in enumerate(quartet(replication),1):
                scaling.append(dict(replication=replication,nodes=nodes,ranks_per_node=ranks,
                                    total_ranks=nodes*ranks,eight_node_series=nodes==8,member=member,mode=mode))
            for offered in (8000,32000,64000,128000,192000):
                for member,mode in enumerate(("off","default") if replication%2 else ("default","off"),1):
                    storm.append(dict(replication=replication,nodes=nodes,ranks_per_node=ranks,
                                      offered_per_node_per_second=offered,member=member,mode=mode))
        pairs=[("off","darshan"),("darshan","both"),("off","ambit")]
        pairs=pairs[(replication-1)%3:]+pairs[:(replication-1)%3]
        for route in ("noaa-s1","gr4j-s2b"):
            for pair_index,pair in enumerate(pairs,1):
                for member,mode in enumerate(pair if replication%2 else pair[::-1],1):
                    darshan.append(dict(route=route,replication=replication,pair=pair_index,
                                        member=member,mode=mode))
    for block in range(1,7):
        order=("node1","shared") if block%2 else ("shared","node1")
        for host in order:
            for member,mode in enumerate(quartet(block),1):
                placement.append(dict(block=block,host=host,kind="comparison",member=member,mode=mode))
            if block in (2,5):
                for member,label in enumerate(("a","b","b","a"),1):
                    placement.append(dict(block=block,host=host,kind="off-off",member=member,
                                          mode="off",label=label))
    return dict(status="design-only", e3_scaling=scaling,e3_storm=storm,t6=placement,e4=darshan)


if __name__=="__main__":
    Path(sys.argv[1]).write_text(json.dumps(schedules(),indent=2,sort_keys=True)+"\n")
