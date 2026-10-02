#define _POSIX_C_SOURCE 200809L

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

#define AMBIT_CALIBRATION_PATH_CAPACITY 4096U


static int canonical_absolute_path(const char *value)
{
    const char *component;
    const char *cursor;

    if (value == NULL || value[0] != '/' || value[1] == '\0')
        return 0;
    component = value + 1;
    for (cursor = component; ; ++cursor) {
        if (*cursor != '/' && *cursor != '\0')
            continue;
        if (
            cursor == component
            || (cursor - component == 1 && component[0] == '.')
            || (
                cursor - component == 2
                && component[0] == '.' && component[1] == '.'
            )
        )
            return 0;
        if (*cursor == '\0')
            return 1;
        component = cursor + 1;
    }
}


static int write_all(int descriptor, const char *data, size_t length)
{
    size_t offset = 0U;

    while (offset < length) {
        ssize_t written = write(descriptor, data + offset, length - offset);

        if (written < 0 && errno == EINTR)
            continue;
        if (written <= 0)
            return -1;
        offset += (size_t)written;
    }
    return 0;
}


static int enter_cgroup(const char *cgroup_path)
{
    char procs_path[AMBIT_CALIBRATION_PATH_CAPACITY];
    char pid_text[32];
    int descriptor;
    int path_length;
    int pid_length;
    int status;

    path_length = snprintf(
        procs_path, sizeof(procs_path), "%s/cgroup.procs", cgroup_path
    );
    if (path_length < 0 || (size_t)path_length >= sizeof(procs_path))
        return -1;
    pid_length = snprintf(pid_text, sizeof(pid_text), "%ld", (long)getpid());
    if (pid_length < 0 || (size_t)pid_length >= sizeof(pid_text))
        return -1;
    descriptor = open(procs_path, O_WRONLY | O_CLOEXEC);
    if (descriptor < 0)
        return -1;
    status = write_all(descriptor, pid_text, (size_t)pid_length);
    if (close(descriptor) != 0)
        status = -1;
    return status;
}


static int wait_for_success(pid_t child)
{
    int wait_status;
    pid_t waited;

    do {
        waited = waitpid(child, &wait_status, 0);
    } while (waited < 0 && errno == EINTR);
    if (waited != child)
        return -1;
    return WIFEXITED(wait_status) && WEXITSTATUS(wait_status) == 0 ? 0 : -1;
}


int main(int argc, char **argv)
{
    pid_t child;

    if (argc != 2)
        return 2;
    if (strcmp(argv[1], "outside") != 0) {
        if (!canonical_absolute_path(argv[1]) || enter_cgroup(argv[1]) != 0)
            return 3;
    }
    child = fork();
    if (child < 0)
        return 4;
    if (child == 0) {
        execl("/bin/true", "true", (char *)NULL);
        _exit(127);
    }
    if (
        printf(
            "launcher_pid=%ld payload_pid=%ld\n",
            (long)getpid(),
            (long)child
        ) < 0
        || fflush(stdout) != 0
    ) {
        (void)wait_for_success(child);
        return 5;
    }
    return wait_for_success(child) == 0 ? 0 : 6;
}
