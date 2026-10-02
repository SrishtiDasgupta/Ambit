#include "json_writer_v01.h"

#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>


void append_bytes(
    struct json_builder *builder,
    const char *bytes,
    size_t count
)
{
    if (count > SIZE_MAX - builder->length) {
        builder->overflow = 1;
        return;
    }
    if (builder->length + count < builder->capacity)
        memcpy(builder->output + builder->length, bytes, count);
    builder->length += count;
}


void append_literal(struct json_builder *builder, const char *literal)
{
    append_bytes(builder, literal, strlen(literal));
}


void append_u64(struct json_builder *builder, ambit_u64 value)
{
    char number[32];
    int length = snprintf(number, sizeof(number), "%" PRIu64, (uint64_t)value);

    if (length < 0 || (size_t)length >= sizeof(number)) {
        builder->overflow = 1;
        return;
    }
    append_bytes(builder, number, (size_t)length);
}


void append_i32(struct json_builder *builder, ambit_i32 value)
{
    char number[16];
    int length = snprintf(number, sizeof(number), "%" PRId32, (int32_t)value);

    if (length < 0 || (size_t)length >= sizeof(number)) {
        builder->overflow = 1;
        return;
    }
    append_bytes(builder, number, (size_t)length);
}


void append_json_string(struct json_builder *builder, const char *value)
{
    static const char hex[] = "0123456789abcdef";
    const unsigned char *cursor = (const unsigned char *)value;

    append_literal(builder, "\"");
    while (*cursor != 0U) {
        unsigned char byte = *cursor++;
        char escaped[6];

        switch (byte) {
        case '"': append_literal(builder, "\\\""); break;
        case '\\': append_literal(builder, "\\\\"); break;
        case '\b': append_literal(builder, "\\b"); break;
        case '\f': append_literal(builder, "\\f"); break;
        case '\n': append_literal(builder, "\\n"); break;
        case '\r': append_literal(builder, "\\r"); break;
        case '\t': append_literal(builder, "\\t"); break;
        default:
            if (byte < 0x20U) {
                escaped[0] = '\\';
                escaped[1] = 'u';
                escaped[2] = '0';
                escaped[3] = '0';
                escaped[4] = hex[(byte >> 4U) & 0x0fU];
                escaped[5] = hex[byte & 0x0fU];
                append_bytes(builder, escaped, sizeof(escaped));
            } else {
                append_bytes(builder, (const char *)&byte, 1U);
            }
            break;
        }
    }
    append_literal(builder, "\"");
}


void append_base64_byte_object(
    struct json_builder *builder,
    const ambit_u8 *bytes,
    size_t count
)
{
    static const char alphabet[] =
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    size_t index;

    append_literal(builder, "{\"data\":\"");
    for (index = 0U; index + 3U <= count; index += 3U) {
        ambit_u32 triple = ((ambit_u32)bytes[index] << 16U)
            | ((ambit_u32)bytes[index + 1U] << 8U)
            | (ambit_u32)bytes[index + 2U];
        char encoded[4] = {
            alphabet[(triple >> 18U) & 0x3fU],
            alphabet[(triple >> 12U) & 0x3fU],
            alphabet[(triple >> 6U) & 0x3fU],
            alphabet[triple & 0x3fU]
        };
        append_bytes(builder, encoded, sizeof(encoded));
    }
    if (index < count) {
        ambit_u32 triple = (ambit_u32)bytes[index] << 16U;
        size_t remaining = count - index;
        char encoded[4];

        if (remaining == 2U)
            triple |= (ambit_u32)bytes[index + 1U] << 8U;
        encoded[0] = alphabet[(triple >> 18U) & 0x3fU];
        encoded[1] = alphabet[(triple >> 12U) & 0x3fU];
        encoded[2] = remaining == 2U
            ? alphabet[(triple >> 6U) & 0x3fU]
            : '=';
        encoded[3] = '=';
        append_bytes(builder, encoded, sizeof(encoded));
    }
    append_literal(builder, "\",\"encoding\":\"base64\"}");
}
