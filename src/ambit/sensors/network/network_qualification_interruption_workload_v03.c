#define _POSIX_C_SOURCE 200809L

#include <arpa/inet.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

static int parse_fd(const char *text, int *result)
{
    char *end = NULL;
    long value;
    errno = 0;
    value = strtol(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0' || value < 3 || value > INT32_MAX)
        return -1;
    *result = (int)value;
    return 0;
}

static int write_all(int descriptor, const char *data, size_t size)
{
    while (size > 0U) {
        ssize_t count = write(descriptor, data, size);
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) return -1;
        data += (size_t)count;
        size -= (size_t)count;
    }
    return 0;
}

int main(int argc, char **argv)
{
    struct sockaddr_in remote = {0};
    char release;
    int ready_fd = -1;
    int release_fd = -1;
    int descriptor;

    if (argc == 2 && strcmp(argv[1], "--help") == 0) {
        puts("usage: network-qualification-interruption-workload-v03 READY_FD RELEASE_FD");
        return 0;
    }
    if (argc != 3 || parse_fd(argv[1], &ready_fd) != 0
        || parse_fd(argv[2], &release_fd) != 0 || ready_fd == release_fd)
        return 64;
    descriptor = socket(AF_INET, SOCK_STREAM, 0);
    remote.sin_family = AF_INET;
    remote.sin_port = htons(9U);
    if (descriptor < 0 || inet_pton(AF_INET, "192.0.2.1", &remote.sin_addr) != 1
        || write_all(ready_fd, "1", 1U) != 0 || close(ready_fd) != 0)
        return 70;
    if (read(release_fd, &release, 1U) != 1 || release != 'R'
        || close(release_fd) != 0)
        return 70;
    (void)connect(descriptor, (struct sockaddr *)&remote, sizeof(remote));
    (void)close(descriptor);
    return 71;
}
