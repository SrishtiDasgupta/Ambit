/* Exercise the producer's actual initializer and exact receive span arithmetic. */
#include <stddef.h>
#include <limits.h>
#include <string.h>
#include "message_boundary.h"

_Static_assert(offsetof(struct ambit_slurm_message_prefix, data_pointer) == 0xc0, "Slurm data offset");
_Static_assert(offsetof(struct ambit_slurm_message_prefix, message_type) == 0xe0, "Slurm type offset");
_Static_assert(offsetof(struct ambit_slurm_message_prefix, protocol_version) == 0xe2, "Slurm protocol offset");
_Static_assert(offsetof(struct ambit_slurm_kill_prefix, signal) == 8, "Slurm signal offset");
_Static_assert(offsetof(struct ambit_slurm_kill_prefix, sibling_pointer) == 16, "Slurm sibling offset");
_Static_assert(offsetof(struct ambit_slurm_kill_prefix, sluid) == 24, "Slurm step SLUID offset");
_Static_assert(offsetof(struct ambit_slurm_kill_prefix, job_id) == 32, "Slurm step job offset");
_Static_assert(offsetof(struct ambit_slurm_kill_prefix, step_id) == 40, "Slurm step offset");
_Static_assert(offsetof(struct ambit_slurm_kill_prefix, het_component) == 36, "Slurm component offset");

int main(void)
{
    /* Every accepted length must be covered exactly, with no read past its end. */
    for (unsigned long long total = 1; total <= AMBIT_FRAME_MAX; total++) {
        unsigned long long sum = 0;
        for (unsigned int part = 0; part < 3; part++) {
            unsigned long long size = ambit_boundary_chunk_length(total, part);
            if (size > AMBIT_FRAME_PART) return 5;
            if (size && part * AMBIT_FRAME_PART + size > total) return 6;
            sum += size;
        }
        if (sum != total) return 7;
    }
    if (ambit_boundary_chunk_length(0, 0) ||
        ambit_boundary_chunk_length(AMBIT_FRAME_MAX + 1ULL, 0) ||
        ambit_boundary_chunk_length(ULLONG_MAX, 0) ||
        ambit_boundary_chunk_length(AMBIT_FRAME_MAX, 3)) return 8;
    struct guarded {
        unsigned char before[16];
        struct ambit_boundary_event event;
        unsigned char after[16];
    } storage;
    memset(&storage, 0xa5, sizeof(storage));
    ambit_boundary_event_clear(&storage.event);
    const unsigned char *bytes = (const unsigned char *)&storage.event;
    for (size_t i = 0; i < sizeof(storage.event); i++)
        if (bytes[i] != 0) return 1;
    for (size_t i = 0; i < sizeof(storage.before); i++)
        if (storage.before[i] != 0xa5 || storage.after[i] != 0xa5) return 2;
    /* Short/failed reads must leave unused payload and metadata initialized. */
    storage.event.data[0][0] = 'x';
    storage.event.lengths[0] = 1;
    storage.event.error = 5;
    for (size_t i = 1; i < AMBIT_FRAME_PART; i++)
        if (storage.event.data[0][i] != 0) return 3;
    ambit_boundary_event_clear(&storage.event);
    for (size_t i = 0; i < sizeof(storage.event); i++)
        if (bytes[i] != 0) return 4;
    /* The supported return-code body is network byte order, not host order. */
    storage.event.data[2][0] = 0x12;
    storage.event.data[2][1] = 0x34;
    storage.event.data[2][2] = 0x56;
    storage.event.data[2][3] = 0x78;
    if (ambit_boundary_wire_code(&storage.event) != 0x12345678U) return 9;
    if (ambit_boundary_wire_u32(storage.event.data[2]) != 0x12345678U) return 10;
    ambit_boundary_event_clear(&storage.event);
    storage.event.direction = 1;
    storage.event.service_call_id = 1;
    storage.event.response_type = 2004;
    storage.event.lengths[0] = 10;
    storage.event.lengths[2] = 4096;
    storage.event.data[0][0] = 43; /* protocol 11008 */
    storage.event.data[0][4] = 7;
    storage.event.data[0][5] = 212; /* RESPONSE_JOB_INFO 2004 */
    storage.event.data[0][8] = 16; /* body length 4096 */
    if (!ambit_boundary_wire_data_response(&storage.event)) return 11;
    storage.event.lengths[2]--;
    if (ambit_boundary_wire_data_response(&storage.event)) return 12;
    storage.event.lengths[2]++;
    storage.event.response_type = 2050;
    if (ambit_boundary_wire_data_response(&storage.event)) return 13;
    storage.event.data[0][4] = 8;
    storage.event.data[0][5] = 2; /* RESPONSE_FED_INFO 2050 */
    if (!ambit_boundary_wire_data_response(&storage.event)) return 14;
    storage.event.error = 1;
    if (ambit_boundary_wire_data_response(&storage.event)) return 15;
    storage.event.error = 0;
    storage.event.direction = 2;
    if (ambit_boundary_wire_data_response(&storage.event)) return 16;
    return 0;
}
