#include "gate_json_v01.h"

#include <json-c/json.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static const char schema_version_v01[] = "ambit.pilot-barrier/v0.1";

static int add_string(struct json_object *object, const char *key, const char *value) {
    struct json_object *member = json_object_new_string(value);
    if (member == NULL || json_object_object_add(object, key, member) != 0) {
        json_object_put(member);
        return -1;
    }
    return 0;
}

static int add_u64(struct json_object *object, const char *key, uint64_t value) {
    struct json_object *member = json_object_new_uint64(value);
    if (member == NULL || json_object_object_add(object, key, member) != 0) {
        json_object_put(member);
        return -1;
    }
    return 0;
}

static int exact_string(struct json_object *object, const char *key, const char *expected) {
    struct json_object *member = NULL;
    return json_object_object_get_ex(object, key, &member) &&
           json_object_is_type(member, json_type_string) &&
           strcmp(json_object_get_string(member), expected) == 0;
}

int ambit_gate_ready_json_v01(
    const char *mode,
    const char *run_id,
    const char *nonce,
    const struct ambit_gate_identity_v01 *identity,
    char **payload,
    size_t *payload_size
) {
    struct json_object *root = NULL;
    struct json_object *writer = NULL;
    struct json_object *subject = NULL;
    const char *encoded;
    char timestamp[32];
    time_t now;
    struct tm utc;
    const char *type = strcmp(mode, "job") == 0 ? "job-ready" : "step-ready";
    const char *role = strcmp(mode, "job") == 0 ? "batch-gate" : "step-gate";

    if (run_id == NULL || nonce == NULL || identity == NULL || payload == NULL ||
        payload_size == NULL || time(&now) == (time_t)-1 ||
        gmtime_r(&now, &utc) == NULL ||
        strftime(timestamp, sizeof(timestamp), "%Y-%m-%dT%H:%M:%SZ", &utc) == 0U) {
        return -1;
    }
    root = json_object_new_object();
    writer = json_object_new_object();
    subject = json_object_new_object();
    if (root == NULL || writer == NULL || subject == NULL ||
        add_string(root, "schema_version", schema_version_v01) != 0 ||
        add_string(root, "run_id", run_id) != 0 ||
        add_string(root, "nonce", nonce) != 0 ||
        add_string(root, "record_type", type) != 0 ||
        add_string(root, "created_at_utc", timestamp) != 0 ||
        add_u64(root, "barrier_timeout_seconds", 120U) != 0 ||
        add_string(writer, "role", role) != 0 ||
        add_string(writer, "host_name", identity->host_name) != 0 ||
        add_string(writer, "boot_id", identity->boot_id) != 0 ||
        add_u64(writer, "pid", (uint64_t)identity->pid) != 0 ||
        add_u64(writer, "process_start_ticks", identity->process_start_ticks) != 0 ||
        add_string(subject, "cluster_name", identity->cluster_name) != 0 ||
        add_u64(subject, "job_id", identity->job_id) != 0 ||
        add_string(subject, "node_name", identity->host_name) != 0 ||
        add_string(subject, "boot_id", identity->boot_id) != 0 ||
        add_u64(subject, "pid", (uint64_t)identity->pid) != 0 ||
        add_u64(subject, "process_start_ticks", identity->process_start_ticks) != 0 ||
        add_string(subject, "cgroup_path", identity->cgroup_path) != 0 ||
        add_u64(subject, "cgroup_id", identity->cgroup_id) != 0 ||
        (strcmp(mode, "step") == 0 && add_string(subject, "step_id", identity->step_id) != 0) ||
        json_object_object_add(root, "writer", writer) != 0 ||
        json_object_object_add(root, "subject", subject) != 0) {
        json_object_put(root);
        json_object_put(writer);
        json_object_put(subject);
        return -1;
    }
    writer = NULL;
    subject = NULL;
    encoded = json_object_to_json_string_ext(root, JSON_C_TO_STRING_PLAIN);
    if (encoded == NULL) {
        json_object_put(root);
        return -1;
    }
    *payload_size = strlen(encoded) + 1U;
    *payload = malloc(*payload_size);
    if (*payload == NULL) {
        json_object_put(root);
        return -1;
    }
    (void)memcpy(*payload, encoded, *payload_size - 1U);
    (*payload)[*payload_size - 1U] = '\n';
    json_object_put(root);
    return 0;
}

int ambit_gate_validate_release_json_v01(
    const char *payload,
    size_t payload_size,
    const char *mode,
    const char *run_id,
    const char *nonce,
    const char *sif_sha256,
    char *const command_argv[]
) {
    struct json_tokener *tokener;
    struct json_object *root;
    enum json_tokener_error error;
    const char *expected_type = strcmp(mode, "job") == 0
        ? "job-release" : "workload-release";

    (void)sif_sha256;
    (void)command_argv;
    if (payload == NULL || payload_size == 0U || payload_size > 65536U) {
        return -1;
    }
    tokener = json_tokener_new_ex(32);
    if (tokener == NULL) {
        return -1;
    }
    root = json_tokener_parse_ex(tokener, payload, (int)payload_size);
    error = json_tokener_get_error(tokener);
    json_tokener_free(tokener);
    if (error != json_tokener_success || root == NULL ||
        !json_object_is_type(root, json_type_object) ||
        !exact_string(root, "schema_version", schema_version_v01) ||
        !exact_string(root, "run_id", run_id) ||
        !exact_string(root, "nonce", nonce) ||
        !exact_string(root, "record_type", expected_type)) {
        json_object_put(root);
        return -1;
    }
    json_object_put(root);
    return 0;
}
