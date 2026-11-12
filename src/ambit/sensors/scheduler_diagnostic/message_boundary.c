#define _GNU_SOURCE
#include <bpf/bpf.h>
#include <bpf/libbpf.h>
#include <elf.h>
#include <errno.h>
#include <fcntl.h>
#include <openssl/evp.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "message_boundary.h"

#define LIBRARY_PIN "764415d64532fefff6f28ccefdb64ca4a7e29c8e765514674c2aa8087c02aa54"
#define SCHEMA "ambit.scheduler-message-boundary-diagnostic/v0.7"
static FILE *output;
static unsigned long long write_failures;
static volatile sig_atomic_t interrupted;

static void fail(const char *message)
{ fprintf(stderr, "scheduler boundary diagnostic: %s\n", message); exit(65); }
static void stop(int sig) { (void)sig; interrupted = 1; }
static unsigned long number(const char *s)
{
    char *end = NULL;
    errno = 0;
    unsigned long n = strtoul(s, &end, 10);
    if (errno || !*s || *end || *s == '-' || n > 2147483647UL) fail("invalid number");
    return n;
}
static void hex_digest(EVP_MD_CTX *ctx, char hex[65])
{
    unsigned char bytes[32]; unsigned int n = 0;
    if (EVP_DigestFinal_ex(ctx, bytes, &n) != 1 || n != 32) fail("digest finalization");
    for (unsigned int i = 0; i < 32; i++) (void)sprintf(hex + i * 2, "%02x", bytes[i]);
    hex[64] = 0;
}
static int trusted_file(const char *path, const char *pin)
{
    struct stat a, b; unsigned char block[65536]; char hex[65]; ssize_t n;
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0 || fstat(fd, &a) || !S_ISREG(a.st_mode) || a.st_uid != 0 ||
        (a.st_mode & 022) || a.st_nlink != 1 || a.st_size <= 0 || a.st_size > 268435456)
        fail("input must be a private or non-writable root-owned regular file");
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    if (!ctx || EVP_DigestInit_ex(ctx, EVP_sha256(), NULL) != 1) fail("digest initialization");
    while ((n = read(fd, block, sizeof(block))) > 0)
        if (EVP_DigestUpdate(ctx, block, (size_t)n) != 1) fail("digest update");
    if (n < 0 || fstat(fd, &b) || a.st_dev != b.st_dev || a.st_ino != b.st_ino ||
        a.st_size != b.st_size || a.st_mode != b.st_mode ||
        a.st_mtim.tv_sec != b.st_mtim.tv_sec || a.st_mtim.tv_nsec != b.st_mtim.tv_nsec ||
        a.st_ctim.tv_sec != b.st_ctim.tv_sec || a.st_ctim.tv_nsec != b.st_ctim.tv_nsec)
        fail("input changed during read");
    hex_digest(ctx, hex); EVP_MD_CTX_free(ctx);
    if (strlen(pin) != 64 || strcmp(hex, pin)) fail("input digest mismatch");
    return fd;
}
static void read_at(int fd, void *data, size_t size, uint64_t offset)
{
    struct stat st;
    if (fstat(fd, &st) || offset > (uint64_t)st.st_size ||
        size > (uint64_t)st.st_size - offset ||
        pread(fd, data, size, (off_t)offset) != (ssize_t)size) fail("invalid ELF range");
}
static size_t function_offset(int fd, const char *name)
{
    Elf64_Ehdr h; size_t result = 0; unsigned int found = 0;
    read_at(fd, &h, sizeof(h), 0);
    if (memcmp(h.e_ident, "\177ELF\2\1\1", 7) || h.e_machine != EM_X86_64 ||
        h.e_shentsize != sizeof(Elf64_Shdr) || h.e_phentsize != sizeof(Elf64_Phdr) ||
        !h.e_shnum || !h.e_phnum) fail("unsupported exact-build ELF");
    for (unsigned int i = 0; i < h.e_shnum; i++) {
        Elf64_Shdr s, strings;
        read_at(fd, &s, sizeof(s), h.e_shoff + i * sizeof(s));
        if (s.sh_type != SHT_DYNSYM) continue;
        if (s.sh_entsize != sizeof(Elf64_Sym) || s.sh_link >= h.e_shnum ||
            s.sh_size % sizeof(Elf64_Sym)) fail("invalid symbol table");
        read_at(fd, &strings, sizeof(strings), h.e_shoff + s.sh_link * sizeof(strings));
        for (uint64_t at = 0; at < s.sh_size; at += sizeof(Elf64_Sym)) {
            Elf64_Sym sym; char text[128] = {0};
            read_at(fd, &sym, sizeof(sym), s.sh_offset + at);
            if (ELF64_ST_TYPE(sym.st_info) != STT_FUNC || sym.st_shndx == SHN_UNDEF) continue;
            if (sym.st_name >= strings.sh_size) fail("invalid symbol name");
            size_t length = strings.sh_size - sym.st_name;
            if (length > sizeof(text) - 1) length = sizeof(text) - 1;
            read_at(fd, text, length, strings.sh_offset + sym.st_name);
            if (strcmp(text, name)) continue;
            for (unsigned int j = 0; j < h.e_phnum; j++) {
                Elf64_Phdr p; read_at(fd, &p, sizeof(p), h.e_phoff + j * sizeof(p));
                if (p.p_type == PT_LOAD && (p.p_flags & PF_X) && sym.st_value >= p.p_vaddr &&
                    sym.st_value - p.p_vaddr < p.p_filesz && sym.st_size &&
                    sym.st_size <= p.p_filesz - (sym.st_value - p.p_vaddr)) {
                    result = p.p_offset + sym.st_value - p.p_vaddr; found++;
                }
            }
        }
    }
    if (found != 1) fail("missing or ambiguous executable symbol offset");
    return result;
}
static unsigned long long start_ticks(unsigned int pid)
{
    char path[64], line[4096]; (void)snprintf(path, sizeof(path), "/proc/%u/stat", pid);
    FILE *f = fopen(path, "r");
    if (!f || !fgets(line, sizeof(line), f)) fail("target process unavailable");
    (void)fclose(f);
    char *p = strrchr(line, ')');
    if (!p) fail("invalid process stat");
    char *save = NULL; char *field = strtok_r(p + 2, " ", &save);
    for (unsigned int i = 3; i < 22 && field; i++) field = strtok_r(NULL, " ", &save);
    if (!field) fail("missing process lifetime");
    return strtoull(field, NULL, 10);
}
static void require_mapping(unsigned int pid, int fd)
{
    struct stat st; char path[64], line[4096]; bool found = false;
    if (fstat(fd, &st)) fail("input metadata unavailable");
    (void)snprintf(path, sizeof(path), "/proc/%u/maps", pid);
    FILE *f = fopen(path, "r"); if (!f) fail("target mappings unavailable");
    while (fgets(line, sizeof(line), f)) {
        unsigned int maj, min; unsigned long long inode;
        char perm[5];
        if (sscanf(line, "%*s %4s %*s %x:%x %llu", perm, &maj, &min, &inode) == 4 &&
            strchr(perm, 'x') && maj == major(st.st_dev) && min == minor(st.st_dev) &&
            inode == (unsigned long long)st.st_ino) found = true;
    }
    (void)fclose(f); if (!found) fail("pinned object is not mapped executable in target");
}
static int submission_json(const char *key, unsigned int valid,
                           unsigned int job, unsigned int step, unsigned int code)
{
    if (!valid) return fprintf(output, ",\"%s\":null", key);
    return fprintf(output, ",\"%s\":{\"job_id\":%u,\"step_id\":%u,\"error_code\":%u}", key, job, step, code);
}

