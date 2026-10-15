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
    const char *root;
    const char *run_id;
    const char *nonce;
    const char *cluster;
    const char *sif_path;
    const char *sif_sha256;
    char **command;
};

static const char usage_v01[] =
    "usage: ambit-production-gate-v01 --coordination-root ABSOLUTE_PATH "
    "--run-id RUN_ID --nonce 64_HEX --cluster-name NAME "
    "--sif-path ABSOLUTE_PATH --sif-sha256 64_HEX "
    "-- ABSOLUTE_COMMAND [ARG ...]\n";

static int hex_digest(const char *text) {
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
    if (length == 0U || length > 128U ||
        !((text[0] >= 'A' && text[0] <= 'Z') ||
          (text[0] >= 'a' && text[0] <= 'z') ||
          (text[0] >= '0' && text[0] <= '9'))) return 0;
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

static int canonical_absolute_path(const char *text) {
    const char *segment;
    const char *cursor;
    size_t length;

    if (text == NULL || text[0] != '/') return 0;
    length = strlen(text);
    if (length > 1U && text[length - 1U] == '/') return 0;
    segment = text + 1;
    for (cursor = segment;; ++cursor) {
        if (*cursor == '/' || *cursor == '\0') {
            size_t size = (size_t)(cursor - segment);
            if (size == 0U || (size == 1U && segment[0] == '.') ||
                (size == 2U && segment[0] == '.' && segment[1] == '.')) return 0;
            if (*cursor == '\0') return 1;
            segment = cursor + 1;
        }
    }
}

static int ascii_arguments(char *const arguments[]) {
    size_t argument;
    size_t index;

    if (arguments == NULL || arguments[0] == NULL) return 0;
    for (argument = 0U; arguments[argument] != NULL; ++argument) {
        for (index = 0U; arguments[argument][index] != '\0'; ++index) {
            if ((unsigned char)arguments[argument][index] > 127U) return 0;
        }
    }
    return 1;
}

static int put_once(const char **destination, const char *value) {
    if (*destination != NULL || value == NULL || *value == '\0') return -1;
    *destination = value;
    return 0;
}

static int file_sha256(const char *path, int follow_proc_link, char digest[65]) {
    struct stat before;
    struct stat after;
    EVP_MD_CTX *context = NULL;
    unsigned char result[EVP_MAX_MD_SIZE];
    unsigned int result_size = 0U;
    unsigned char buffer[65536];
    ssize_t count;
    int descriptor = -1;
    int flags = O_RDONLY;
    size_t index;
    int status = -1;

    if (path == NULL || (!follow_proc_link &&
        (lstat(path, &before) != 0 || !S_ISREG(before.st_mode) ||
         S_ISLNK(before.st_mode)))) return -1;
    if (!follow_proc_link) flags |= O_NOFOLLOW;
    descriptor = open(path, flags);
    context = EVP_MD_CTX_new();
    if (descriptor < 0 || context == NULL || fstat(descriptor, &before) != 0 ||
        !S_ISREG(before.st_mode) || before.st_size <= 0 ||
        EVP_DigestInit_ex(context, EVP_sha256(), NULL) != 1) goto finished;
    while ((count = read(descriptor, buffer, sizeof(buffer))) > 0) {
        if (EVP_DigestUpdate(context, buffer, (size_t)count) != 1) goto finished;
    }
    if (count < 0 || fstat(descriptor, &after) != 0 ||
        before.st_dev != after.st_dev || before.st_ino != after.st_ino ||
        before.st_size != after.st_size || before.st_mtim.tv_sec != after.st_mtim.tv_sec ||
        before.st_mtim.tv_nsec != after.st_mtim.tv_nsec ||
        EVP_DigestFinal_ex(context, result, &result_size) != 1 ||
        result_size != 32U) goto finished;
    for (index = 0U; index < result_size; ++index) {
        (void)snprintf(&digest[index * 2U], 3U, "%02x", result[index]);
    }
    digest[64] = '\0';
    status = 0;
finished:
    EVP_MD_CTX_free(context);
    if (descriptor >= 0) (void)close(descriptor);
    return status;
}

static int identity_equal(
    const struct ambit_gate_identity_v01 *left,
    const struct ambit_gate_identity_v01 *right
) {
    return left->pid == right->pid && left->job_id == right->job_id &&
           left->process_start_ticks == right->process_start_ticks &&
           left->cgroup_id == right->cgroup_id &&
           strcmp(left->host_name, right->host_name) == 0 &&
           strcmp(left->boot_id, right->boot_id) == 0 &&
           strcmp(left->cluster_name, right->cluster_name) == 0 &&
           strcmp(left->step_id, right->step_id) == 0 &&
           strcmp(left->cgroup_path, right->cgroup_path) == 0;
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
        } else if (strcmp(argv[index], "--cluster-name") == 0) {
            if (put_once(&options->cluster, argv[++index]) != 0) return -1;
        } else if (strcmp(argv[index], "--sif-path") == 0) {
            if (put_once(&options->sif_path, argv[++index]) != 0) return -1;
        } else if (strcmp(argv[index], "--sif-sha256") == 0) {
            if (put_once(&options->sif_sha256, argv[++index]) != 0) return -1;
        } else return -1;
    }
    return canonical_absolute_path(options->root) &&
           safe_run_id(options->run_id) && hex_digest(options->nonce) &&
           options->cluster != NULL && canonical_absolute_path(options->sif_path) &&
           hex_digest(options->sif_sha256) &&
           options->command != NULL && options->command[0] != NULL &&
           canonical_absolute_path(options->command[0]) &&
           ascii_arguments(options->command) ? 0 : -1;
}

