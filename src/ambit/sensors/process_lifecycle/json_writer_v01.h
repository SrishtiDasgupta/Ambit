#ifndef AMBIT_PROCESS_LIFECYCLE_JSON_WRITER_V01_H
#define AMBIT_PROCESS_LIFECYCLE_JSON_WRITER_V01_H

#include <stddef.h>

#include "abi_v01.h"

struct json_builder {
    char *output;
    size_t capacity;
    size_t length;
    int overflow;
};

void append_bytes(
    struct json_builder *builder,
    const char *bytes,
    size_t count
);
void append_literal(struct json_builder *builder, const char *literal);
void append_u64(struct json_builder *builder, ambit_u64 value);
void append_i32(struct json_builder *builder, ambit_i32 value);
void append_json_string(struct json_builder *builder, const char *value);
void append_base64_byte_object(
    struct json_builder *builder,
    const ambit_u8 *bytes,
    size_t count
);

#endif /* AMBIT_PROCESS_LIFECYCLE_JSON_WRITER_V01_H */
