#define _POSIX_C_SOURCE 200809L

#include "readiness_v01.h"

#include <errno.h>
#include <stddef.h>
#include <string.h>
#include <unistd.h>


enum ambit_process_readiness_status_v01 ambit_process_announce_ready_v01(
    int ready_fd
)
{
    static const char token[] = AMBIT_PROCESS_READY_TOKEN_V01;
    size_t length = sizeof(token) - 1U;
    size_t offset = 0U;
    enum ambit_process_readiness_status_v01 status =
        AMBIT_PROCESS_READINESS_OK;

    if (ready_fd < 3)
        return AMBIT_PROCESS_READINESS_INVALID_FD;
    while (offset < length) {
        ssize_t written = write(ready_fd, token + offset, length - offset);

        if (written < 0 && errno == EINTR)
            continue;
        if (written <= 0) {
            status = AMBIT_PROCESS_READINESS_WRITE;
            break;
        }
        offset += (size_t)written;
    }
    if (close(ready_fd) != 0 && status == AMBIT_PROCESS_READINESS_OK)
        status = AMBIT_PROCESS_READINESS_CLOSE;
    return status;
}
