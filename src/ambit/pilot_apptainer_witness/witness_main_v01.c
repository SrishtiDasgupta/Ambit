#include "witness_json_v01.h"

#include "gate_store_v01.h"
#include "gate_wait_v01.h"

#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

extern char **environ;

struct options_v01 {
    const char *root;
    const char *run_id;
    const char *nonce;
    uint64_t invocation_ordinal;
    const char *sif_sha256;
    const char *command_argv_sha256;
    char **command;
};

static const char usage_v01[] =
    "usage: ambit-container-witness-v01 "
    "--coordination-root ABSOLUTE_PATH --run-id RUN_ID --nonce 64_HEX "
    "--invocation-ordinal POSITIVE_INTEGER --sif-sha256 64_HEX "
    "--command-argv-sha256 64_HEX -- ABSOLUTE_COMMAND [ARG ...]\n";

static int digest(const char *text) {
    size_t index;
    if (text == NULL || strlen(text) != 64U) return 0;
    for (index = 0U; index < 64U; ++index) {
        if (!((text[index] >= '0' && text[index] <= '9') ||
              (text[index] >= 'a' && text[index] <= 'f'))) return 0;
    }
    return 1;
}

static int safe_run_id(const char *text) {
    size_t index;
    size_t length = text == NULL ? 0U : strlen(text);
    if (length == 0U || length > 128U) return 0;
    for (index = 0U; index < length; ++index) {
        if (!((text[index] >= 'A' && text[index] <= 'Z') ||
              (text[index] >= 'a' && text[index] <= 'z') ||
              (text[index] >= '0' && text[index] <= '9') ||
              (index > 0U && (text[index] == '.' || text[index] == '_' ||
                              text[index] == '-')))) return 0;
    }
    return 1;
}

static int put_once(const char **target, const char *value) {
    if (*target != NULL || value == NULL || *value == '\0') return -1;
    *target = value;
    return 0;
}

static int positive_u64(const char *text, uint64_t *value) {
    char *end = NULL;
    unsigned long long parsed;
    errno = 0;
    parsed = strtoull(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0' || parsed == 0ULL) return -1;
    *value = (uint64_t)parsed;
    return 0;
}

static int parse_options(int argc, char **argv, struct options_v01 *options) {
    int index;
    (void)memset(options, 0, sizeof(*options));
    for (index = 1; index < argc; ++index) {
        if (strcmp(argv[index], "--") == 0) {
            options->command = &argv[index + 1];
            break;
        }
        if (index + 1 >= argc) return -1;
        if (strcmp(argv[index], "--coordination-root") == 0) {
            if (put_once(&options->root, argv[++index]) != 0) return -1;
        } else if (strcmp(argv[index], "--run-id") == 0) {
            if (put_once(&options->run_id, argv[++index]) != 0) return -1;
        } else if (strcmp(argv[index], "--nonce") == 0) {
            if (put_once(&options->nonce, argv[++index]) != 0) return -1;
        } else if (strcmp(argv[index], "--invocation-ordinal") == 0) {
            if (options->invocation_ordinal != 0U ||
                positive_u64(argv[++index], &options->invocation_ordinal) != 0) return -1;
        } else if (strcmp(argv[index], "--sif-sha256") == 0) {
            if (put_once(&options->sif_sha256, argv[++index]) != 0) return -1;
        } else if (strcmp(argv[index], "--command-argv-sha256") == 0) {
            if (put_once(&options->command_argv_sha256, argv[++index]) != 0) return -1;
        } else {
            return -1;
        }
    }
    return options->root != NULL && options->root[0] == '/' &&
           safe_run_id(options->run_id) && digest(options->nonce) &&
           options->invocation_ordinal > 0U && digest(options->sif_sha256) &&
           digest(options->command_argv_sha256) && options->command != NULL &&
           options->command[0] != NULL && options->command[0][0] == '/' ? 0 : -1;
}

int main(int argc, char **argv) {
    struct options_v01 options;
    char *ready = NULL;
    size_t ready_size = 0U;
    char *release = NULL;
    size_t release_size = 0U;
    if (argc == 2 && strcmp(argv[1], "--help") == 0) {
        (void)fputs(usage_v01, stdout);
        return 0;
    }
    if (parse_options(argc, argv, &options) != 0) {
        (void)fputs(usage_v01, stderr);
        return 64;
    }
    if (ambit_witness_ready_json_v01(
            options.run_id, options.nonce, options.invocation_ordinal,
            options.sif_sha256, options.command_argv_sha256,
            &ready, &ready_size) != 0 ||
        ambit_gate_publish_v01(
            options.root, "invocation-ready.json", ready, ready_size) != 0 ||
        ambit_gate_wait_v01(
            options.root, "invocation-release.json", &release, &release_size) != 0 ||
        ambit_witness_validate_release_json_v01(
            release, release_size, options.run_id, options.nonce,
            options.invocation_ordinal, options.sif_sha256,
            options.command_argv_sha256) != 0) {
        free(ready);
        free(release);
        return 70;
    }
    free(ready);
    free(release);
    execve(options.command[0], options.command, environ);
    return 71;
}
