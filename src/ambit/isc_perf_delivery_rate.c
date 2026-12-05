/* One IPv4 loopback send followed by its matching receive on the same thread. */
#define _POSIX_C_SOURCE 200809L
#include <arpa/inet.h>
#include <errno.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define NS UINT64_C(1000000000)
static uint64_t now(void)
{
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) { perror("clock_gettime"); exit(1); }
    return (uint64_t)t.tv_sec * NS + (uint64_t)t.tv_nsec;
}
static void pace(uint64_t deadline)
{
    uint64_t current = now();
    if (current >= deadline) return;
    uint64_t wait = deadline - current;
    struct timespec delay = {(time_t)(wait / NS), (long)(wait % NS)};
    while (nanosleep(&delay, &delay) < 0) {
        if (errno != EINTR) { perror("nanosleep"); exit(1); }
    }
}
static int number(const char *text, unsigned long limit, unsigned long *value)
{
    char *end;
    errno = 0;
    *value = strtoul(text, &end, 10);
    return *text && *text != '-' && !errno && !*end && *value <= limit;
}
int main(int argc, char **argv)
{
    unsigned long target, millis;
    struct sockaddr_in addr = {.sin_family=AF_INET, .sin_addr.s_addr=htonl(UINT32_C(0x7f000001))};
    socklen_t len = sizeof(addr);
    unsigned char sent[4096] = {0}, received[sizeof(sent)];
    uint64_t counts[3] = {0}, elapsed[3];
    if (argc != 3 || !number(argv[1], 1000000, &target) ||
        !number(argv[2], 60000, &millis) || !millis) return 2;
    int listener = socket(AF_INET, SOCK_STREAM, 0), client = socket(AF_INET, SOCK_STREAM, 0);
    if (listener < 0 || client < 0 || bind(listener, (struct sockaddr *)&addr, len) ||
        listen(listener, 1) || getsockname(listener, (struct sockaddr *)&addr, &len) ||
        connect(client, (struct sockaddr *)&addr, len)) { perror("loopback setup"); return 1; }
    int peer = accept(listener, NULL, NULL);
    if (peer < 0 || close(listener)) { perror("accept/close"); return 1; }
    uint64_t start = now();
    for (unsigned int bin = 0; bin < 3; ++bin) {
        uint64_t stop = start + (uint64_t)millis * 1000000;
        uint64_t current = start;
        while (current < stop) {
            memcpy(sent, &counts[bin], sizeof(counts[bin]));
            if (send(client, sent, sizeof(sent), 0) != (ssize_t)sizeof(sent) ||
                recv(peer, received, sizeof(received), MSG_WAITALL) != (ssize_t)sizeof(received) ||
                memcmp(received, sent, sizeof(sent))) {
                fprintf(stderr, "incomplete loopback pair\n"); return 1;
            }
            ++counts[bin];
            if (target) pace(start + counts[bin] * NS / target);
            current = now();
        }
        elapsed[bin] = current - start;
        start = current;
    }
    if (close(peer) || close(client)) return 1;
    printf("[");
    for (unsigned int i = 0; i < 3; ++i)
        printf("%s{\"round_trips\":%" PRIu64 ",\"elapsed_ns\":%" PRIu64 "}",
               i ? "," : "", counts[i], elapsed[i]);
    puts("]");
    return 0;
}
