/* Compile twice, defining AMBIT_ALLOC_FILTER for the salloc client filter. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include <slurm/spank.h>

static void emit(const char *kind, uint32_t job, uint32_t step)
{
    const int saved_errno = errno;
    const struct sockaddr_un address = {
        .sun_family = AF_UNIX,
        .sun_path = "/run/ambit-launcher/receipts.sock"
    };
    char payload[96];
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    if (fd >= 0) {
        int count = snprintf(payload, sizeof(payload), "1 %s %u %u", kind, job, step);
        if (count > 0 && (size_t)count < sizeof(payload))
            (void)sendto(fd, payload, (size_t)count, MSG_NOSIGNAL,
                         (const struct sockaddr *)&address, sizeof(address));
        (void)close(fd);
    }
    errno = saved_errno;
}

#ifdef AMBIT_ALLOC_FILTER
const char plugin_name[] = "AMBIT allocator receipt";
const char plugin_type[] = "cli_filter/ambit_receipt";
const uint32_t plugin_version = SLURM_VERSION_NUMBER;
/* The opaque option structure is never dereferenced. */
struct slurm_opt;
int cli_filter_p_setup_defaults(struct slurm_opt *opts, bool early)
{
    (void)opts;
    (void)early;
    return 0;
}
int cli_filter_p_pre_submit(struct slurm_opt *opts, int offset)
{
    (void)opts;
    (void)offset;
    return 0;
}
void cli_filter_p_post_submit(int offset, uint32_t job, uint32_t step)
{
    char path[64];
    const char expected[] = "/usr/bin/salloc";
    ssize_t len = readlink("/proc/self/exe", path, sizeof(path));
    if (offset == 0 && len == (ssize_t)(sizeof(expected) - 1) &&
        memcmp(path, expected, sizeof(expected) - 1) == 0)
        emit("allocation", job, step);
}
#else
SPANK_PLUGIN(ambit_launcher_receipt, 1)
int slurm_spank_local_user_init(spank_t context, int argc, char **argv)
{
    uint32_t job, step;
    (void)argc;
    (void)argv;
    if (spank_context() == S_CTX_LOCAL &&
        spank_get_item(context, S_JOB_ID, &job) == ESPANK_SUCCESS &&
        spank_get_item(context, S_JOB_STEPID, &step) == ESPANK_SUCCESS)
        emit("step", job, step);
    return ESPANK_SUCCESS;
}
#endif
