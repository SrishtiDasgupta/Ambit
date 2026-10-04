#include "gate_store_v01.h"

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static int path_join(char *path, size_t capacity, const char *root, const char *name) {
    int written = snprintf(path, capacity, "%s/%s", root, name);
    return written < 0 || (size_t)written >= capacity ? -1 : 0;
}

int ambit_gate_publish_v01(
    const char *root,
    const char *filename,
    const char *payload,
    size_t payload_size
) {
    char final[4096];
    char partial[4096];
    int descriptor;
    ssize_t written;

    if (root == NULL || filename == NULL || payload == NULL || payload_size == 0U ||
        path_join(final, sizeof(final), root, filename) != 0 ||
        snprintf(partial, sizeof(partial), "%s/.%s.%ld.partial", root, filename,
                 (long)getpid()) < 0) {
        return -1;
    }
    descriptor = open(partial, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
    if (descriptor < 0) {
        return -1;
    }
    written = write(descriptor, payload, payload_size);
    if (written < 0 || (size_t)written != payload_size || fsync(descriptor) != 0 ||
        close(descriptor) != 0) {
        return -1;
    }
    if (link(partial, final) != 0 || unlink(partial) != 0) {
        return -1;
    }
    return 0;
}

int ambit_gate_read_v01(
    const char *root,
    const char *filename,
    char **payload,
    size_t *payload_size
) {
    char path[4096];
    struct stat before;
    struct stat opened;
    int descriptor;
    ssize_t count;

    if (root == NULL || filename == NULL || payload == NULL || payload_size == NULL ||
        path_join(path, sizeof(path), root, filename) != 0 || lstat(path, &before) != 0 ||
        !S_ISREG(before.st_mode) || S_ISLNK(before.st_mode) ||
        (before.st_mode & 0777) != 0600 || before.st_size <= 0 || before.st_size > 65536) {
        return -1;
    }
    descriptor = open(path, O_RDONLY | O_NOFOLLOW);
    if (descriptor < 0 || fstat(descriptor, &opened) != 0 ||
        opened.st_dev != before.st_dev || opened.st_ino != before.st_ino) {
        if (descriptor >= 0) {
            (void)close(descriptor);
        }
        return -1;
    }
    *payload = malloc((size_t)before.st_size + 1U);
    if (*payload == NULL) {
        (void)close(descriptor);
        return -1;
    }
    count = read(descriptor, *payload, (size_t)before.st_size);
    if (count != before.st_size || fstat(descriptor, &opened) != 0 ||
        close(descriptor) != 0 || opened.st_size != before.st_size) {
        free(*payload);
        *payload = NULL;
        return -1;
    }
    (*payload)[before.st_size] = '\0';
    *payload_size = (size_t)before.st_size;
    return 0;
}
