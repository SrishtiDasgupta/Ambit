#include "filesystem_runtime_v01.h"
#include <assert.h>
#include <string.h>
/* PRODUCTION_STRUCTS */
struct trace_event_raw_sys_exit { long ret; };
static int ambit_pending_entry,ambit_pending_object,ambit_events,present;
static struct pending_entry_v01 entry;
static struct ambit_filesystem_open_record_v01 emitted;
static struct ambit_filesystem_kernel_counters_v01 counts;
struct output_state { ambit_fs_u64 records_written,abi_records_rejected,write_failures; };
static ambit_fs_u64 bpf_get_current_cgroup_id(void) { return 99; }
static ambit_fs_u64 bpf_get_current_pid_tgid(void) { return 42; }
static ambit_fs_u64 bpf_ktime_get_boot_ns(void) { return 100; }
static ambit_fs_u32 bpf_get_smp_processor_id(void) { return 0; }
static int matched_scope(ambit_fs_u64 id) { return id==99; }
static struct ambit_filesystem_kernel_counters_v01 *counters(void) { return &counts; }
static void *bpf_map_lookup_elem(const void *map,const void *key)
{
    assert(*(const ambit_fs_u32 *)key==42);
    return map==&ambit_pending_entry && present ? &entry : NULL;
}
static int bpf_map_delete_elem(const void *map,const void *key)
{
    assert(*(const ambit_fs_u32 *)key==42);
    if (map==&ambit_pending_entry) present=0;
    return 0;
}
static void *bpf_ringbuf_reserve(const void *map,size_t size,unsigned flags)
{
    assert(map==&ambit_events && size==sizeof(emitted) && flags==0); return &emitted;
}
static void bpf_ringbuf_submit(void *data,unsigned flags) { assert(data==&emitted && flags==0); }
/* PRODUCTION_FUNCTIONS */
int main(void)
{
    struct trace_event_raw_sys_exit call={7};
    struct ambit_filesystem_runtime_result_v01 result;
    struct output_state output={1,0,0};
    /* The entry happened before recording: retain the unmatched return count. */
    assert(on_sys_exit_openat(&call)==0);
    assert(counts.unadmitted_exits==1 && counts.syscall_exits_observed==1);
    assert(counts.pending_misses==0 && counts.kernel_operations_observed==0);
    /* An admitted operation still requires its entry, output and exact counts. */
    present=1; counts.syscall_entries_observed=1; entry.cgroup_id=99; entry.entry_boot_ns=90;
    entry.pid=42; entry.tgid=42;
    assert(on_sys_exit_openat(&call)==0 && !present);
    result.kernel=counts; result.userspace_events_received=1;
    assert(clean_result(AMBIT_FILESYSTEM_RUNTIME_OK,&result,&output));
    assert(emitted.entry_boot_ns==90 && emitted.exit_boot_ns==100 && emitted.pid==42);
    /* Losing an admitted entry must still fail even with an unmatched return. */
    counts.syscall_entries_observed++;
    assert(on_sys_exit_openat(&call)==0);
    result.kernel=counts;
    assert(!clean_result(AMBIT_FILESYSTEM_RUNTIME_OK,&result,&output));
    counts.syscall_entries_observed--;
    result.kernel=counts;
    assert(clean_result(AMBIT_FILESYSTEM_RUNTIME_OK,&result,&output));
    result.kernel.pending_update_failures=1;
    assert(!clean_result(AMBIT_FILESYSTEM_RUNTIME_OK,&result,&output));
    return 0;
}
