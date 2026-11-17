#define _POSIX_C_SOURCE 200809L
#include "filesystem_runtime_v01.h"
#include <assert.h>
#include <errno.h>
#include <string.h>
#include <time.h>
struct bpf_link { int index; };
struct ring_buffer { int unused; };
static int admitting=1,pending=1,live=3,polls,ticks,queued;
static struct ambit_filesystem_runtime_v01 *running;
static int bpf_link__destroy(struct bpf_link *link)
{
    assert(link!=NULL && live>0); live--;
    if (link->index==0) admitting=0;
    else {
        assert(!admitting);
        assert(!pending || FAULT==2 || FAULT==3 || FAULT==4 || FAULT==5 || FAULT==6);
    }
    return FAULT==1 && link->index==0 ? -1 : 0;
}
static int bpf_map_get_next_key(int fd,const void *key,void *next)
{
    assert(fd==3 && key==NULL);
    if (FAULT==5) { errno=EIO; return -1; }
    if (pending) { *(ambit_fs_u32 *)next=42; return 0; }
    errno=ENOENT; return -1;
}
static int ring_buffer__poll(struct ring_buffer *ring,int timeout)
{
    assert(ring!=NULL && timeout==20 && !admitting && live==2);
    polls++;
    if (FAULT==2) return -EIO;
    if (FAULT!=4) { pending=0; queued=1; }
    return 0;
}
static int test_clock_gettime(clockid_t id,struct timespec *value)
{
    assert(id==CLOCK_MONOTONIC);
    if (FAULT==6) return -1;
    value->tv_sec=ticks++; value->tv_nsec=0; return 0;
}
#define clock_gettime test_clock_gettime
static int ring_buffer__consume(struct ring_buffer *ring)
{
    assert(ring!=NULL && live==0);
    if (FAULT==8) return -EIO;
    if (queued) { queued=0; running->userspace_events_received++; return 1; }
    return 0;
}
static int aggregate_counters(int fd,struct ambit_filesystem_kernel_counters_v01 *result)
{
    assert(fd==2 && live==0);
    result->syscall_entries_observed=1;
    result->kernel_operations_observed=pending ? 0 : 1;
    result->syscall_exits_observed=result->kernel_operations_observed+2;
    result->unadmitted_exits=2;
    return FAULT==7 ? -1 : 0;
}
static void release_runtime(struct ambit_filesystem_runtime_v01 *state)
{
    assert(live==0);
    assert(!state->links[0] && !state->links[1] && !state->links[2]);
    state->active=0;
}
/* PRODUCTION_FUNCTIONS */
int main(void)
{
    struct ambit_filesystem_runtime_v01 state;
    struct ambit_filesystem_runtime_result_v01 result;
    struct bpf_link links[3]={{0},{1},{2}};
    struct ring_buffer ring={0};
    enum ambit_filesystem_runtime_status_v01 status;
    memset(&state,0,sizeof(state));
    state.active=1; state.ring=&ring; state.counters_map_fd=2; state.pending_map_fd=3;
    state.callback_failed=FAULT==3;
    for (int i=0;i<3;i++) state.links[i]=&links[i];
    running=&state;
    status=ambit_filesystem_runtime_stop_v01(&state,&result);
    assert(live==0 && !admitting && !state.active);
    assert(result.kernel.unadmitted_exits==2);
    if (FAULT==0) assert(status==AMBIT_FILESYSTEM_RUNTIME_OK && !pending && polls==1
        && result.userspace_events_received==1 && !queued);
    else assert(status!=AMBIT_FILESYSTEM_RUNTIME_OK);
    if (FAULT==4) assert(status==AMBIT_FILESYSTEM_RUNTIME_PENDING && pending && polls<=3);
    if (FAULT==3) assert(status==AMBIT_FILESYSTEM_RUNTIME_CALLBACK);
    return 0;
}
