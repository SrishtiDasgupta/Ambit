#include "filesystem_bpf_load_v01.h"
#include <assert.h>
#include <stddef.h>
#include <string.h>
#define BPF_MAP_TYPE_RINGBUF 27
#define BPF_MAP_TYPE_PERCPU_ARRAY 6
struct bpf_object { int unused; };
struct bpf_map { int kind; };
static struct bpf_object object;
static struct bpf_map events={BPF_MAP_TYPE_RINGBUF},counts={BPF_MAP_TYPE_PERCPU_ARRAY};
static int loaded,closed;
static unsigned test_euid(void) { return 0; }
#define geteuid test_euid
static int valid_ring_capacity(ambit_fs_u32 value) { return value==4096; }
static int maps_are_unpinned(const struct bpf_object *value) { assert(value==&object); return 1; }
static struct bpf_object *bpf_object__open_file(const char *name,const void *options)
{ assert(strcmp(name,"fixture.o")==0 && options==NULL); return &object; }
static long libbpf_get_error(const void *value) { assert(value==&object); return 0; }
static void bpf_object__close(struct bpf_object *value) { assert(value==&object); closed++; }
static struct bpf_map *bpf_object__find_map_by_name(struct bpf_object *value,const char *name)
{ assert(value==&object); return strcmp(name,"ambit_events")==0 ? &events : &counts; }
static int bpf_map__type(const struct bpf_map *value)
{ return value==&counts && FAULT==2 ? 1 : value->kind; }
static size_t bpf_map__value_size(const struct bpf_map *value)
{ assert(value==&counts); return sizeof(struct ambit_filesystem_kernel_counters_v01)-(FAULT==1 ? 8U : 0U); }
static int bpf_map__set_max_entries(struct bpf_map *value,ambit_fs_u32 capacity)
{ assert(value==&events && capacity==4096); return 0; }
static int bpf_object__load(struct bpf_object *value) { assert(value==&object); loaded++; return 0; }
/* PRODUCTION_FUNCTIONS */
int main(void)
{
    struct ambit_filesystem_bpf_load_v01 state;
    enum ambit_filesystem_bpf_load_status_v01 status=ambit_filesystem_bpf_load_v01("fixture.o",4096,&state);
    if (FAULT==0) assert(status==AMBIT_FILESYSTEM_BPF_LOAD_OK && loaded==1 && closed==0);
    else assert(status==AMBIT_FILESYSTEM_BPF_LOAD_OBJECT && loaded==0 && closed==1 && state.object==NULL);
    return 0;
}
