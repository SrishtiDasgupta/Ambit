#define _POSIX_C_SOURCE 200809L

#include "observer_notice_v01.h"

#include <errno.h>
#include <fcntl.h>
#include <stddef.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

enum ambit_observer_notice_result ambit_observer_notice_send(
    const char *socket_path, const void *payload, size_t length,
    int *diagnostic_errno)
{
    struct sockaddr_un address;
    size_t path_length;
    int descriptor = -1;
    int flags;
    int send_flags = 0;
    int saved_application_errno = errno;
    int observation_errno = 0;
    ssize_t written;
    enum ambit_observer_notice_result result =
        AMBIT_OBSERVER_NOTICE_DROPPED_OR_UNCERTAIN;

    if (socket_path == NULL || payload == NULL || length == 0) {
        observation_errno = EINVAL;
        goto done;
    }
    if (length > AMBIT_OBSERVER_NOTICE_MAX_BYTES_V01) {
        observation_errno = EMSGSIZE;
        goto done;
    }
    path_length = strnlen(socket_path, sizeof(address.sun_path));
    if (socket_path[0] != '/' || path_length >= sizeof(address.sun_path)) {
        observation_errno = EINVAL;
        goto done;
    }
    memset(&address, 0, sizeof(address));
    address.sun_family = AF_UNIX;
    memcpy(address.sun_path, socket_path, path_length + 1);
    descriptor = socket(AF_UNIX, SOCK_DGRAM, 0);
    if (descriptor < 0) {
        observation_errno = errno;
        goto done;
    }
    flags = fcntl(descriptor, F_GETFL, 0);
    if (flags < 0 || fcntl(descriptor, F_SETFL, flags | O_NONBLOCK) < 0 ||
        fcntl(descriptor, F_SETFD, FD_CLOEXEC) < 0) {
        observation_errno = errno;
        goto done;
    }
#ifdef MSG_NOSIGNAL
    send_flags |= MSG_NOSIGNAL;
#endif
    written = sendto(descriptor, payload, length, send_flags,
                     (const struct sockaddr *)&address,
                     (socklen_t)(offsetof(struct sockaddr_un, sun_path) +
                                 path_length + 1));
    if (written < 0) {
        observation_errno = errno;
        goto done;
    }
    if ((size_t)written != length) {
        observation_errno = EIO;
        goto done;
    }
    result = AMBIT_OBSERVER_NOTICE_LOCALLY_QUEUED;

done:
    if (descriptor >= 0)
        (void)close(descriptor);
    if (diagnostic_errno != NULL)
        *diagnostic_errno = observation_errno;
    errno = saved_application_errno;
    return result;
}
