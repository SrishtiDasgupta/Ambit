/* Exercise the producer's actual initializer, including padding and bounds. */
#include <stddef.h>
#include <string.h>
#include "message_boundary.h"

int main(void)
{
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
    return 0;
}
