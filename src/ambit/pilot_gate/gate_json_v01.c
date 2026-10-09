#include "gate_json_v01.h"

#include <json-c/json.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static const char schema_version_v01[] = "ambit.pilot-barrier/v0.1";
static const char schema_version_v02[] = "ambit.pilot-barrier/v0.2";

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

static int add_null(struct json_object *object, const char *key) {
    return json_object_object_add(object, key, NULL) == 0 ? 0 : -1;
}

static int exact_string(struct json_object *object, const char *key, const char *expected) {
    struct json_object *member = NULL;
    return json_object_object_get_ex(object, key, &member) && member != NULL &&
           json_object_is_type(member, json_type_string) &&
           strcmp(json_object_get_string(member), expected) == 0;
}

static int nonempty_string(struct json_object *object, const char *key) {
    struct json_object *member = NULL;
    return json_object_object_get_ex(object, key, &member) && member != NULL &&
           json_object_is_type(member, json_type_string) &&
           json_object_get_string_len(member) > 0;
}

static int exact_u64(struct json_object *object, const char *key, uint64_t expected) {
    struct json_object *member = NULL;
    return json_object_object_get_ex(object, key, &member) && member != NULL &&
           json_object_is_type(member, json_type_int) &&
           json_object_get_uint64(member) == expected;
}

static int digest_string(struct json_object *object, const char *key) {
    struct json_object *member = NULL;
    const char *text;
    size_t index;

    if (!json_object_object_get_ex(object, key, &member) || member == NULL ||
        !json_object_is_type(member, json_type_string) ||
        json_object_get_string_len(member) != 64) {
        return 0;
    }
    text = json_object_get_string(member);
    for (index = 0U; index < 64U; ++index) {
        if (!((text[index] >= '0' && text[index] <= '9') ||
              (text[index] >= 'a' && text[index] <= 'f'))) {
            return 0;
        }
    }
    return 1;
}

static int string_members_equal(
    struct json_object *left,
    const char *left_key,
    struct json_object *right,
    const char *right_key
) {
    struct json_object *left_member = NULL;
    struct json_object *right_member = NULL;

    return json_object_object_get_ex(left, left_key, &left_member) &&
           left_member != NULL && json_object_is_type(left_member, json_type_string) &&
           json_object_object_get_ex(right, right_key, &right_member) &&
           right_member != NULL && json_object_is_type(right_member, json_type_string) &&
           strcmp(json_object_get_string(left_member),
                  json_object_get_string(right_member)) == 0;
}

static int sensor_bindings_valid(
    struct json_object *bindings,
    struct json_object *collector
) {
    struct json_object *filesystem;
    struct json_object *process;

    if (bindings == NULL || !json_object_is_type(bindings, json_type_array) ||
        json_object_array_length(bindings) != 2U) {
        return 0;
    }
    filesystem = json_object_array_get_idx(bindings, 0U);
    process = json_object_array_get_idx(bindings, 1U);
    return filesystem != NULL && json_object_is_type(filesystem, json_type_object) &&
           json_object_object_length(filesystem) == 3 &&
           exact_string(filesystem, "channel", "filesystem") &&
           nonempty_string(filesystem, "sensor_instance_id") &&
           digest_string(filesystem, "durable_context_sha256") &&
           process != NULL && json_object_is_type(process, json_type_object) &&
           json_object_object_length(process) == 3 &&
           exact_string(process, "channel", "process-lifecycle") &&
           nonempty_string(process, "sensor_instance_id") &&
           digest_string(process, "durable_context_sha256") &&
           string_members_equal(
               process, "sensor_instance_id", collector, "sensor_instance_id"
           ) &&
           string_members_equal(
               process,
               "durable_context_sha256",
               collector,
               "durable_context_sha256"
           );
}

static int canonical_timestamp(struct json_object *object) {
    struct json_object *member = NULL;
    const char *text;
    size_t index;

    if (!json_object_object_get_ex(object, "created_at_utc", &member) || member == NULL ||
        !json_object_is_type(member, json_type_string) ||
        json_object_get_string_len(member) != 27) {
        return 0;
    }
    text = json_object_get_string(member);
    for (index = 0U; index < 27U; ++index) {
        if (index == 4U || index == 7U) {
            if (text[index] != '-') return 0;
        } else if (index == 10U) {
            if (text[index] != 'T') return 0;
        } else if (index == 13U || index == 16U) {
            if (text[index] != ':') return 0;
        } else if (index == 19U) {
            if (text[index] != '.') return 0;
        } else if (index == 26U) {
            if (text[index] != 'Z') return 0;
        } else if (text[index] < '0' || text[index] > '9') {
            return 0;
        }
    }
    return 1;
}

