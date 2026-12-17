import shlex

def cases(window,root,calls,config):
    if window!="H":
        raise ValueError(window)
    return [(calls[key],"sbatch --parsable --wait -p ambit -N1 -n1 -w white-lion-node"+str(node)+
             " --time=5 --chdir="+shlex.quote(str(root))+" "+shlex.quote(str(root/(key+".sh"))),{"timeout":480})
            for key,node in (("writer",1),("reader",2))]