static int request_json(const struct ambit_request_metadata *r)
{
    if (!r->valid) return fprintf(output, ",\"request\":null");
    char selector[AMBIT_SELECTOR_BYTES * 2 + 1], sibling[AMBIT_SELECTOR_BYTES * 2 + 1];
    const char hex[] = "0123456789abcdef";
    if (r->selector_length >= AMBIT_SELECTOR_BYTES || r->sibling_length >= AMBIT_SELECTOR_BYTES) return -1;
    for (unsigned int i = 0; i < r->selector_length; i++) {
        selector[2*i] = hex[r->selector[i] >> 4]; selector[2*i+1] = hex[r->selector[i] & 15];
    }
    selector[2*r->selector_length] = 0;
    for (unsigned int i = 0; i < r->sibling_length; i++) {
        sibling[2*i] = hex[r->sibling[i] >> 4]; sibling[2*i+1] = hex[r->sibling[i] & 15];
    }
    sibling[2*r->sibling_length] = 0;
    return fprintf(output, ",\"request\":{\"message_type\":%u,\"protocol_version\":%u,\"target_kind\":%u,"
                   "\"job_id\":%u,\"step_id\":%u,\"het_component\":%u,\"sluid\":%llu,\"signal\":%u,\"flags\":%u,"
                   "\"selector_hex\":\"%s\",\"sibling_hex\":\"%s\",\"selector_truncated\":%u,\"sibling_truncated\":%u}",
                   r->message_type, r->protocol_version, r->target_kind, r->job_id, r->step_id,
                   r->het_component, r->sluid, r->signal, r->flags, selector, sibling, r->selector_truncated, r->sibling_truncated);
}