static int identity_matches(
    struct json_object *subject,
    const char *mode,
    const struct ambit_gate_identity_v01 *identity
) {
    struct json_object *step = NULL;

    if (subject == NULL || !json_object_is_type(subject, json_type_object) ||
        json_object_object_length(subject) != 9 ||
        !exact_string(subject, "boot_id", identity->boot_id) ||
        !exact_u64(subject, "cgroup_id", identity->cgroup_id) ||
        !exact_string(subject, "cgroup_path", identity->cgroup_path) ||
        !exact_string(subject, "cluster_name", identity->cluster_name) ||
        !exact_u64(subject, "job_id", identity->job_id) ||
        !exact_string(subject, "node_name", identity->host_name) ||
        !exact_u64(subject, "pid", (uint64_t)identity->pid) ||
        !exact_u64(subject, "process_start_ticks", identity->process_start_ticks) ||
        !json_object_object_get_ex(subject, "step_id", &step)) {
        return 0;
    }
    if (strcmp(mode, "job") == 0) {
        return step == NULL;
    }
    return step != NULL && json_object_is_type(step, json_type_string) &&
           strcmp(json_object_get_string(step), identity->step_id) == 0;
}

static int writer_valid(struct json_object *writer) {
    struct json_object *member = NULL;
    return writer != NULL && json_object_is_type(writer, json_type_object) &&
           json_object_object_length(writer) == 5 &&
           nonempty_string(writer, "boot_id") &&
           nonempty_string(writer, "host_name") &&
           json_object_object_get_ex(writer, "pid", &member) && member != NULL &&
           json_object_is_type(member, json_type_int) && json_object_get_uint64(member) > 0U &&
           json_object_object_get_ex(writer, "process_start_ticks", &member) && member != NULL &&
           json_object_is_type(member, json_type_int) && json_object_get_uint64(member) > 0U &&
           exact_string(writer, "role", "admin-harness");
}

