#include "gate_identity_linux_v01.h"
#include "gate_json_v01.h"
#include "gate_store_v01.h"
#include "gate_wait_v01.h"

#include <fcntl.h>
#include <openssl/evp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

extern char **environ;

struct options_v01 {
    const char *mode;
    const char *root;
    const char *run_id;
    const char *nonce;
    const char *cluster;
    const char *sif_path;
    const char *sif_sha256;
    char **command;
};

static const char usage_v01[] =
    "usage: ambit-pilot-gate-v01 --mode job|step "
    "--coordination-root ABSOLUTE_PATH --run-id RUN_ID --nonce 64_HEX "
    "--cluster-name NAME [--sif-path ABSOLUTE_PATH --sif-sha256 64_HEX] "
    "-- ABSOLUTE_COMMAND [ARG ...]\n";

static int hex_digest(const char *text) {
    size_t index;
    if (text == NULL || strlen(text) != 64U) {
        return 0;
    }
    for (index = 0U; index < 64U; ++index) {
        if (!((text[index] >= '0' && text[index] <= '9') ||
              (text[index] >= 'a' && text[index] <= 'f'))) {
            return 0;
        }
    }
    return 1;
}

static int safe_run_id(const char *text) {
    size_t index;
    size_t length = text == NULL ? 0U : strlen(text);
    if (length == 0U || length > 128U ||
        !((text[0] >= 'A' && text[0] <= 'Z') ||
          (text[0] >= 'a' && text[0] <= 'z') ||
          (text[0] >= '0' && text[0] <= '9'))) {
        return 0;
    }
    for (index = 1U; index < length; ++index) {
        if (!((text[index] >= 'A' && text[index] <= 'Z') ||
              (text[index] >= 'a' && text[index] <= 'z') ||
              (text[index] >= '0' && text[index] <= '9') ||
              text[index] == '.' || text[index] == '_' || text[index] == '-')) {
            return 0;
        }
    }
    return 1;
}

static int put_once(const char **destination, const char *value) {
    if (*destination != NULL || value == NULL || *value == '\0') {
        return -1;
    }
    *destination = value;
    return 0;
}

static int file_sha256(const char *path, char digest[65]) {
    struct stat metadata;
    EVP_MD_CTX *context = NULL;
    unsigned char result[EVP_MAX_MD_SIZE];
    unsigned int result_size = 0U;
    unsigned char buffer[65536];
    ssize_t count;
    int descriptor = -1;
    size_t index;
    int status = -1;

    if (path == NULL || lstat(path, &metadata) != 0 || !S_ISREG(metadata.st_mode) ||
        S_ISLNK(metadata.st_mode)) {
        return -1;
    }
    descriptor = open(path, O_RDONLY | O_NOFOLLOW);
    context = EVP_MD_CTX_new();
    if (descriptor < 0 || context == NULL ||
        EVP_DigestInit_ex(context, EVP_sha256(), NULL) != 1) {
        goto finished;
    }
    while ((count = read(descriptor, buffer, sizeof(buffer))) > 0) {
        if (EVP_DigestUpdate(context, buffer, (size_t)count) != 1) {
            goto finished;
        }
    }
    if (count < 0 || EVP_DigestFinal_ex(context, result, &result_size) != 1 ||
        result_size != 32U) {
        goto finished;
    }
    for (index = 0U; index < result_size; ++index) {
        (void)snprintf(&digest[index * 2U], 3U, "%02x", result[index]);
    }
    digest[64] = '\0';
    status = 0;

finished:
    EVP_MD_CTX_free(context);
    if (descriptor >= 0) {
        (void)close(descriptor);
    }
    return status;
}

static int parse_options(int argc, char **argv, struct options_v01 *options) {
    int index;
    (void)memset(options, 0, sizeof(*options));
    for (index = 1; index < argc; ++index) {
        if (strcmp(argv[index], "--") == 0) {
            options->command = &argv[index + 1];
            break;
        }
        if (index + 1 >= argc) {
            return -1;
        }
        if (strcmp(argv[index], "--mode") == 0) {
            if (put_once(&options->mode, argv[++index]) != 0) return -1;
        } else if (strcmp(argv[index], "--coordination-root") == 0) {
            if (put_once(&options->root, argv[++index]) != 0) return -1;
        } else if (strcmp(argv[index], "--run-id") == 0) {
            if (put_once(&options->run_id, argv[++index]) != 0) return -1;
        } else if (strcmp(argv[index], "--nonce") == 0) {
            if (put_once(&options->nonce, argv[++index]) != 0) return -1;
        } else if (strcmp(argv[index], "--cluster-name") == 0) {
            if (put_once(&options->cluster, argv[++index]) != 0) return -1;
        } else if (strcmp(argv[index], "--sif-path") == 0) {
            if (put_once(&options->sif_path, argv[++index]) != 0) return -1;
        } else if (strcmp(argv[index], "--sif-sha256") == 0) {
            if (put_once(&options->sif_sha256, argv[++index]) != 0) return -1;
        } else {
            return -1;
        }
    }
    if (options->mode == NULL || options->root == NULL || options->root[0] != '/' ||
        options->run_id == NULL || !safe_run_id(options->run_id) ||
        !hex_digest(options->nonce) || options->cluster == NULL ||
        options->command == NULL || options->command[0] == NULL ||
        options->command[0][0] != '/') {
        return -1;
    }
    if (strcmp(options->mode, "job") == 0) {
        return options->sif_path == NULL && options->sif_sha256 == NULL ? 0 : -1;
    }
    if (strcmp(options->mode, "step") == 0) {
        return options->sif_path != NULL && options->sif_path[0] == '/' &&
               hex_digest(options->sif_sha256) ? 0 : -1;
    }
    return -1;
}

int main(int argc, char **argv) {
    struct options_v01 options;
    struct ambit_gate_identity_v01 identity;
    char *ready = NULL;
    size_t ready_size = 0U;
    char *release = NULL;
    size_t release_size = 0U;
    const char *ready_name;
    const char *release_name;
    char observed_sif_sha256[65];

    if (argc == 2 && strcmp(argv[1], "--help") == 0) {
        (void)fputs(usage_v01, stdout);
        return 0;
    }
    if (parse_options(argc, argv, &options) != 0) {
        (void)fputs(usage_v01, stderr);
        return 64;
    }
    ready_name = strcmp(options.mode, "job") == 0 ? "job-ready.json" : "step-ready.json";
    release_name = strcmp(options.mode, "job") == 0
        ? "job-release.json" : "workload-release.json";
    if (strcmp(options.mode, "step") == 0 &&
        (file_sha256(options.sif_path, observed_sif_sha256) != 0 ||
         strcmp(observed_sif_sha256, options.sif_sha256) != 0)) {
        return 70;
    }
    if (ambit_gate_identity_linux_acquire_v01(options.mode, options.cluster, &identity) != 0 ||
        ambit_gate_ready_json_v01(options.mode, options.run_id, options.nonce, &identity,
                                  &ready, &ready_size) != 0 ||
        ambit_gate_publish_v01(options.root, ready_name, ready, ready_size) != 0 ||
        ambit_gate_wait_v01(options.root, release_name, &release, &release_size) != 0 ||
        ambit_gate_validate_release_json_v01(release, release_size, options.mode,
                                             options.run_id, options.nonce,
                                             &identity,
                                             options.sif_sha256, options.command) != 0) {
        free(ready);
        free(release);
        return 70;
    }
    free(ready);
    free(release);
    execve(options.command[0], options.command, environ);
    return 71;
}
