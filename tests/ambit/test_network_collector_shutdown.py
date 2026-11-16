"""Execute the production collector cleanup order with racing producer models.

These C regressions prove lifecycle ordering and error preservation, not kernel
detach synchronization. Native shutdown accounting remains a separate gate.
"""
from pathlib import Path
import shutil
import subprocess

import pytest


@pytest.mark.parametrize('all_programs',[False,True])
@pytest.mark.parametrize('fault',[0,1,2,3],ids=['clean','detach-error','drain-error','prior-error'])
def test_collector_detaches_before_last_drain_and_counter_snapshot(tmp_path,all_programs,fault):
    compiler=shutil.which('cc')
    if compiler is None:
        pytest.skip('C compiler required')
    root=Path(__file__).resolve().parents[2]
    source=(root/'src/ambit/sensors/network/network_connect_qualification_collector_v01.c').read_text()
    cleanup=source.split('\ncleanup:\n',1)[1].split('    if (fsync(output.descriptor)',1)[0]
    # The actual cleanup must own link destruction exactly once, before drain;
    # a second destruction after terminal publication is not an acceptable fix.
    tail=source.split('    if (write_terminal(terminal_path',1)[1]
    assert 'bpf_link__destroy' not in tail
    program=r'''
#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>
#define AMBIT_COUNTS_MAP "counts"
typedef uint64_t ambit_collector_u64;
struct bpf_link { int identity; };
struct ring_buffer { int identity; };
struct bpf_object { int identity; };
struct counters { uint64_t kernel; };
static int active,queued=1,submitted=1;
static int detach_error=FAULT==1,drain_error=FAULT==2;
static int bpf_link__destroy(struct bpf_link *link) {
    assert(link!=NULL && active>0); active--;
    /* Another attached hook produces a final event while detachment proceeds.
     * It must be drained and counted, rather than hidden by a counter reset. */
    if(active==1) { queued++; submitted++; }
    if(detach_error) { detach_error=0; return -1; }
    return 0;
}
static int ring_buffer__consume(struct ring_buffer *ring) {
    assert(ring!=NULL && active==0);
    if(drain_error) { drain_error=0; return -5; }
    if(queued>0) { queued--; return 1; }
    return 0;
}
static int map_fd(struct bpf_object *object,const char *name) {
    assert(object!=NULL && strcmp(name,"counts")==0); return 1;
}
static int aggregate_counters(int fd,struct counters *value) {
    assert(fd==1 && active==0); value->kernel=(uint64_t)submitted; return 0;
}
int main(void) {
    int ready_fd=-1,runtime_status=FAULT==3?91:0;
    ambit_collector_u64 received=0;
    struct counters counts={0};
    struct bpf_object backing_object={0},*object=&backing_object;
    struct ring_buffer backing_ring={0},*ring=&backing_ring;
    struct bpf_link backing[3]={{1},{2},{3}};
#if defined(AMBIT_COLLECTOR_ATTACH_ALL)
    struct bpf_link *links[3]={&backing[0],&backing[1],&backing[2]};
    size_t link_count=3U;
#else
    struct bpf_link *entry_link=&backing[0],*fentry_link=&backing[1],*exit_link=&backing[2];
#endif
    active=3;
''' + cleanup + r'''
    assert(active==0 && counts.kernel==2);
    if(FAULT==2) { assert(runtime_status!=0); assert(received==0 && queued==2); }
    else { assert(received==counts.kernel && queued==0); }
    if(FAULT==0) assert(runtime_status==0);
    if(FAULT==1) assert(runtime_status!=0);
    if(FAULT==3) assert(runtime_status==91);
    return 0;
}
'''
    unit,binary=tmp_path/'cleanup.c',tmp_path/'cleanup'
    unit.write_text(program)
    flags=['-DAMBIT_COLLECTOR_ATTACH_ALL=1'] if all_programs else []
    subprocess.run([compiler,'-std=c11','-Wall','-Wextra','-Werror','-pedantic',
                    f'-DFAULT={fault}',*flags,str(unit),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True,timeout=5)
