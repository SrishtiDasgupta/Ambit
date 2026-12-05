/* Read-only native BPF inventory for Stage P. Counter reads use the pinned ABI. */
#include <bpf/bpf.h>
#include <bpf/libbpf.h>
#include <errno.h>
#include <inttypes.h>
#include <linux/bpf.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static int programs(void)
{
    __u32 id = 0;
    int first = 1;
    printf("[");
    while (bpf_prog_get_next_id(id, &id) == 0) {
        struct bpf_prog_info info = {0};
        __u32 size = sizeof(info);
        int fd = bpf_prog_get_fd_by_id(id);
        if (fd < 0 && errno == ENOENT) continue;
        if (fd < 0 || bpf_obj_get_info_by_fd(fd, &info, &size) != 0) return 1;
        printf("%s{\"id\":%u,\"name\":\"%s\",\"tag\":\"", first ? "" : ",", id, info.name);
        for (size_t i = 0; i < sizeof(info.tag); ++i) printf("%02x", info.tag[i]);
        printf("\",\"type\":%u}", info.type);
        close(fd);
        first = 0;
    }
    puts("]");
    return errno != ENOENT;
}

static int counter(__u32 id, const char *role)
{
    struct bpf_map_info info = {0};
    __u32 length = sizeof(info);
    int fd = bpf_map_get_fd_by_id(id);
    if (fd < 0 || bpf_obj_get_info_by_fd(fd, &info, &length) != 0) return 1;
    int network = strcmp(role, "network-connect") == 0 || strcmp(role, "network-transfer") == 0;
    int diagnostic = network && info.type == BPF_MAP_TYPE_PERCPU_HASH && info.value_size == 8
                     && info.key_size <= 4 && info.max_entries <= 32;
    int main_counts = (strcmp(info.name, "ambit_counts") == 0 || strcmp(info.name, "dns2_counts") == 0 ||
                       (network && info.value_size == 19 * 8)) && info.max_entries == 1
                      && (info.type == BPF_MAP_TYPE_PERCPU_ARRAY || info.type == BPF_MAP_TYPE_ARRAY);
    printf("{\"id\":%u,\"name\":\"%s\",\"type\":%u,\"bytes_value\":%u", id, info.name, info.type, info.value_size);
    if (main_counts || diagnostic) {
        if (info.value_size % 8 != 0) return 1;
        int ncpu = info.type == BPF_MAP_TYPE_ARRAY ? 1 : libbpf_num_possible_cpus();
        if (ncpu <= 0) return 1;
        size_t fields = info.value_size / 8;
        uint64_t *values = calloc((size_t)ncpu, info.value_size);
        if (values == NULL) return 1;
        __u32 key = 0, prior = 0;
        int first = 1;
        printf(",\"counters\":{");
        while (bpf_map_get_next_key(fd, first ? NULL : &prior, &key) == 0) {
            if (bpf_map_lookup_elem(fd, &key, values) != 0) return 1;
            printf("%s\"%u\":[", first ? "" : ",", key);
            for (size_t i = 0; i < fields; ++i) {
                uint64_t sum = 0;
                for (int cpu = 0; cpu < ncpu; ++cpu) sum += values[(size_t)cpu * fields + i];
                printf("%s%" PRIu64, i ? "," : "", sum);
            }
            printf("]");
            first = 0;
            prior = key;
        }
        if (errno != ENOENT) return 1;
        printf("}");
        free(values);
    }
    puts("}");
    close(fd);
    return 0;
}

static int link_info(__u32 id)
{
    struct bpf_link_info info = {0};
    __u32 length = sizeof(info);
    int fd = bpf_link_get_fd_by_id(id);
    if (fd < 0 || bpf_obj_get_info_by_fd(fd, &info, &length) != 0) return 1;
    printf("{\"id\":%u,\"type\":%u,\"prog_id\":%u}\n", id, info.type, info.prog_id);
    close(fd);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 2 && strcmp(argv[1], "programs") == 0) return programs();
    if (argc < 3) return 2;
    if (argc == 4 && strcmp(argv[1], "write-tracepoint") == 0) {
        char *end;
        long pid = strtol(argv[2], &end, 10);
        if (*end || pid <= 0 || pid > INT32_MAX) return 2;
        long fd = strtol(argv[3], &end, 10);
        if (*end || fd < 0 || fd > INT32_MAX) return 2;
        char name[256] = {0};
        __u32 size = sizeof(name), program = 0, type = 0;
        __u64 offset = 0, address = 0;
        if (bpf_task_fd_query((int)pid, (int)fd, 0, name, &size, &program, &type,
                              &offset, &address) != 0 || type != BPF_FD_TYPE_TRACEPOINT
                || !program || strcmp(name, "sys_exit_write") != 0) return 1;
        printf("{\"prog_id\":%u,\"event\":\"sys_exit_write\",\"fd_type\":\"tracepoint\","
               "\"pid\":%ld,\"fd\":%ld}\n", program, pid, fd);
        return 0;
    }
    if (argc >= 4 && strcmp(argv[1], "maps") == 0) {
        printf("[");
        for (int i = 3; i < argc; ++i) {
            char *tail;
            unsigned long map = strtoul(argv[i], &tail, 10);
            if (*tail || !map || map > UINT32_MAX) return 2;
            if (i > 3) printf(",");
            if (counter((__u32)map, argv[2]) != 0) return 1;
        }
        puts("]");
        return 0;
    }
    char *end;
    unsigned long id = strtoul(argv[2], &end, 10);
    if (*end || !id || id > UINT32_MAX) return 2;
    if (argc == 3 && strcmp(argv[1], "link") == 0) return link_info((__u32)id);
    return 2;
}
