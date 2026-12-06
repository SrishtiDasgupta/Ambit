/* Private diagnostic adapter for the pinned, dynamically linked E2 collectors. */
#define _GNU_SOURCE
#include <bpf/libbpf.h>
#include <dlfcn.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define MAX_LINKS 64
static struct bpf_link *links[MAX_LINKS];
static size_t used;
static int detached;

static int detach_mode(void)
{
    const char *mode = getenv("AMBIT_D1_COLLECTOR_MODE");
    return mode && strcmp(mode, "detached") == 0;
}

static struct bpf_link *remember(struct bpf_link *link)
{
    if (detach_mode() && link && !libbpf_get_error(link)) {
        for (size_t i = 0; i < used; ++i)
            if (links[i] == link)
                return link;
        if (used == MAX_LINKS)
            _exit(70);
        links[used++] = link;
    }
    return link;
}

#define LOOKUP(name) __typeof__(&name) real = (__typeof__(&name))dlsym(RTLD_NEXT, #name); if (!real) _exit(70)

struct bpf_link *bpf_program__attach(struct bpf_program *program)
{
    LOOKUP(bpf_program__attach);
    return remember(real(program));
}

struct bpf_link *bpf_program__attach_cgroup(struct bpf_program *program, int fd)
{
    LOOKUP(bpf_program__attach_cgroup);
    return remember(real(program, fd));
}

struct bpf_link *bpf_program__attach_tracepoint(struct bpf_program *program,
                                               const char *category, const char *name)
{
    LOOKUP(bpf_program__attach_tracepoint);
    return remember(real(program, category, name));
}

struct bpf_link *bpf_program__attach_raw_tracepoint(struct bpf_program *program, const char *name)
{
    LOOKUP(bpf_program__attach_raw_tracepoint);
    return remember(real(program, name));
}

int bpf_link__destroy(struct bpf_link *link)
{
    LOOKUP(bpf_link__destroy);
    if (detached) {
        for (size_t i = 0; i < used; ++i)
            if (links[i] == link)
                return 0;
    }
    return real(link);
}

int ring_buffer__poll(struct ring_buffer *ring, int timeout)
{
    LOOKUP(ring_buffer__poll);
    if (detach_mode() && !detached) {
        if (!used)
            _exit(70);
        for (size_t i = 0; i < used; ++i)
            if (bpf_link__destroy(links[i]))
                _exit(70);
        detached = 1;
    }
    /* Only the DNS collector has a hardcoded nominal timeout. The other
       collectors use their own CLI settings and retain batch deadlines. */
    const char *mode = getenv("AMBIT_D1_COLLECTOR_MODE");
    if (mode && strcmp(mode, "dns-poll") == 0 && timeout == 25)
        timeout = 100;
    return real(ring, timeout);
}
