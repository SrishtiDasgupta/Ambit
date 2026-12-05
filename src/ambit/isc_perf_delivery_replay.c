/* Replay bytes already encoded by the production collectors at their delivery boundary. */
#define _POSIX_C_SOURCE 200809L
#include "sensors/collector_delivery_batch_v01.h"

int main(int argc, char **argv)
{
    struct ambit_delivery_batch_v01 batch = {0};
    int fd = STDOUT_FILENO;
    size_t width, cap = 0;
    char *frame = NULL;
    int buffered;
    if (argc != 3 || (strcmp(argv[1], "direct") && strcmp(argv[1], "batched")))
        return 2;
    buffered = !strcmp(argv[1], "batched");
    width = (size_t)strtoul(argv[2], NULL, 10);
    if (width > 0) {
        frame = malloc(width);
        if (!frame) return 1;
    }
    for (;;) {
        ssize_t n = width ? (ssize_t)fread(frame, 1, width, stdin) : getline(&frame, &cap, stdin);
        if (n <= 0) break;
        if ((width && (size_t)n != width) || (!width && frame[n-1] != '\n')) return 1;
        if (buffered) {
            if (ambit_delivery_append(&batch, frame, (size_t)n, ambit_delivery_fd, &fd)) return 1;
        } else {
            size_t offset = 0;
            while (offset < (size_t)n) {
                ssize_t count = write(fd, frame + offset, (size_t)n - offset);
                if (count < 0 && errno == EINTR) continue;
                if (count <= 0) return 1;
                offset += (size_t)count;
            }
        }
    }
    free(frame);
    return ferror(stdin) || (buffered && ambit_delivery_flush(&batch, ambit_delivery_fd, &fd));
}
