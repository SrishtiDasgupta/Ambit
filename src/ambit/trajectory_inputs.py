"""Generate LAMMPS inputs from the retained Lennard-Jones physical specification."""
from __future__ import annotations

from .trajectory_science import BINS, STEPS

APP="/opt/ambit/lammps/bin/lmp"
FRAME="/output/frames.dump"


def scripts(retained: str) -> dict[str,str]:
    initial,rest=retained.split("lattice fcc",1)
    initial+="lattice fcc"+rest.split("fix integrator",1)[0]
    header=retained.split("lattice fcc",1)[0]
    forces=retained[retained.index("mass 1"):retained.index("velocity all")]
    def run(kind, input_file, output, prefix=""):
        start=header+f"read_data {input_file}\n"+forces
        measured=("compute pairs all rdf "+str(BINS)+"\n"+
            "fix single all ave/time 4 1 4 c_pairs[1] c_pairs[3] mode vector start 4 ave one file "+output+"/"+prefix+'per.dat format " %.17g"\n'+
            "fix mean all ave/time 4 1 4 c_pairs[1] c_pairs[3] mode vector start 4 ave running file "+output+"/"+prefix+'mean.dat format " %.17g"\n')
        dump=("dump frames all custom 4 "+output+"/frames.dump id x y z\n"+
              'dump_modify frames sort id delay 4 pbc yes format line "%d %.17e %.17e %.17e"\n')
        if kind=="analyze":
            return start+measured+"rerun "+output+"/frames.dump first 4 last 12 every 4 dump x y z box yes\n"
        return (start+"fix integrator all nve\ntimestep 0.005\nrun 1\n"+
                (measured if kind in ("in-run","reference") else "")+
                (dump if kind in ("produce","reference") else "")+f"run {STEPS[-1]-1}\n")
    reference=(initial+"write_data /work/system.data nocoeff\nclear\n"+
               run("reference","/work/system.data","/work")+"clear\n"+
               run("in-run","/work/system.data","/work","repeat-")+"clear\n"+
               run("analyze","/work/system.data","/work","rerun-"))
    return {"reference.in":reference,**{name+".in":run(name,"/job-inputs/system.data","/output")
                                         for name in ("in-run","produce","analyze")}}
