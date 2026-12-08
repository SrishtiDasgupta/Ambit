/* Darshan capability witness. One independent rank log per Slurm task. */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

static int read_one(const char *path)
{
    char byte;
    int fd = open(path, O_RDONLY);
    if (fd < 0)
        return -1;
    ssize_t got = read(fd, &byte, 1);
    int status = close(fd);
    return got == 1 && status == 0 ? 0 : -1;
}

int main(int argc, char **argv)
{
    const char *rank = getenv("SLURM_PROCID");
    char private_path[4096];
    char missed[4096];
    int fd;
    if (argc != 2 || !rank || *rank < '0' || *rank > '3' || rank[1] != '\0')
        return 2;
    int n = snprintf(private_path, sizeof(private_path), "%s/rank-%s", argv[1], rank);
    if (n <= 0 || (size_t)n >= sizeof(private_path))
        return 2;
    n = snprintf(missed, sizeof(missed), "%s/absent-%s", argv[1], rank);
    if (n <= 0 || (size_t)n >= sizeof(missed))
        return 2;
    char shared[4096];
    n = snprintf(shared, sizeof(shared), "%s/shared", argv[1]);
    if (n <= 0 || (size_t)n >= sizeof(shared))
        return 2;
    if (read_one(shared) != 0 || read_one(private_path) != 0)
        return 1;
    if (*rank == '3') {
        fd = open(missed, O_RDONLY);
        if (fd >= 0) {
            close(fd);
            return 1;
        }
        if (errno != ENOENT)
            return 1;
    }
    printf("{\"rank\":%s,\"verified_successful_opens\":2,\"verified_enoent\":%s}\n",
           rank, *rank == '3' ? "true" : "false");
    return 0;
}