static int command_matches(struct json_object *array, char *const command_argv[]) {
    size_t count = 0U;
    size_t index;
    struct json_object *member;

    while (command_argv[count] != NULL) {
        ++count;
    }
    if (array == NULL || !json_object_is_type(array, json_type_array) ||
        json_object_array_length(array) != count) {
        return 0;
    }
    for (index = 0U; index < count; ++index) {
        member = json_object_array_get_idx(array, index);
        if (member == NULL || !json_object_is_type(member, json_type_string) ||
            strcmp(json_object_get_string(member), command_argv[index]) != 0) {
            return 0;
        }
    }
    return 1;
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
    char base_time[21];
    char timestamp[28];
    struct timespec now;
    struct tm utc;
    const char *type = strcmp(mode, "job") == 0 ? "job-ready" : "step-ready";
    const char *role = strcmp(mode, "job") == 0 ? "batch-gate" : "step-gate";

    if (run_id == NULL || nonce == NULL || identity == NULL || payload == NULL ||
        payload_size == NULL || clock_gettime(CLOCK_REALTIME, &now) != 0 ||
        gmtime_r(&now.tv_sec, &utc) == NULL ||
        strftime(base_time, sizeof(base_time), "%Y-%m-%dT%H:%M:%S", &utc) != 19U ||
        snprintf(timestamp, sizeof(timestamp), "%s.%06ldZ", base_time,
                 now.tv_nsec / 1000L) != 27) {
        return -1;
    }
    root = json_object_new_object();
    writer = json_object_new_object();
    subject = json_object_new_object();
    if (root == NULL || writer == NULL || subject == NULL ||
        add_u64(root, "barrier_timeout_seconds", 120U) != 0 ||
        add_null(root, "collector_binding") != 0 ||
        add_string(root, "created_at_utc", timestamp) != 0 ||
        add_string(root, "nonce", nonce) != 0 ||
        add_string(root, "record_type", type) != 0 ||
        add_string(root, "run_id", run_id) != 0 ||
        add_string(root, "schema_version", schema_version_v01) != 0 ||
        add_string(subject, "boot_id", identity->boot_id) != 0 ||
        add_u64(subject, "cgroup_id", identity->cgroup_id) != 0 ||
        add_string(subject, "cgroup_path", identity->cgroup_path) != 0 ||
        add_string(subject, "cluster_name", identity->cluster_name) != 0 ||
        add_u64(subject, "job_id", identity->job_id) != 0 ||
        add_string(subject, "node_name", identity->host_name) != 0 ||
        add_u64(subject, "pid", (uint64_t)identity->pid) != 0 ||
        add_u64(subject, "process_start_ticks", identity->process_start_ticks) != 0 ||
        (strcmp(mode, "job") == 0
             ? add_null(subject, "step_id")
             : add_string(subject, "step_id", identity->step_id)) != 0 ||
        json_object_object_add(root, "subject", subject) != 0) {
        json_object_put(root);
        json_object_put(writer);
        json_object_put(subject);
        return -1;
    }
    subject = NULL;
    if (add_null(root, "workload_binding") != 0 ||
        add_string(writer, "boot_id", identity->boot_id) != 0 ||
        add_string(writer, "host_name", identity->host_name) != 0 ||
        add_u64(writer, "pid", (uint64_t)identity->pid) != 0 ||
        add_u64(writer, "process_start_ticks", identity->process_start_ticks) != 0 ||
        add_string(writer, "role", role) != 0 ||
        json_object_object_add(root, "writer", writer) != 0) {
        json_object_put(root);
        json_object_put(writer);
        return -1;
    }
    writer = NULL;
    encoded = json_object_to_json_string_ext(
        root,
        JSON_C_TO_STRING_PLAIN | JSON_C_TO_STRING_NOSLASHESCAPE
    );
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
    const struct ambit_gate_identity_v01 *identity,
    const char *sif_sha256,
    char *const command_argv[]
) {
    struct json_tokener *tokener;
    struct json_object *root;
    struct json_object *writer = NULL;
    struct json_object *subject = NULL;
    struct json_object *collector = NULL;
    struct json_object *workload = NULL;
    struct json_object *sensor_bindings = NULL;
    struct json_object *command = NULL;
    enum json_tokener_error error;
    const char *expected_type = strcmp(mode, "job") == 0
        ? "job-release" : "workload-release";
    int is_job = strcmp(mode, "job") == 0;
    int is_v01;
    int is_v02;
    int valid;

    if (payload == NULL || payload_size == 0U || payload_size > 65536U ||
        identity == NULL || command_argv == NULL) {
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
        !json_object_is_type(root, json_type_object)) {
        json_object_put(root);
        return -1;
    }
    is_v01 = exact_string(root, "schema_version", schema_version_v01);
    is_v02 = is_job && exact_string(root, "schema_version", schema_version_v02);
    if ((!is_v01 && !is_v02) ||
        (is_v01 && json_object_object_length(root) != 10) ||
        (is_v02 && json_object_object_length(root) != 11) ||
        !exact_u64(root, "barrier_timeout_seconds", 120U) ||
        !canonical_timestamp(root) ||
        !exact_string(root, "run_id", run_id) ||
        !exact_string(root, "nonce", nonce) ||
        !exact_string(root, "record_type", expected_type) ||
        !json_object_object_get_ex(root, "writer", &writer) || !writer_valid(writer) ||
        !json_object_object_get_ex(root, "subject", &subject) ||
        !identity_matches(subject, mode, identity) ||
        !json_object_object_get_ex(root, "collector_binding", &collector) ||
        !json_object_object_get_ex(root, "workload_binding", &workload) ||
        (is_v02 &&
         !json_object_object_get_ex(root, "sensor_bindings", &sensor_bindings))) {
        json_object_put(root);
        return -1;
    }
    if (is_job) {
        valid = collector != NULL && json_object_is_type(collector, json_type_object) &&
                json_object_object_length(collector) == 2 &&
                digest_string(collector, "durable_context_sha256") &&
                nonempty_string(collector, "sensor_instance_id") && workload == NULL &&
                (is_v01 || sensor_bindings_valid(sensor_bindings, collector));
    } else {
        valid = collector == NULL && workload != NULL &&
                json_object_is_type(workload, json_type_object) &&
                json_object_object_length(workload) == 2 &&
                exact_string(workload, "sif_sha256", sif_sha256) &&
                json_object_object_get_ex(workload, "command_argv", &command) &&
                command_matches(command, command_argv);
    }
    json_object_put(root);
    return valid ? 0 : -1;
}