static int frame(void *ctx_unused, void *data, size_t size)
{
    (void)ctx_unused;
    const struct ambit_boundary_event *e = data; char hex[65]; unsigned int length = 0;
    if (size != sizeof(*e)) {
        write_failures++; return 0;
    }
    if (e->kind == 2) {
        const char *operations[] = {"invalid", "create", "destroy", "send", "receive", "open"};
        if (e->operation < AMBIT_MB_CREATE || e->operation > AMBIT_MB_OPEN ||
            (e->phase != 1 && e->phase != 2)) { write_failures++; return 0; }
        if (fprintf(output, "{\"kind\":\"call\",\"sequence\":%llu,\"phase\":\"%s\",\"operation\":\"%s\","
                    "\"pid\":%u,\"tid\":%u,\"monotonic_ns\":%llu,\"process_start_ns\":%llu,\"thread_start_ns\":%llu,\"boot_ns\":%llu,\"cgroup_id\":%llu,"
                    "\"call_id\":%llu,\"connection_id\":%llu,\"result\":%lld,\"error\":%u}\n",
                    e->sequence, e->phase == 1 ? "begin" : "end", operations[e->operation],
                    e->pid, e->tid, e->monotonic_ns, e->process_start_ns, e->thread_start_ns, e->boot_ns, e->cgroup_id,
                    e->call_id, e->connection_id, e->result, e->error) < 0 || fflush(output))
            write_failures++;
        return 0;
    }
    if (e->kind == 3) {
        const char *operations[] = {"decode", "response", "release"};
        if (e->operation < AMBIT_MB_DECODE || e->operation > AMBIT_MB_RELEASE ||
            (e->phase != 1 && e->phase != 2)) { write_failures++; return 0; }
        if (fprintf(output, "{\"kind\":\"service\",\"sequence\":%llu,\"phase\":\"%s\",\"operation\":\"%s\","
                    "\"pid\":%u,\"tid\":%u,\"monotonic_ns\":%llu,\"process_start_ns\":%llu,\"thread_start_ns\":%llu,\"boot_ns\":%llu,\"cgroup_id\":%llu,"
                    "\"call_id\":%llu,\"request_id\":%llu,\"result\":%lld,\"error\":%u,"
                    "\"response_type\":%u,\"code_valid\":%u,\"return_code\":%u",
                    e->sequence, e->phase == 1 ? "begin" : "end", operations[e->operation - AMBIT_MB_DECODE],
                    e->pid, e->tid, e->monotonic_ns, e->process_start_ns, e->thread_start_ns, e->boot_ns, e->cgroup_id,
                    e->call_id, e->request_id, e->result, e->error,
                    e->response_type, e->code_valid, e->return_code) < 0 ||
            request_json(&e->request) < 0 ||
            submission_json("submission", e->submission_valid, e->submitted_job_id,
                            e->submitted_step_id, e->submission_error) < 0 ||
            fprintf(output, "}\n") < 0 || fflush(output))
            write_failures++;
        return 0;
    }
    if (e->kind != 1 || (e->direction != 1 && e->direction != 2)) {
        write_failures++; return 0;
    }
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    if (!ctx || EVP_DigestInit_ex(ctx, EVP_sha256(), NULL) != 1) fail("frame digest initialization");
    for (unsigned int i = 0; i < 3; i++) {
        if (e->lengths[i] > AMBIT_FRAME_PART) fail("invalid native frame length");
        length += e->lengths[i];
        if (EVP_DigestUpdate(ctx, e->data[i], e->lengths[i]) != 1) fail("frame digest update");
    }
    hex_digest(ctx, hex); EVP_MD_CTX_free(ctx);
    unsigned int wire_valid = e->direction == 1 && e->service_call_id &&
                              e->response_type == 8001 && e->code_valid && e->lengths[2] == 4;
    unsigned int wire_code = wire_valid ? ambit_boundary_wire_code(e) : 0;
    /* No frame bytes, authentication tokens or process memory are persisted. */
    if (fprintf(output, "{\"kind\":\"frame\",\"sequence\":%llu,\"direction\":\"%s\","
                "\"pid\":%u,\"tid\":%u,\"monotonic_ns\":%llu,\"process_start_ns\":%llu,\"thread_start_ns\":%llu,\"boot_ns\":%llu,\"cgroup_id\":%llu,"
                "\"message_sha256\":\"%s\",\"length\":%u,\"error\":%u,\"call_id\":%llu,\"connection_id\":%llu,"
                "\"service_call_id\":%llu,\"request_id\":%llu,\"response_type\":%u,\"code_valid\":%u,"
                "\"return_code\":%u,\"wire_code_valid\":%u,\"wire_code\":%u,\"wire_data_response_valid\":%u",
                e->sequence, e->direction == 1 ? "send" : "receive", e->pid, e->tid,
                e->monotonic_ns, e->process_start_ns, e->thread_start_ns, e->boot_ns, e->cgroup_id, hex, length, e->error,
                e->call_id, e->connection_id, e->service_call_id, e->request_id,
                e->response_type, e->code_valid, e->return_code, wire_valid, wire_code,
                ambit_boundary_wire_data_response(e)) < 0 ||
        submission_json("submission", e->submission_valid, e->submitted_job_id,
                        e->submitted_step_id, e->submission_error) < 0 ||
        submission_json("wire_submission", e->direction == 1 && e->service_call_id &&
                        e->response_type == 4004 && e->submission_valid && e->lengths[2] >= 12,
                        ambit_boundary_wire_u32(&e->data[2][0]), ambit_boundary_wire_u32(&e->data[2][4]),
                        ambit_boundary_wire_u32(&e->data[2][8])) < 0 ||
        fprintf(output, "}\n") < 0 || fflush(output))
        write_failures++;
    return 0;
}
static int query_clients(const char *pin, unsigned int count, bool negative_query)
{
    if (!geteuid()) fail("query clients must be unprivileged");
    if ((!negative_query && count < 2) || !count || count > 16) fail("invalid bounded query count");
    struct stat netns;
    if (stat("/proc/self/ns/net", &netns)) fail("query network namespace unavailable");
    int executable = trusted_file("/usr/bin/scontrol", pin), gate[2]; pid_t children[16];
    if (pipe(gate)) fail("query barrier unavailable");
    for (unsigned int i = 0; i < count; i++) {
        children[i] = fork();
        if (children[i] < 0) {
            (void)close(gate[1]);
            for (unsigned int j = 0; j < i; j++) (void)waitpid(children[j], NULL, 0);
            fail("query fork failed");
        }
        if (!children[i]) {
            char token; (void)close(gate[1]);
            if (read(gate[0], &token, 1) != 1) _exit(125);
            (void)close(gate[0]); (void)alarm(10);
            /* Read-only negative cell. It is only a service-error observation if
             * the retained service record actually reports a nonzero code.
             */
            char *ping_args[] = {"scontrol", "ping", NULL};
            char *error_args[] = {"scontrol", "show", "job", "2147483646", NULL};
            extern char **environ;
            fexecve(executable, negative_query ? error_args : ping_args, environ); _exit(126);
        }
    }
    (void)close(gate[0]);
    const char tokens[16] = "release-clients";
    if (write(gate[1], tokens, count) != (ssize_t)count) fail("query release failed");
    (void)close(gate[1]); (void)close(executable);
    int statuses[16] = {0}; bool failed = false;
    for (unsigned int i = 0; i < count; i++) {
        if (waitpid(children[i], &statuses[i], 0) != children[i]) fail("query wait failed");
        if (statuses[i]) failed = true;
    }
    (void)printf("{\"query_pids\":[");
    for (unsigned int i = 0; i < count; i++) (void)printf("%s%ld", i ? "," : "", (long)children[i]);
    (void)printf("],\"wait_statuses\":[");
    for (unsigned int i = 0; i < count; i++) (void)printf("%s%d", i ? "," : "", statuses[i]);
    (void)printf("],\"uid\":%lu,\"network_namespace_inode\":%llu}\n", (unsigned long)getuid(),
                 (unsigned long long)netns.st_ino);
    return failed ? 1 : 0;
}
int main(int argc, char **argv)
{
    if (argc == 4 && !strcmp(argv[1], "--query-clients")) return query_clients(argv[2], (unsigned int)number(argv[3]), false);
    if (argc == 3 && !strcmp(argv[1], "--query-error")) return query_clients(argv[2], 1, true);
    if (argc == 2 && !strcmp(argv[1], "--self-test")) {
        for (unsigned long long total = 1; total <= AMBIT_FRAME_MAX; total++) {
            unsigned long long sum = 0;
            for (unsigned int part = 0; part < 3; part++) {
                unsigned long long size = ambit_boundary_chunk_length(total, part);
                if (size > AMBIT_FRAME_PART || (size && part * AMBIT_FRAME_PART + size > total))
                    fail("receive span self-test failed");
                sum += size;
            }
            if (sum != total) fail("receive span coverage self-test failed");
        }
        struct ambit_boundary_event sample; char line[1024];
        memset(&sample, 0xa5, sizeof(sample));
        ambit_boundary_event_clear(&sample);
        const unsigned char *sample_bytes = (const unsigned char *)&sample;
        for (size_t i = 0; i < sizeof(sample); i++)
            if (sample_bytes[i]) fail("record initialization self-test failed");
        sample.sequence = 1; sample.pid = sample.tid = 1; sample.kind = 1;
        sample.monotonic_ns = sample.process_start_ns = sample.thread_start_ns = 1; sample.direction = 1;
        sample.boot_ns = 2; sample.cgroup_id = 42;
        for (unsigned int i = 0; i < 3; i++) {
            sample.lengths[i] = 1; sample.data[i][0] = (unsigned char)('a' + i);
        }
        output = tmpfile(); if (!output) fail("self-test output unavailable");
        (void)frame(NULL, &sample, sizeof(sample)); rewind(output);
        if (write_failures || !fgets(line, sizeof(line), output) ||
            !strstr(line, "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad") ||
            !strstr(line, "\"boot_ns\":2") || !strstr(line, "\"cgroup_id\":42") ||
            !strstr(line, "\"length\":3")) fail("segmented-frame digest self-test failed");
        (void)fclose(output);
        ambit_boundary_event_clear(&sample);
        sample.kind = 2; sample.operation = AMBIT_MB_SEND; sample.phase = 2;
        sample.call_id = 7; sample.connection_id = 3; sample.result = -1;
        output = tmpfile(); if (!output) fail("self-test output unavailable");
        (void)frame(NULL, &sample, sizeof(sample)); rewind(output);
        if (write_failures || !fgets(line, sizeof(line), output) ||
            !strstr(line, "\"call_id\":7") || !strstr(line, "\"connection_id\":3") ||
            !strstr(line, "\"result\":-1") || strstr(line, "message_sha256"))
            fail("call record self-test failed");
        (void)fclose(output);
        ambit_boundary_event_clear(&sample);
        sample.kind = 3; sample.operation = AMBIT_MB_RESPONSE; sample.phase = 2;
        sample.call_id = 9; sample.request_id = 4; sample.result = 5;
        sample.response_type = 8001; sample.code_valid = 1; sample.return_code = 2017;
        output = tmpfile(); if (!output) fail("self-test output unavailable");
        (void)frame(NULL, &sample, sizeof(sample)); rewind(output);
        if (write_failures || !fgets(line, sizeof(line), output) ||
            !strstr(line, "\"operation\":\"response\"") || !strstr(line, "\"request_id\":4") ||
            !strstr(line, "\"return_code\":2017") || !strstr(line, "\"result\":5"))
            fail("service decision record self-test failed");
        (void)fclose(output);
        sample.kind = 1; sample.direction = 1; sample.service_call_id = 9;
        sample.lengths[2] = 4; sample.data[2][2] = 7; sample.data[2][3] = 225;
        output = tmpfile(); if (!output) fail("self-test output unavailable");
        (void)frame(NULL, &sample, sizeof(sample)); rewind(output);
        if (write_failures || !fgets(line, sizeof(line), output) ||
            !strstr(line, "\"wire_code_valid\":1") || !strstr(line, "\"wire_code\":2017"))
            fail("service wire return-code self-test failed");
        (void)fclose(output);
        ambit_boundary_event_clear(&sample);
        sample.kind = 3; sample.operation = AMBIT_MB_DECODE; sample.phase = 2;
        sample.request.valid = 1; sample.request.message_type = 5032;
        sample.request.protocol_version = 11008; sample.request.target_kind = 3;
        sample.request.signal = 9; sample.request.sluid = 123456789012ULL;
        memcpy(sample.request.selector, "42_3", 4); sample.request.selector_length = 4;
        output = tmpfile(); if (!output) fail("self-test output unavailable");
        (void)frame(NULL, &sample, sizeof(sample)); rewind(output);
        if (write_failures || !fgets(line, sizeof(line), output) ||
            !strstr(line, "\"message_type\":5032") || !strstr(line, "\"selector_hex\":\"34325f33\"") ||
            !strstr(line, "\"sluid\":123456789012") || !strstr(line, "\"signal\":9"))
            fail("decoded request record self-test failed");
        (void)fclose(output);
        ambit_boundary_event_clear(&sample);
        sample.kind = 1; sample.direction = 1; sample.service_call_id = 9;
        sample.response_type = 4004; sample.submission_valid = 1;
        sample.submitted_job_id = 42; sample.submission_error = 123;
        sample.lengths[2] = 12; sample.data[2][3] = 42; sample.data[2][11] = 123;
        output = tmpfile(); if (!output) fail("self-test output unavailable");
        (void)frame(NULL, &sample, sizeof(sample)); rewind(output);
        if (write_failures || !fgets(line, sizeof(line), output) ||
            !strstr(line, "\"submission\":{\"job_id\":42,\"step_id\":0,\"error_code\":123}") ||
            !strstr(line, "\"wire_submission\":{\"job_id\":42,\"step_id\":0,\"error_code\":123}"))
            fail("submission wire identity self-test failed");
        (void)fclose(output);
        ambit_boundary_event_clear(&sample);
        sample.kind = 1; sample.direction = 1; sample.service_call_id = 9;
        sample.response_type = 2004; sample.lengths[0] = 10; sample.lengths[2] = 4096;
        sample.data[0][0] = 43; sample.data[0][4] = 7; sample.data[0][5] = 212;
        sample.data[0][8] = 16;
        output = tmpfile(); if (!output) fail("self-test output unavailable");
        (void)frame(NULL, &sample, sizeof(sample)); rewind(output);
        if (write_failures || !fgets(line, sizeof(line), output) ||
            !strstr(line, "\"wire_data_response_valid\":1") || !strstr(line, "\"length\":4106"))
            fail("large typed data response self-test failed");
        char before[1024]; memcpy(before, line, sizeof(before));
        (void)fclose(output);
        /* The tail beyond the old limit must participate in the full hash. */
        sample.data[2][4095] = 1;
        output = tmpfile(); if (!output) fail("self-test output unavailable");
        (void)frame(NULL, &sample, sizeof(sample)); rewind(output);
        if (write_failures || !fgets(line, sizeof(line), output) || !strcmp(line, before))
            fail("large response tail digest self-test failed");
        (void)fclose(output); return 0;
    }
    if (argc != 8) fail("usage: collector LIBRARY BPF BPF_SHA256 OUTPUT SERVICE_PID_OR_--client-only CLIENT_UID SECONDS");
    if (geteuid() != 0) fail("trusted root launcher required");
    bool client_only = !strcmp(argv[5], "--client-only");
    unsigned int pid = client_only ? 0 : (unsigned int)number(argv[5]);
    unsigned int uid = (unsigned int)number(argv[6]);
    unsigned long seconds = number(argv[7]);
    if ((!client_only && !pid) || !uid || seconds < 3 || seconds > 600) fail("invalid bounded scope");
    unsigned long long lifetime = client_only ? 0 : start_ticks(pid);
    int lib = trusted_file(argv[1], LIBRARY_PIN), objfd = trusted_file(argv[2], argv[3]);
    if (!client_only) require_mapping(pid, lib);
    const struct { const char *program, *symbol; bool returning; } probes[] = {
        {"boundary_send", "slurm_bufs_sendto", false},
        {"boundary_receive", "slurm_unpack_received_msg", false},
        {"boundary_create_begin", "conn_g_create", false},
        {"boundary_create_end", "conn_g_create", true},
        {"boundary_destroy_begin", "conn_g_destroy", false},
        {"boundary_destroy_end", "conn_g_destroy", true},
        {"boundary_send_begin", "slurm_send_node_msg", false},
        {"boundary_send_end", "slurm_send_node_msg", true},
        {"boundary_receive_begin", "slurm_receive_msg", false},
        {"boundary_receive_end", "slurm_receive_msg", true},
        {"boundary_open_begin", "slurm_open_controller", false},
        {"boundary_open_end", "slurm_open_controller", true},
        {"boundary_decode_end", "slurm_unpack_received_msg", true},
        {"boundary_response_begin", "send_msg_response", false},
        {"boundary_response_end", "send_msg_response", true},
        {"boundary_release", "slurm_free_msg", false},
    };
    size_t offsets[sizeof(probes) / sizeof(probes[0])];
    for (size_t i = 0; i < sizeof(probes) / sizeof(probes[0]); i++)
        offsets[i] = function_offset(lib, probes[i].symbol);
    char object_path[64], library_path[64], host[256], boot[64], ready[4096];
    (void)snprintf(object_path, sizeof(object_path), "/proc/self/fd/%d", objfd);
    (void)snprintf(library_path, sizeof(library_path), "/proc/self/fd/%d", lib);
    if (gethostname(host, sizeof(host)) || !memchr(host, 0, sizeof(host))) fail("host unavailable");
    if (strspn(host, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.-") != strlen(host))
        fail("unsupported hostname");
    FILE *bf = fopen("/proc/sys/kernel/random/boot_id", "r");
    if (!bf || !fgets(boot, sizeof(boot), bf)) fail("boot identity unavailable");
    (void)fclose(bf); boot[strcspn(boot, "\n")] = 0;
    if (strspn(boot, "0123456789abcdef-") != strlen(boot)) fail("invalid boot identity");
    (void)umask(077);
    int outfd = open(argv[4], O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0600);
    if (outfd < 0 || !(output = fdopen(outfd, "w"))) fail("fresh private output required");
    struct rlimit limit = {RLIM_INFINITY, RLIM_INFINITY};
    if (setrlimit(RLIMIT_MEMLOCK, &limit)) fail("memlock limit unavailable");
    struct bpf_object *obj = bpf_object__open_file(object_path, NULL);
    if (!obj || libbpf_get_error(obj) || bpf_object__load(obj)) fail("BPF load failed");
    int cfgfd = bpf_object__find_map_fd_by_name(obj, "ambit_mb_cfg");
    int countfd = bpf_object__find_map_fd_by_name(obj, "ambit_mb_stats");
    int eventfd = bpf_object__find_map_fd_by_name(obj, "ambit_mb_events");
    unsigned int zero = 0; struct ambit_boundary_config cfg = {pid, uid, 1};
    if (cfgfd < 0 || countfd < 0 || eventfd < 0)
        fail("capture configuration failed");
    struct bpf_link *links[sizeof(probes) / sizeof(probes[0])];
    for (size_t i = 0; i < sizeof(probes) / sizeof(probes[0]); i++) {
        struct bpf_program *program = bpf_object__find_program_by_name(obj, probes[i].program);
        if (!program) fail("capture program missing");
        links[i] = bpf_program__attach_uprobe(program, probes[i].returning, -1, library_path, offsets[i]);
        if (!links[i] || libbpf_get_error(links[i])) fail(probes[i].program);
    }
    struct ring_buffer *ring = ring_buffer__new(eventfd, frame, NULL, NULL);
    if (!ring || libbpf_get_error(ring) || (!client_only && start_ticks(pid) != lifetime))
        fail("capture setup or service identity changed");
    if (bpf_map_update_elem(cfgfd, &zero, &cfg, BPF_ANY)) fail("capture activation failed");
    struct timespec capture_begin, capture_end;
    if (clock_gettime(CLOCK_BOOTTIME, &capture_begin)) fail("boot clock unavailable");
    if (fprintf(output, "{\"kind\":\"context\",\"schema\":\"%s\",\"host\":\"%s\","
                "\"boot_id\":\"%s\",\"object_sha256\":\"%s\",\"bpf_sha256\":\"%s\","
                "\"service_pid\":%u,\"service_start_ticks\":%llu,\"client_uid\":%u,\"capture_role\":\"%s\",\"capture_started_boot_ns\":%llu,"
                "\"frame_part_bytes\":%u,\"frame_max_bytes\":%u}\n",
                SCHEMA, host, boot, LIBRARY_PIN, argv[3], pid, lifetime, uid,
                client_only ? "client-only" : "combined",
                (unsigned long long)capture_begin.tv_sec * 1000000000ULL + (unsigned long long)capture_begin.tv_nsec,
                AMBIT_FRAME_PART, AMBIT_FRAME_MAX) < 0 || fflush(output))
        fail("context write failed");

    if (snprintf(ready, sizeof(ready), "%s.ready", argv[4]) >= (int)sizeof(ready)) fail("output path too long");
    int readyfd = open(ready, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
    if (readyfd < 0 || write(readyfd, "ready\n", 6) != 6 || fsync(readyfd) || close(readyfd))
        fail("readiness publication failed");
    (void)signal(SIGINT, stop); (void)signal(SIGTERM, stop);
    struct timespec begin, now;
    if (clock_gettime(CLOCK_MONOTONIC, &begin)) fail("clock unavailable");
    do {
        int rc = ring_buffer__poll(ring, 100);
        if (rc < 0 && rc != -EINTR) { write_failures++; break; }
        if (clock_gettime(CLOCK_MONOTONIC, &now)) fail("clock unavailable");
    } while (!interrupted && now.tv_sec - begin.tv_sec < (time_t)seconds);
    if (clock_gettime(CLOCK_BOOTTIME, &capture_end)) fail("boot clock unavailable");
    struct ambit_boundary_config disabled = {0};
    if (bpf_map_update_elem(cfgfd, &zero, &disabled, BPF_ANY)) fail("capture deactivation failed");
    for (size_t i = 0; i < sizeof(probes) / sizeof(probes[0]); i++) bpf_link__destroy(links[i]);
    if (ring_buffer__consume(ring) < 0) write_failures++;
    struct ambit_boundary_counts counts;
    if (bpf_map_lookup_elem(countfd, &zero, &counts)) fail("terminal counters unavailable");
    if (interrupted || (!client_only && start_ticks(pid) != lifetime)) write_failures++;
    if (!client_only) require_mapping(pid, lib);
    if (fprintf(output, "{\"kind\":\"terminal\",\"observed\":%llu,\"emitted\":%llu,"
                "\"lost\":%llu,\"read_failures\":%llu,\"write_failures\":%llu,"
                "\"tracking_failures\":%llu,\"pending_calls\":%llu,\"active_connections\":%llu,"
                "\"pending_service_calls\":%llu,\"active_requests\":%llu,\"capture_finished_boot_ns\":%llu}\n",
                counts.observed, counts.emitted, counts.lost, counts.read_failures, write_failures,
                counts.tracking_failures, counts.pending_calls, counts.active_connections,
                counts.pending_service_calls, counts.active_requests,
                (unsigned long long)capture_end.tv_sec * 1000000000ULL + (unsigned long long)capture_end.tv_nsec) < 0 ||
        fflush(output) || fsync(outfd) || fclose(output)) fail("terminal write failed");
    ring_buffer__free(ring); bpf_object__close(obj); (void)close(lib); (void)close(objfd);
    return (counts.lost || counts.read_failures || write_failures || counts.tracking_failures ||
            counts.pending_calls || counts.pending_service_calls) ? 65 : 0;
}
