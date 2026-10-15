#include "gate_json_v01.h"

#include <json-c/json.h>
#include <openssl/evp.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static const char schema_v01[] = "ambit.production-workload-barrier/v0.1";
static const char subject_schema_v01[] = "ambit.production-runtime-subject/v0.1";
static const char *const channels_v01[] = {
    "process-lifecycle",
    "filesystem",
    "network-service",
    "credential-context",
    "slurm",
    "apptainer",
    "device-accelerator",
};

static int sha256_parts(
    const unsigned char *const parts[],
    const size_t sizes[],
    size_t count,
    char digest[65]
) {
    EVP_MD_CTX *context = NULL;
    unsigned char result[EVP_MAX_MD_SIZE];
    unsigned int result_size = 0U;
    size_t index;
    int status = -1;

    context = EVP_MD_CTX_new();
    if (context == NULL || EVP_DigestInit_ex(context, EVP_sha256(), NULL) != 1) {
        goto finished;
    }
    for (index = 0U; index < count; ++index) {
        if (EVP_DigestUpdate(context, parts[index], sizes[index]) != 1) {
            goto finished;
        }
    }
    if (EVP_DigestFinal_ex(context, result, &result_size) != 1 ||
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
    return status;
}

static int sha256_line(const char *text, char digest[65]) {
    static const unsigned char newline = '\n';
    const unsigned char *parts[2];
    size_t sizes[2];

    if (text == NULL) return -1;
    parts[0] = (const unsigned char *)text;
    sizes[0] = strlen(text);
    parts[1] = &newline;
    sizes[1] = 1U;
    return sha256_parts(parts, sizes, 2U, digest);
}

static int add_string(struct json_object *object, const char *key, const char *value) {
    struct json_object *member;

    if (object == NULL || key == NULL || value == NULL) return -1;
    member = json_object_new_string(value);
    if (member == NULL || json_object_object_add(object, key, member) != 0) {
        json_object_put(member);
        return -1;
    }
    return 0;
}

static int add_u64(struct json_object *object, const char *key, uint64_t value) {
    struct json_object *member;

    if (object == NULL || key == NULL || value == 0U) return -1;
    member = json_object_new_uint64(value);
    if (member == NULL || json_object_object_add(object, key, member) != 0) {
        json_object_put(member);
        return -1;
    }
    return 0;
}

static int append_string(struct json_object *array, const char *value) {
    struct json_object *member;

    if (array == NULL || value == NULL) return -1;
    member = json_object_new_string(value);
    if (member == NULL || json_object_array_add(array, member) != 0) {
        json_object_put(member);
        return -1;
    }
    return 0;
}

static int ascii_string(const char *value) {
    const unsigned char *cursor = (const unsigned char *)value;

    if (value == NULL) return 0;
    while (*cursor != 0U) {
        if (*cursor > 127U) return 0;
        ++cursor;
    }
    return 1;
}

static int command_array(
    char *const command_argv[],
    struct json_object **result
) {
    struct json_object *array;
    size_t index;

    if (command_argv == NULL || command_argv[0] == NULL || result == NULL) return -1;
    array = json_object_new_array();
    if (array == NULL) return -1;
    for (index = 0U; command_argv[index] != NULL; ++index) {
        if (!ascii_string(command_argv[index]) ||
            append_string(array, command_argv[index]) != 0) {
            json_object_put(array);
            return -1;
        }
    }
    *result = array;
    return 0;
}

static int command_digest(
    char *const command_argv[],
    char digest[65]
) {
    struct json_object *array = NULL;
    const char *encoded;
    int status = -1;

    if (command_array(command_argv, &array) != 0) return -1;
    encoded = json_object_to_json_string_ext(
        array, JSON_C_TO_STRING_PLAIN | JSON_C_TO_STRING_NOSLASHESCAPE
    );
    if (encoded != NULL && sha256_line(encoded, digest) == 0) status = 0;
    json_object_put(array);
    return status;
}

static int timestamp(char output[28]) {
    char base[21];
    struct timespec now;
    struct tm utc;

    return clock_gettime(CLOCK_REALTIME, &now) == 0 &&
           gmtime_r(&now.tv_sec, &utc) != NULL &&
           strftime(base, sizeof(base), "%Y-%m-%dT%H:%M:%S", &utc) == 19U &&
           snprintf(output, 28U, "%s.%06ldZ", base, now.tv_nsec / 1000L) == 27
        ? 0 : -1;
}

static int lifetime_identity(
    const struct ambit_gate_identity_v01 *identity,
    char output[89]
) {
    static const unsigned char separator = 0U;
    const unsigned char *parts[5];
    size_t sizes[5];
    char tgid[32];
    char ticks[32];
    char digest[65];
    int tgid_size;
    int ticks_size;

    if (identity == NULL || identity->pid <= 0) return -1;
    tgid_size = snprintf(tgid, sizeof(tgid), "%ld", (long)identity->pid);
    ticks_size = snprintf(
        ticks, sizeof(ticks), "%llu",
        (unsigned long long)identity->process_start_ticks
    );
    if (tgid_size <= 0 || (size_t)tgid_size >= sizeof(tgid) ||
        ticks_size <= 0 || (size_t)ticks_size >= sizeof(ticks)) return -1;
    parts[0] = (const unsigned char *)identity->boot_id;
    sizes[0] = strlen(identity->boot_id);
    parts[1] = &separator;
    sizes[1] = 1U;
    parts[2] = (const unsigned char *)tgid;
    sizes[2] = (size_t)tgid_size;
    parts[3] = &separator;
    sizes[3] = 1U;
    parts[4] = (const unsigned char *)ticks;
    sizes[4] = (size_t)ticks_size;
    if (sha256_parts(parts, sizes, 5U, digest) != 0 ||
        snprintf(output, 89U, "process-lifetime-sha256:%s", digest) != 88) {
        return -1;
    }
    return 0;
}

static int subject_object(
    const char *run_id,
    const char *gate_executable_sha256,
    const struct ambit_gate_identity_v01 *identity,
    struct json_object **result
) {
    struct json_object *subject;
    char lifetime[89];

    if (run_id == NULL || gate_executable_sha256 == NULL || identity == NULL ||
        result == NULL || identity->step_id[0] == '\0' ||
        lifetime_identity(identity, lifetime) != 0) return -1;
    subject = json_object_new_object();
    if (subject == NULL ||
        add_string(subject, "boot_id", identity->boot_id) != 0 ||
        add_u64(subject, "cgroup_id", identity->cgroup_id) != 0 ||
        add_string(subject, "cgroup_path", identity->cgroup_path) != 0 ||
        add_string(subject, "cluster_name", identity->cluster_name) != 0 ||
        add_string(subject, "executable_sha256", gate_executable_sha256) != 0 ||
        add_u64(subject, "job_id", identity->job_id) != 0 ||
        add_string(subject, "node_name", identity->host_name) != 0 ||
        add_u64(subject, "pid", (uint64_t)identity->pid) != 0 ||
        add_string(subject, "process_lifetime_identity", lifetime) != 0 ||
        add_u64(subject, "process_start_ticks", identity->process_start_ticks) != 0 ||
        add_string(subject, "run_id", run_id) != 0 ||
        add_string(subject, "schema_version", subject_schema_v01) != 0 ||
        add_string(subject, "step_id", identity->step_id) != 0 ||
        add_u64(subject, "tgid", (uint64_t)identity->pid) != 0) {
        json_object_put(subject);
        return -1;
    }
    *result = subject;
    return 0;
}

static int encoded_line(
    struct json_object *object,
    char **payload,
    size_t *payload_size
) {
    const char *encoded;
    size_t size;

    if (object == NULL || payload == NULL || payload_size == NULL) return -1;
    encoded = json_object_to_json_string_ext(
        object, JSON_C_TO_STRING_PLAIN | JSON_C_TO_STRING_NOSLASHESCAPE
    );
    if (encoded == NULL) return -1;
    size = strlen(encoded);
    *payload = malloc(size + 2U);
    if (*payload == NULL) return -1;
    (void)memcpy(*payload, encoded, size);
    (*payload)[size] = '\n';
    (*payload)[size + 1U] = '\0';
    *payload_size = size + 1U;
    return 0;
}

int ambit_production_gate_ready_json_v01(
    const char *run_id,
    const char *nonce,
    const char *sif_sha256,
    char *const command_argv[],
    const char *gate_executable_sha256,
    const struct ambit_gate_identity_v01 *identity,
    char **payload,
    size_t *payload_size,
    char subject_sha256[65],
    char command_argv_sha256[65]
) {
    struct json_object *root = NULL;
    struct json_object *subject = NULL;
    const char *encoded_subject;
    char created_at_utc[28];
    int status = -1;

    if (run_id == NULL || nonce == NULL || sif_sha256 == NULL ||
        gate_executable_sha256 == NULL || identity == NULL || payload == NULL ||
        payload_size == NULL || subject_sha256 == NULL ||
        command_argv_sha256 == NULL || timestamp(created_at_utc) != 0 ||
        command_digest(command_argv, command_argv_sha256) != 0 ||
        subject_object(run_id, gate_executable_sha256, identity, &subject) != 0) {
        return -1;
    }
    encoded_subject = json_object_to_json_string_ext(
        subject, JSON_C_TO_STRING_PLAIN | JSON_C_TO_STRING_NOSLASHESCAPE
    );
    if (encoded_subject == NULL || sha256_line(encoded_subject, subject_sha256) != 0) {
        json_object_put(subject);
        return -1;
    }
    root = json_object_new_object();
    if (root == NULL ||
        add_string(root, "command_argv_sha256", command_argv_sha256) != 0 ||
        add_string(root, "created_at_utc", created_at_utc) != 0 ||
        add_string(root, "nonce", nonce) != 0 ||
        add_string(root, "record_type", "workload-ready") != 0 ||
        add_string(root, "run_id", run_id) != 0 ||
        add_string(root, "schema_version", schema_v01) != 0 ||
        add_string(root, "sif_sha256", sif_sha256) != 0 ||
        json_object_object_add(root, "subject", subject) != 0) {
        json_object_put(root);
        json_object_put(subject);
        return -1;
    }
    subject = NULL;
    status = encoded_line(root, payload, payload_size);
    json_object_put(root);
    return status;
}

static int exact_string(
    struct json_object *object,
    const char *key,
    const char *expected
) {
    struct json_object *member = NULL;

    return object != NULL && key != NULL && expected != NULL &&
           json_object_object_get_ex(object, key, &member) && member != NULL &&
           json_object_is_type(member, json_type_string) &&
           strcmp(json_object_get_string(member), expected) == 0;
}

static int digest_member(struct json_object *object, const char *key) {
    struct json_object *member = NULL;
    const char *value;
    size_t index;

    if (!json_object_object_get_ex(object, key, &member) || member == NULL ||
        !json_object_is_type(member, json_type_string) ||
        json_object_get_string_len(member) != 64) return 0;
    value = json_object_get_string(member);
    for (index = 0U; index < 64U; ++index) {
        if (!((value[index] >= '0' && value[index] <= '9') ||
              (value[index] >= 'a' && value[index] <= 'f'))) return 0;
    }
    return 1;
}

static int epoch_member(struct json_object *object) {
    struct json_object *member = NULL;
    const char *value;
    size_t index;
    static const char prefix[] = "compatibility-sha256:";

    if (!json_object_object_get_ex(object, "compatibility_epoch_id", &member) ||
        member == NULL || !json_object_is_type(member, json_type_string) ||
        json_object_get_string_len(member) != 85) return 0;
    value = json_object_get_string(member);
    if (strncmp(value, prefix, sizeof(prefix) - 1U) != 0) return 0;
    for (index = sizeof(prefix) - 1U; index < 85U; ++index) {
        if (!((value[index] >= '0' && value[index] <= '9') ||
              (value[index] >= 'a' && value[index] <= 'f'))) return 0;
    }
    return 1;
}

static int canonical_timestamp(struct json_object *object) {
    struct json_object *member = NULL;
    const char *value;
    size_t index;

    if (!json_object_object_get_ex(object, "created_at_utc", &member) ||
        member == NULL || !json_object_is_type(member, json_type_string) ||
        json_object_get_string_len(member) != 27) return 0;
    value = json_object_get_string(member);
    for (index = 0U; index < 27U; ++index) {
        if (index == 4U || index == 7U) {
            if (value[index] != '-') return 0;
        } else if (index == 10U) {
            if (value[index] != 'T') return 0;
        } else if (index == 13U || index == 16U) {
            if (value[index] != ':') return 0;
        } else if (index == 19U) {
            if (value[index] != '.') return 0;
        } else if (index == 26U) {
            if (value[index] != 'Z') return 0;
        } else if (value[index] < '0' || value[index] > '9') return 0;
    }
    return 1;
}

static int command_matches(
    struct json_object *array,
    char *const command_argv[]
) {
    struct json_object *member;
    size_t count = 0U;
    size_t index;

    while (command_argv != NULL && command_argv[count] != NULL) ++count;
    if (count == 0U || array == NULL ||
        !json_object_is_type(array, json_type_array) ||
        json_object_array_length(array) != count) return 0;
    for (index = 0U; index < count; ++index) {
        member = json_object_array_get_idx(array, index);
        if (member == NULL || !json_object_is_type(member, json_type_string) ||
            strcmp(json_object_get_string(member), command_argv[index]) != 0) {
            return 0;
        }
    }
    return 1;
}

static int preconditions_valid(struct json_object *array) {
    size_t index;
    struct json_object *entry;

    if (array == NULL || !json_object_is_type(array, json_type_array) ||
        json_object_array_length(array) !=
            sizeof(channels_v01) / sizeof(channels_v01[0])) return 0;
    for (index = 0U; index < sizeof(channels_v01) / sizeof(channels_v01[0]); ++index) {
        entry = json_object_array_get_idx(array, index);
        if (entry == NULL || !json_object_is_type(entry, json_type_object) ||
            json_object_object_length(entry) != 2 ||
            !exact_string(entry, "channel", channels_v01[index]) ||
            !digest_member(entry, "evidence_sha256")) return 0;
    }
    return 1;
}

static int canonical_payload(
    struct json_object *root,
    const char *payload,
    size_t payload_size
) {
    const char *encoded;
    size_t encoded_size;

    if (payload_size < 2U || payload[payload_size - 1U] != '\n') return 0;
    encoded = json_object_to_json_string_ext(
        root, JSON_C_TO_STRING_PLAIN | JSON_C_TO_STRING_NOSLASHESCAPE
    );
    if (encoded == NULL) return 0;
    encoded_size = strlen(encoded);
    return encoded_size + 1U == payload_size &&
           memcmp(encoded, payload, encoded_size) == 0;
}

int ambit_production_gate_validate_release_json_v01(
    const char *payload,
    size_t payload_size,
    const char *run_id,
    const char *nonce,
    const char *sif_sha256,
    char *const command_argv[],
    const char *subject_sha256,
    const char *command_argv_sha256
) {
    struct json_tokener *tokener = NULL;
    struct json_object *root = NULL;
    struct json_object *command = NULL;
    struct json_object *preconditions = NULL;
    enum json_tokener_error error;
    int valid = 0;

    if (payload == NULL || payload_size < 2U || payload_size > 65536U ||
        run_id == NULL || nonce == NULL || sif_sha256 == NULL ||
        command_argv == NULL || subject_sha256 == NULL ||
        command_argv_sha256 == NULL || payload[payload_size - 1U] != '\n') {
        return -1;
    }
    tokener = json_tokener_new_ex(32);
    if (tokener == NULL) return -1;
    root = json_tokener_parse_ex(tokener, payload, (int)(payload_size - 1U));
    error = json_tokener_get_error(tokener);
    json_tokener_free(tokener);
    if (error != json_tokener_success || root == NULL ||
        !json_object_is_type(root, json_type_object)) {
        json_object_put(root);
        return -1;
    }
    valid = canonical_payload(root, payload, payload_size) &&
            json_object_object_length(root) == 12 &&
            exact_string(root, "schema_version", schema_v01) &&
            exact_string(root, "record_type", "workload-release") &&
            exact_string(root, "run_id", run_id) &&
            exact_string(root, "nonce", nonce) &&
            canonical_timestamp(root) &&
            exact_string(root, "subject_sha256", subject_sha256) &&
            epoch_member(root) &&
            digest_member(root, "compatibility_manifest_sha256") &&
            exact_string(root, "sif_sha256", sif_sha256) &&
            exact_string(root, "command_argv_sha256", command_argv_sha256) &&
            json_object_object_get_ex(root, "command_argv", &command) &&
            command_matches(command, command_argv) &&
            json_object_object_get_ex(root, "channel_preconditions", &preconditions) &&
            preconditions_valid(preconditions);
    json_object_put(root);
    return valid ? 0 : -1;
}
