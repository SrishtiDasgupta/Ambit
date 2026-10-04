#include "gate_identity_linux_v01.h"

#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static int read_one_line(const char *path, char *destination, size_t capacity) {
    FILE *stream;
    size_t length;

    stream = fopen(path, "r");
    if (stream == NULL) {
        return -1;
    }
    if (fgets(destination, (int)capacity, stream) == NULL) {
        (void)fclose(stream);
        return -1;
    }
    if (fclose(stream) != 0) {
        return -1;
    }
    length = strlen(destination);
    while (length > 0U &&
           (destination[length - 1U] == '\n' || destination[length - 1U] == '\r')) {
        destination[--length] = '\0';
    }
    return length == 0U ? -1 : 0;
}

static int read_start_ticks(uint64_t *result) {
    char line[4096];
    char *cursor;
    char *token;
    char *save = NULL;
    unsigned int field = 3U;
    char *end = NULL;
    unsigned long long value;

    if (read_one_line("/proc/self/stat", line, sizeof(line)) != 0) {
        return -1;
    }
    cursor = strrchr(line, ')');
    if (cursor == NULL || cursor[1] != ' ') {
        return -1;
    }
    cursor += 2;
    token = strtok_r(cursor, " ", &save);
    while (token != NULL && field < 22U) {
        token = strtok_r(NULL, " ", &save);
        ++field;
    }
    if (token == NULL || field != 22U) {
        return -1;
    }
    errno = 0;
    value = strtoull(token, &end, 10);
    if (errno != 0 || end == token || *end != '\0' || value == 0ULL) {
        return -1;
    }
    *result = (uint64_t)value;
    return 0;
}

static int read_cgroup(char *path, size_t capacity, uint64_t *identifier) {
    char line[AMBIT_GATE_TEXT_V01 + 8U];
    struct stat metadata;
    char full[AMBIT_GATE_TEXT_V01 + 32U];

    if (read_one_line("/proc/self/cgroup", line, sizeof(line)) != 0 ||
        strncmp(line, "0::/", 4U) != 0 || strlen(line + 3) >= capacity) {
        return -1;
    }
    (void)strcpy(path, line + 3);
    if (snprintf(full, sizeof(full), "/sys/fs/cgroup%s", path) < 0 ||
        stat(full, &metadata) != 0 || metadata.st_ino == 0U) {
        return -1;
    }
    *identifier = (uint64_t)metadata.st_ino;
    return 0;
}

static int unsigned_environment(const char *name, uint64_t *result) {
    const char *text = getenv(name);
    char *end = NULL;
    unsigned long long value;

    if (text == NULL || *text == '\0') {
        return -1;
    }
    errno = 0;
    value = strtoull(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0' || value == 0ULL) {
        return -1;
    }
    *result = (uint64_t)value;
    return 0;
}

int ambit_gate_identity_linux_acquire_v01(
    const char *mode,
    const char *cluster_name,
    struct ambit_gate_identity_v01 *identity
) {
    const char *step;

    if (mode == NULL || cluster_name == NULL || identity == NULL ||
        strlen(cluster_name) >= sizeof(identity->cluster_name)) {
        return -1;
    }
    (void)memset(identity, 0, sizeof(*identity));
    identity->pid = getpid();
    if (identity->pid <= 0 ||
        gethostname(identity->host_name, sizeof(identity->host_name)) != 0 ||
        identity->host_name[sizeof(identity->host_name) - 1U] != '\0' ||
        read_one_line("/proc/sys/kernel/random/boot_id", identity->boot_id,
                      sizeof(identity->boot_id)) != 0 ||
        read_start_ticks(&identity->process_start_ticks) != 0 ||
        unsigned_environment("SLURM_JOB_ID", &identity->job_id) != 0 ||
        read_cgroup(identity->cgroup_path, sizeof(identity->cgroup_path),
                    &identity->cgroup_id) != 0) {
        return -1;
    }
    (void)strcpy(identity->cluster_name, cluster_name);
    if (strcmp(mode, "step") == 0) {
        step = getenv("SLURM_STEP_ID");
        if (step == NULL || *step == '\0' ||
            snprintf(identity->step_id, sizeof(identity->step_id), "%llu.%s",
                     (unsigned long long)identity->job_id, step) < 0) {
            return -1;
        }
    }
    return 0;
}
