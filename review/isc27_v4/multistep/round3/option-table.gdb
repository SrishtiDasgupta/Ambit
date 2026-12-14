set pagination off
set breakpoint pending on
break getopt_long
commands
silent
python
import gdb,json
base=gdb.parse_and_eval('(char *)$rcx')
opts={}
i=0
while int((base+i*32).cast(gdb.lookup_type('char').pointer().pointer()).dereference()):
    p=base+i*32
    name=p.cast(gdb.lookup_type('char').pointer().pointer()).dereference().string()
    integer=gdb.lookup_type('int').pointer()
    opts[name]=[int((p+8).cast(integer).dereference()),int((p+24).cast(integer).dereference())]
    i+=1
print("TABLE "+json.dumps(dict(short=gdb.parse_and_eval('(char *)$rdx').string(),long=opts),sort_keys=True))
end
continue
end
run