int main(int argc, char **argv) {
    struct options_v01 options;
    struct ambit_gate_identity_v01 identity;
    struct ambit_gate_identity_v01 rechecked;
    struct stat root_metadata;
    char observed_sif_sha256[65];
    char gate_sha256[65];
    char subject_sha256[65];
    char command_sha256[65];
    char *ready = NULL;
    size_t ready_size = 0U;
    char *release = NULL;
    size_t release_size = 0U;
    int valid;

    if (argc == 2 && strcmp(argv[1], "--help") == 0) {
        (void)fputs(usage_v01, stdout);
        return 0;
    }
    if (parse_options(argc, argv, &options) != 0) {
        (void)fputs(usage_v01, stderr);
        return 64;
    }
    if (lstat(options.root, &root_metadata) != 0 ||
        !S_ISDIR(root_metadata.st_mode) || S_ISLNK(root_metadata.st_mode) ||
        (root_metadata.st_mode & 0777) != 0700 ||
        file_sha256(options.sif_path, 0, observed_sif_sha256) != 0 ||
        strcmp(observed_sif_sha256, options.sif_sha256) != 0 ||
        file_sha256("/proc/self/exe", 1, gate_sha256) != 0 ||
        ambit_gate_identity_linux_acquire_v01("step", options.cluster, &identity) != 0 ||
        ambit_production_gate_ready_json_v01(
            options.run_id, options.nonce, options.sif_sha256, options.command,
            gate_sha256, &identity, &ready, &ready_size, subject_sha256,
            command_sha256) != 0 ||
        ambit_gate_publish_v01(options.root, "workload-ready.json", ready,
                              ready_size) != 0 ||
        ambit_gate_wait_v01(options.root, "workload-release.json", &release,
                           &release_size) != 0) {
        free(ready);
        free(release);
        return 70;
    }
    valid = ambit_production_gate_validate_release_json_v01(
        release, release_size, options.run_id, options.nonce,
        options.sif_sha256, options.command, subject_sha256, command_sha256);
    free(ready);
    free(release);
    if (valid != 0 ||
        ambit_gate_identity_linux_acquire_v01("step", options.cluster, &rechecked) != 0 ||
        !identity_equal(&identity, &rechecked)) return 70;
    execve(options.command[0], options.command, environ);
    return 71;
}
