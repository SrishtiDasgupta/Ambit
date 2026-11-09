#define _POSIX_C_SOURCE 200809L

#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

struct exec_request {
    const char *path;
};

static int exec_failed;

static void *exec_from_thread(void *opaque) {
    const struct exec_request *request = opaque;
    char *const argv[] = {(char *)request->path, NULL};
    char *const environment[] = {"PATH=/usr/bin:/bin", NULL};

    execve(request->path, argv, environment);
    fprintf(stderr, "execve failed: %s\n", strerror(errno));
    return &exec_failed;
}

int main(int argc, char **argv) {
    pthread_t thread;
    struct exec_request request;
    void *result = NULL;
    int status;

    if (argc != 3 || strcmp(argv[1], "nonleader-exec") != 0 || argv[2][0] != '/') {
        fputs("usage: workload nonleader-exec /absolute/executable\n", stderr);
        return 2;
    }
    request.path = argv[2];
    status = pthread_create(&thread, NULL, exec_from_thread, &request);
    if (status != 0) {
        fprintf(stderr, "pthread_create failed: %s\n", strerror(status));
        return 3;
    }
    status = pthread_join(thread, &result);
    if (status != 0) {
        fprintf(stderr, "pthread_join failed: %s\n", strerror(status));
        return 4;
    }
    return result == NULL ? 5 : 6;
}
