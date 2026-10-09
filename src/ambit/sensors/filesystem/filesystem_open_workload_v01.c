#define _GNU_SOURCE

#include <fcntl.h>
#include <stdio.h>
#include <sys/syscall.h>
#include <unistd.h>


int main(int argc, char **argv)
{
    long descriptor;

    if (argc != 2 || argv[1] == NULL || argv[1][0] != '/') {
        fputs("usage: filesystem-open-workload-v01 ABSOLUTE_FILE\n", stderr);
        return 64;
    }
    descriptor = syscall(
        SYS_openat, AT_FDCWD, argv[1], O_RDONLY | O_CLOEXEC, 0
    );
    if (descriptor < 0)
        return 1;
    if (close((int)descriptor) != 0)
        return 2;
    return 0;
}
