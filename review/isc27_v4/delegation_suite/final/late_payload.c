/* A successful execution acknowledges a fresh operator challenge on the login host. */
#define _POSIX_C_SOURCE 200809L
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    char challenge[65] = {0};
    if (argc != 3) return 2;
    FILE *input = fopen(argv[1], "r");
    if (input == NULL) return 3;
    if (fread(challenge, 1, 48, input) != 48 || fclose(input) != 0 ||
        strspn(challenge, "0123456789abcdef") != 48) return 4;
    int fd = open(argv[2], O_CREAT | O_EXCL | O_WRONLY, 0600);
    if (fd < 0) return 5;
    if (dprintf(fd, "%s %ld\n", challenge, (long)getpid()) < 0 ||
        fsync(fd) < 0 || close(fd) < 0) return 6;
    return 0;
}
