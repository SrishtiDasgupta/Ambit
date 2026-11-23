"""Independent minimum-image pair reference and trajectory observable checker."""
from __future__ import annotations

import hashlib
import json
import math
import re
from itertools import combinations
from pathlib import Path

STEPS = (4, 8, 12)
BINS = 10
CUTOFF = 2.5
ATOMS = 256
PAIR_TOL = 1e-8
COORD_TOL = 2e-13
CONTRACT = dict(atoms=ATOMS, steps=list(STEPS), bins=BINS, cutoff=CUTOFF,
                edges=[i*CUTOFF/BINS for i in range(BINS+1)], group="all", periodic="xyz",
                observable="unordered raw pair counts", bin_convention="left closed, right open",
                weight="equal per frame", processor_grid=[4,2,1], timestep=0.005,
                ensemble="NVE", coord_format="%.17e", histogram_format="%.17g",
                count_absolute_tolerance=PAIR_TOL, coordinate_tolerance=COORD_TOL)


def pin(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pair_counts(points: list, lengths: tuple, bins: int, cutoff: float) -> list[int]:
    if any(not math.isfinite(x) or x<2*cutoff for x in lengths):
        raise ValueError("box does not support the minimum-image cutoff")
    counts=[0]*bins
    for left,right in combinations(points,2):
        delta=[a-b-side*round((a-b)/side) for a,b,side in zip(left,right,lengths)]
        radius=math.sqrt(math.fsum(x*x for x in delta))
        if radius<cutoff:
            counts[int(radius/(cutoff/bins))]+=1
    return counts


def frames(raw: bytes) -> list[dict]:
    lines=raw.decode("ascii").splitlines()
    result=[]
    i=0
    while i<len(lines):
        if lines[i:i+1]!=["ITEM: TIMESTEP"] or lines[i+2:i+5]!=["ITEM: NUMBER OF ATOMS",str(ATOMS),"ITEM: BOX BOUNDS pp pp pp"] or lines[i+8:i+9]!=["ITEM: ATOMS id x y z"]:
            raise ValueError("frame header, atom count or periodic box differs")
        box=[list(map(float,row.split())) for row in lines[i+5:i+8]]
        if any(len(b)!=2 or not all(map(math.isfinite,b)) or b[0]>=b[1] for b in box):
            raise ValueError("invalid periodic bounds")
        points=[]
        for n,row in enumerate(lines[i+9:i+9+ATOMS],1):
            fields=row.split()
            if len(fields)!=4 or fields[0]!=str(n) or not all(re.fullmatch(r"-?\d\.\d{17}e[+-]\d+",x) for x in fields[1:]):
                raise ValueError("incomplete atom identity, order or coordinate precision")
            points.append(tuple(map(float,fields[1:])))
        if len(points)!=ATOMS:
            raise ValueError("incomplete frame")
        result.append(dict(step=int(lines[i+1]),box=box,points=points))
        i+=9+ATOMS
    if [f["step"] for f in result]!=list(STEPS):
        raise ValueError("missing, duplicate or unexpected frame")
    return result


def reference(raw: bytes) -> dict:
    rows=frames(raw)
    counts=[pair_counts(f["points"],tuple(b-a for a,b in f["box"]),BINS,CUTOFF) for f in rows]
    return dict(steps=list(STEPS),bins=BINS,counts=counts,mean=[sum(b)/len(rows) for b in zip(*counts)],
                frames_sha256=pin(raw),contract=CONTRACT)


def read_histograms(text: str, steps, bins: int, cutoff: float, atoms: int) -> list[list[float]]:
    """Invert LAMMPS' cumulative coordination number for a single all-atom species."""
    lines=[s.split() for s in text.splitlines() if s.strip() and not s.startswith("#")]
    i=0
    counts=[]
    for step in steps:
        if i>=len(lines) or lines[i]!=[str(step),str(bins)]:
            raise ValueError("missing frame, duplicate frame or wrong bin count")
        i+=1
        prev=0.
        frame=[]
        for b in range(bins):
            if i>=len(lines) or len(lines[i])!=3 or lines[i][0]!=str(b+1):
                raise ValueError("incomplete histogram")
            radius,coord=map(float,lines[i][1:])
            if not math.isfinite(coord) or abs(radius-(b+.5)*cutoff/bins)>1e-13 or not math.isfinite(radius):
                raise ValueError("wrong bin, radius or nonfinite coordination")
            frame.append((coord-prev)*atoms/2)
            prev=coord
            i+=1
        counts.append(frame)
    if i!=len(lines):
        raise ValueError("unexpected histogram output")
    return counts


def check(per: bytes, aggregate: bytes, expected: dict, saved: bytes | None = None,
          private: bytes | None = None) -> dict:
    if expected["contract"]!=CONTRACT:
        raise ValueError("trajectory reference contract differs")
    counts=read_histograms(per.decode(),STEPS,BINS,CUTOFF,ATOMS)
    means=read_histograms(aggregate.decode(),STEPS,BINS,CUTOFF,ATOMS)
    errors=[(abs(a-b),str(step),i) for step,values,truth in zip(STEPS,counts,expected["counts"],strict=True)
            for i,(a,b) in enumerate(zip(values,truth,strict=True))]
    for n,values in enumerate(means,1):
        truth=[sum(b)/n for b in zip(*expected["counts"][:n])]
        errors.extend((abs(a-b),f"mean-through-{STEPS[n-1]}",i) for i,(a,b) in enumerate(zip(values,truth,strict=True)))
    worst=max(errors)
    coordinate_error=None
    if saved is not None:
        if private is None or pin(private)!=expected["frames_sha256"]:
            raise ValueError("missing or changed private frames")
        coordinate_error=0.
        for observed,truth in zip(frames(saved),frames(private),strict=True):
            if observed["box"]!=truth["box"]:
                raise ValueError("sampled box differs")
            coordinate_error=max(coordinate_error,max(abs(x-y) for p,q in zip(observed["points"],truth["points"])
                                                      for x,y in zip(p,q)))
    return dict(passed=worst[0]<=PAIR_TOL and (coordinate_error is None or coordinate_error<=COORD_TOL),
                max_bin_error=worst[0],location=dict(frame=worst[1],bin=worst[2]),max_coordinate_error=coordinate_error,
                counts=counts,aggregate=means[-1],per_sha256=pin(per),aggregate_sha256=pin(aggregate))
