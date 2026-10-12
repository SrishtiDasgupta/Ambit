#define _POSIX_C_SOURCE 200809L

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/types.h>
#include <unistd.h>

static int write_all(int descriptor, const char *buffer, size_t size)
{
    while (size > 0U) {
        ssize_t written = write(descriptor, buffer, size);

        if (written < 0 && errno == EINTR)
            continue;
        if (written <= 0)
            return -1;
        buffer += (size_t)written;
        size -= (size_t)written;
    }
    return 0;
}

int main(int argc, char **argv)
{
    struct sockaddr_in endpoint;
    char result[512];
    char *end = NULL;
    unsigned long parsed_port;
    int descriptor = -1;
    int output = -1;
    int length;
    int status = 1;

    if (argc != 3 || argv[1] == NULL || argv[2] == NULL || argv[2][0] != '/') {
        fputs("usage: network-connect-workload-v01 PORT ABSOLUTE_RESULT\n", stderr);
        return 64;
    }
    errno = 0;
    parsed_port = strtoul(argv[1], &end, 10);
    if (errno != 0 || end == argv[1] || *end != '\0' || parsed_port == 0U
        || parsed_port > 65535U) {
        fputs("invalid TCP port\n", stderr);
        return 64;
    }
    memset(&endpoint, 0, sizeof(endpoint));
    endpoint.sin_family = AF_INET;
    endpoint.sin_port = htons((uint16_t)parsed_port);
    if (inet_pton(AF_INET, "127.0.0.1", &endpoint.sin_addr) != 1)
        return 70;
    descriptor = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (descriptor < 0)
        goto cleanup;
    if (connect(descriptor, (const struct sockaddr *)&endpoint, sizeof(endpoint)) != 0)
        goto cleanup;
    length = snprintf(
        result,
        sizeof(result),
        "{\"address\":\"127.0.0.1\",\"family\":\"ipv4\"," 
        "\"outcome\":\"succeeded\",\"pid\":%ld,\"port\":%lu," 
        "\"schema_version\":\"ambit.network-connect-calibration-workload/v0.1\"}\n",
        (long)getpid(),
        parsed_port
    );
    if (length <= 0 || (size_t)length >= sizeof(result))
        goto cleanup;
    output = open(argv[2], O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (output < 0 || write_all(output, result, (size_t)length) != 0
        || fsync(output) != 0)
        goto cleanup;
    status = 0;

cleanup:
    if (output >= 0 && close(output) != 0)
        status = 1;
    if (descriptor >= 0 && close(descriptor) != 0)
        status = 1;
    return status;
}
