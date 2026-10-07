#include "witness_json_v01.h"

#include <json-c/json.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

static const char schema_v01[] =
    "ambit.pilot-apptainer-invocation-barrier/v0.1";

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

static int exact_string(
    struct json_object *object, const char *key, const char *expected
) {
    struct json_object *member = NULL;
    return json_object_object_get_ex(object, key, &member) && member != NULL &&
           json_object_is_type(member, json_type_string) &&
           strcmp(json_object_get_string(member), expected) == 0;
}

static int exact_u64(
    struct json_object *object, const char *key, uint64_t expected
) {
    struct json_object *member = NULL;
    return json_object_object_get_ex(object, key, &member) && member != NULL &&
           json_object_is_type(member, json_type_int) &&
           json_object_get_uint64(member) == expected;
}

static int invocation_identity(struct json_object *object) {
    struct json_object *member = NULL;
    const char prefix[] = "apptainer-invocation-sha256:";
    const char *text;
    size_t index;
    if (!json_object_object_get_ex(object, "invocation_identity", &member) ||
        member == NULL || !json_object_is_type(member, json_type_string)) {
        return 0;
    }
    text = json_object_get_string(member);
    if (strlen(text) != sizeof(prefix) - 1U + 64U ||
        strncmp(text, prefix, sizeof(prefix) - 1U) != 0) {
        return 0;
    }
    for (index = sizeof(prefix) - 1U; text[index] != '\0'; ++index) {
        if (!((text[index] >= '0' && text[index] <= '9') ||
              (text[index] >= 'a' && text[index] <= 'f'))) {
            return 0;
        }
    }
    return 1;
}

int ambit_witness_ready_json_v01(
    const char *run_id,
    const char *nonce,
    uint64_t invocation_ordinal,
    const char *sif_sha256,
    const char *command_argv_sha256,
    char **payload,
    size_t *payload_size
) {
    struct json_object *root;
    const char *encoded;
    if (run_id == NULL || nonce == NULL || invocation_ordinal == 0U ||
        sif_sha256 == NULL || command_argv_sha256 == NULL || payload == NULL ||
        payload_size == NULL) {
        return -1;
    }
    root = json_object_new_object();
    if (root == NULL ||
        add_string(root, "command_argv_sha256", command_argv_sha256) != 0 ||
        add_u64(root, "invocation_ordinal", invocation_ordinal) != 0 ||
        add_string(root, "nonce", nonce) != 0 ||
        add_string(root, "record_type", "invocation-ready") != 0 ||
        add_string(root, "run_id", run_id) != 0 ||
        add_string(root, "schema_version", schema_v01) != 0 ||
        add_string(root, "sif_sha256", sif_sha256) != 0) {
        json_object_put(root);
        return -1;
    }
    encoded = json_object_to_json_string_ext(
        root, JSON_C_TO_STRING_PLAIN | JSON_C_TO_STRING_NOSLASHESCAPE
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

int ambit_witness_validate_release_json_v01(
    const char *payload,
    size_t payload_size,
    const char *run_id,
    const char *nonce,
    uint64_t invocation_ordinal,
    const char *sif_sha256,
    const char *command_argv_sha256
) {
    struct json_tokener *tokener;
    struct json_object *root;
    enum json_tokener_error error;
    int valid;
    if (payload == NULL || payload_size == 0U || payload_size > 65536U ||
        run_id == NULL || nonce == NULL || invocation_ordinal == 0U ||
        sif_sha256 == NULL || command_argv_sha256 == NULL) {
        return -1;
    }
    tokener = json_tokener_new_ex(16);
    if (tokener == NULL) {
        return -1;
    }
    root = json_tokener_parse_ex(tokener, payload, (int)payload_size);
    error = json_tokener_get_error(tokener);
    json_tokener_free(tokener);
    valid = error == json_tokener_success && root != NULL &&
            json_object_is_type(root, json_type_object) &&
            json_object_object_length(root) == 8 &&
            exact_string(root, "command_argv_sha256", command_argv_sha256) &&
            invocation_identity(root) &&
            exact_u64(root, "invocation_ordinal", invocation_ordinal) &&
            exact_string(root, "nonce", nonce) &&
            exact_string(root, "record_type", "invocation-release") &&
            exact_string(root, "run_id", run_id) &&
            exact_string(root, "schema_version", schema_v01) &&
            exact_string(root, "sif_sha256", sif_sha256);
    json_object_put(root);
    return valid ? 0 : -1;
}
