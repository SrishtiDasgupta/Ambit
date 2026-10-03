#define _GNU_SOURCE

#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/statfs.h>

#include <linux/magic.h>


#define AMBIT_CGROUP_HANDLE_BYTES 8U


static int read_cgroup_id(const char *path, uint64_t *result)
{
    struct file_handle *handle;
    struct statfs filesystem;
    int mount_id = 0;
    int status;

    if (
        path == NULL
        || result == NULL
        || statfs(path, &filesystem) != 0
        || (unsigned long)filesystem.f_type != (unsigned long)CGROUP2_SUPER_MAGIC
    )
        return -1;
    handle = calloc(1U, sizeof(*handle) + AMBIT_CGROUP_HANDLE_BYTES);
    if (handle == NULL)
        return -1;
    handle->handle_bytes = AMBIT_CGROUP_HANDLE_BYTES;
    status = name_to_handle_at(AT_FDCWD, path, handle, &mount_id, 0);
    if (status != 0 || handle->handle_bytes != AMBIT_CGROUP_HANDLE_BYTES) {
        free(handle);
        return -1;
    }
    memcpy(result, handle->f_handle, sizeof(*result));
    free(handle);
    return *result == 0U ? -1 : 0;
}


int main(int argc, char **argv)
{
    uint64_t cgroup_id = 0U;

    if (argc != 3 || strcmp(argv[1], "--cgroup") != 0 || argv[2][0] != '/') {
        fputs(
            "usage: ambit-calibration-cgroup-id-v01 --cgroup ABSOLUTE_PATH\n",
            stderr
        );
        return 2;
    }
    if (read_cgroup_id(argv[2], &cgroup_id) != 0) {
        fputs("failed to read cgroup-v2 identity\n", stderr);
        return 3;
    }
    if (printf("ambit-cgroup-id-v0.1 %" PRIu64 "\n", cgroup_id) < 0) {
        fputs("failed to write cgroup-v2 identity\n", stderr);
        return 4;
    }
    return fflush(stdout) == 0 ? 0 : 4;
}
