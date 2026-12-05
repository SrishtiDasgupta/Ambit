"""Execute the production collector cleanup order with racing producer models.

These C regressions prove lifecycle ordering and error preservation, not kernel
detach synchronization. Native shutdown accounting remains a separate gate.
"""
from pathlib import Path
import shutil
import subprocess

import pytest


def c_function(source,name):
    start=source.index('static int '+name+'(')
    opening=source.index('{',start)
    depth=1; end=opening+1
    while depth:
        depth+=(source[end]=='{')-(source[end]=='}'); end+=1
    return source[start:end]


@pytest.mark.parametrize('all_programs',[False,True])
@pytest.mark.parametrize('fault',[0,1,2,3,4],ids=['clean','detach-error','drain-error','prior-error','open-call-timeout'])
def test_collector_detaches_before_last_drain_and_counter_snapshot(tmp_path,all_programs,fault):
    compiler=shutil.which('cc')
    if compiler is None:
        pytest.skip('C compiler required')
    root=Path(__file__).resolve().parents[2]
    source=(root/'src/ambit/sensors/network/network_connect_qualification_collector_v01.c').read_text()
    cleanup=source.split('\ncleanup:\n',1)[1].split('    if (ambit_record_output_sync_v01(output.descriptor',1)[0]
    # The actual cleanup must own link destruction exactly once, before drain;
    # a second destruction after terminal publication is not an acceptable fix.
    tail=source.split('    if (write_terminal(terminal_path',1)[1]
    assert 'bpf_link__destroy' not in tail
    helpers='\n'.join(c_function(source,name) for name in ('pending_operations','drain_admitted_calls'))
    admission=c_function(source,'is_admission_section')
    program=r'''
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <time.h>
#define AMBIT_COUNTS_MAP "counts"
#define AMBIT_COLLECTOR_NAME "cleanup-regression"
typedef uint64_t ambit_collector_u64;
typedef uint32_t ambit_collector_u32;
struct bpf_link { int identity; };
struct ring_buffer { int identity; };
struct bpf_object { int identity; };
struct counters { uint64_t kernel; };
struct output_state { int unused; };
static int active,admitting=1,exiting=1,inflight=1,queued=1,submitted=1,polls,clock_ticks;
static ambit_collector_u64 received;
static int detach_error=FAULT==1,drain_error=FAULT==2;
static int bpf_link__destroy(struct bpf_link *link) {
    assert(link!=NULL && active>0); active--;
    if(link->identity==1) admitting=0;
    if(link->identity==2) assert(!inflight || FAULT==2 || FAULT==4);
    if(link->identity==3) {
        assert(!admitting);
        /* Only a reported drain failure or bounded open-call timeout permits
         * cutting off a call whose completion has not yet been observed. */
        assert(!inflight || FAULT==2 || FAULT==4);
        exiting=0;
    }
    if(detach_error) { detach_error=0; return -1; }
    return 0;
}
static int ring_buffer__consume(struct ring_buffer *ring) {
    assert(ring!=NULL && active==0);
    if(queued>0) { queued--; received++; return 1; }
    return 0;
}
static int map_fd(struct bpf_object *object,const char *name) {
    assert(object!=NULL);
    if(strcmp(name,"counts")==0) return 2;
    if(strcmp(name,"ambit_netop3_lifecycle_pending")==0) return 1;
    return -1;
}
static int bpf_map_get_next_key(int fd,const void *key,void *next) {
    assert(fd==1 && key==NULL);
    if(inflight) { *(uint32_t *)next=123; return 0; }
    errno=ENOENT; return -1;
}
static int ring_buffer__poll(struct ring_buffer *ring,int timeout) {
    assert(ring!=NULL && timeout==20 && !admitting && exiting);
    polls++;
    if(drain_error) { drain_error=0; return -5; }
    /* The call entered before shutdown; its result arrives only after entry
     * hooks are removed. Removing its return hook first would lose it. */
    if(inflight && FAULT!=4) { inflight=0; queued++; submitted++; }
    if(queued) { queued--; received++; return 1; }
    return 0;
}
static int test_clock_gettime(clockid_t id,struct timespec *value) {
    assert(id==CLOCK_MONOTONIC); value->tv_sec=clock_ticks++; value->tv_nsec=0; return 0;
}
#define clock_gettime test_clock_gettime
static int aggregate_counters(int fd,struct counters *value) {
    assert(fd==2 && active==0); value->kernel=(uint64_t)submitted; return 0;
}
''' + helpers + r'''
#if defined(AMBIT_COLLECTOR_ATTACH_ALL)
''' + admission + r'''
#endif
int main(void) {
    int ready_fd=-1,runtime_status=FAULT==3?91:0;
    struct counters counts={0};
    struct output_state output={0};
    struct bpf_object backing_object={0},*object=&backing_object;
    struct ring_buffer backing_ring={0},*ring=&backing_ring;
    struct bpf_link backing[3]={{1},{2},{3}};
#if defined(AMBIT_COLLECTOR_ATTACH_ALL)
    struct bpf_link *links[3]={&backing[0],&backing[1],&backing[2]};
    size_t link_count=3U;
    unsigned char admission_links[3]={1,0,0};
    assert(is_admission_section("tracepoint/syscalls/sys_enter_recvmsg"));
    assert(!is_admission_section("tracepoint/syscalls/sys_exit_recvmsg"));
    assert(!is_admission_section("fentry/security_socket_recvmsg"));
    assert(!is_admission_section(NULL));
#else
    struct bpf_link *entry_link=&backing[0],*fentry_link=&backing[1],*exit_link=&backing[2];
#endif
    active=3;
''' + cleanup + r'''
    assert(active==0 && !admitting && !exiting && polls>0);
    assert(received==counts.kernel && queued==0);
    assert(counts.kernel==(FAULT==2 || FAULT==4 ? 1U : 2U));
    if(FAULT==0) assert(runtime_status==0);
    if(FAULT==1) assert(runtime_status!=0);
    if(FAULT==3) assert(runtime_status==91);
    if(FAULT==4) assert(runtime_status==80 && inflight==1 && polls<=3);
    if(FAULT==2) assert(runtime_status==79 && inflight==1);
    return 0;
}
'''
    unit,binary=tmp_path/'cleanup.c',tmp_path/'cleanup'
    unit.write_text(program)
    flags=['-DAMBIT_COLLECTOR_ATTACH_ALL=1'] if all_programs else []
    subprocess.run([compiler,'-std=c11','-Wall','-Wextra','-Werror','-pedantic',
                    f'-DFAULT={fault}',*flags,str(unit),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True,timeout=5)


@pytest.mark.parametrize('fault',[0,1,2],ids=['ordered','attach-error','capacity-error'])
def test_entry_hooks_attach_only_after_return_and_detail_hooks(tmp_path,fault):
    compiler=shutil.which('cc')
    if compiler is None:
        pytest.skip('C compiler required')
    source=(Path(__file__).resolve().parents[2]/'src/ambit/sensors/network/network_connect_qualification_collector_v01.c').read_text()
    helpers='\n'.join(c_function(source,name) for name in ('is_admission_section','attach_ordered_programs'))
    program=r'''
#include <assert.h>
#include <stddef.h>
#include <string.h>
struct bpf_program { const char *section; int index; };
struct bpf_object { struct bpf_program programs[3]; };
struct bpf_link { int index; };
static struct bpf_link backing[3];
static int attached[3],order[3],calls;
#define bpf_object__for_each_program(program,object) \
    for((program)=(object)->programs;(program)<(object)->programs+3;(program)++)
static const char *bpf_program__section_name(struct bpf_program *program) { return program->section; }
static struct bpf_link *bpf_program__attach(struct bpf_program *program) {
    int index=program->index;
    if(index==0) {
        assert(attached[1] && attached[2]);
        if(FAULT==1) return NULL;
    }
    attached[index]=1; order[calls++]=index; backing[index].index=index; return &backing[index];
}
static long libbpf_get_error(struct bpf_link *link) { return link==NULL?-1:0; }
static int bpf_link__destroy(struct bpf_link *link) { (void)link; return 0; }
''' + helpers + r'''
int main(void) {
    struct bpf_object object={{{"tracepoint/syscalls/sys_enter_recvfrom",0},
        {"fentry/security_socket_recvmsg",1},{"tracepoint/syscalls/sys_exit_recvfrom",2}}};
    struct bpf_link *links[3]={0}; unsigned char admission_links[3]={0};
    size_t link_count=0U;
    int result=attach_ordered_programs(&object,links,admission_links,FAULT==2?2U:3U,&link_count);
    assert(order[0]==1 && order[1]==2);
    if(FAULT) { assert(result!=0 && link_count==2 && !attached[0]); }
    else {
        assert(result==0 && link_count==3 && order[2]==0);
        assert(admission_links[0]==0 && admission_links[1]==0 && admission_links[2]==1);
    }
    return 0;
}
'''
    unit,binary=tmp_path/'startup.c',tmp_path/'startup'
    unit.write_text(program)
    subprocess.run([compiler,'-std=c11','-Wall','-Wextra','-Werror','-pedantic',
                    f'-DFAULT={fault}',str(unit),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True,timeout=5)
