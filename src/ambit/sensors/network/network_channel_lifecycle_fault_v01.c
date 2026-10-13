#define _POSIX_C_SOURCE 200809L

#include <errno.h>
#include <signal.h>
#include <stdint.h>
#include <stdlib.h>
#include <unistd.h>

#ifndef AMBIT_NETWORK_CHANNEL_FAULT_MODE
#error AMBIT_NETWORK_CHANNEL_FAULT_MODE must be defined
#endif

#define MODE_READINESS_EXIT 1
#define MODE_READINESS_TIMEOUT 2
#define MODE_SHUTDOWN_TIMEOUT 3
#define MODE_INVALID_EXIT 4

#if AMBIT_NETWORK_CHANNEL_FAULT_MODE == MODE_READINESS_TIMEOUT \
    || AMBIT_NETWORK_CHANNEL_FAULT_MODE == MODE_INVALID_EXIT
static volatile sig_atomic_t stopping;

static void request_stop(int signal_number)
{
    (void)signal_number;
    stopping = 1;
}
#endif

static int parse_fd(const char *text)
{
    char *end = NULL;
    unsigned long value;

    if (text == NULL || text[0] == '\0' || text[0] == '-')
        return -1;
    errno = 0;
    value = strtoul(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0' || value > INT32_MAX)
        return -1;
    return (int)value;
}

int main(int argc, char **argv)
{
    int ready_fd;

    if (argc != 6 || argv[1][0] != '/' || argv[3][0] != '/'
        || argv[4][0] != '/' || (ready_fd = parse_fd(argv[5])) < 3)
        return 64;
#if AMBIT_NETWORK_CHANNEL_FAULT_MODE == MODE_READINESS_EXIT
    return 73;
#elif AMBIT_NETWORK_CHANNEL_FAULT_MODE == MODE_SHUTDOWN_TIMEOUT
    if (signal(SIGTERM, SIG_IGN) == SIG_ERR)
        return 74;
    if (write(ready_fd, "1", 1U) != 1 || close(ready_fd) != 0)
        return 74;
    for (;;)
        pause();
#elif AMBIT_NETWORK_CHANNEL_FAULT_MODE == MODE_READINESS_TIMEOUT \
    || AMBIT_NETWORK_CHANNEL_FAULT_MODE == MODE_INVALID_EXIT
    struct sigaction action = {0};
    sigset_t stop_signal;

    action.sa_handler = request_stop;
    if (sigemptyset(&action.sa_mask) != 0
        || sigaction(SIGTERM, &action, NULL) != 0
        || sigemptyset(&stop_signal) != 0
        || sigaddset(&stop_signal, SIGTERM) != 0
        || sigprocmask(SIG_UNBLOCK, &stop_signal, NULL) != 0)
        return 74;
#if AMBIT_NETWORK_CHANNEL_FAULT_MODE == MODE_INVALID_EXIT
    if (write(ready_fd, "1", 1U) != 1 || close(ready_fd) != 0)
        return 74;
#endif
    while (!stopping)
        pause();
    return AMBIT_NETWORK_CHANNEL_FAULT_MODE == MODE_INVALID_EXIT ? 73 : 0;
#else
#error unsupported AMBIT_NETWORK_CHANNEL_FAULT_MODE
#endif
}
