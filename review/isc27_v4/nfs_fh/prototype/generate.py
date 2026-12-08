"""Generate isolated prototype sources against the existing filesystem open hook."""
import sys
from pathlib import Path


def replace(text: str, original: str, revised: str) -> str:
    if text.count(original) != 1:
        raise ValueError(f"source anchor drifted: {original!r}")
    return text.replace(original, revised)


def bpf(text: str) -> str:
    text = replace(text, '#include "filesystem_device_identity_v01.h"',
                   '#include "filesystem_device_identity_v01.h"\n#include "handle.h"\n#include "read_handle.bpf.h"')
    text = replace(text, '    ambit_fs_u8 enriched;\n', '    ambit_fs_u8 enriched;\n    struct ambit_nfs_fh_trailer nfs_handle;\n')
    text = replace(text, '    superblock = BPF_CORE_READ(inode, i_sb);\n',
                   '    superblock = BPF_CORE_READ(inode, i_sb);\n    read_nfs_handle(&object.nfs_handle, inode, superblock);\n')
    text = replace(text, '    struct ambit_filesystem_open_record_v01 *output;\n',
                   '    struct ambit_filesystem_open_record_v01 *output;\n    struct ambit_nfs_fh_kernel_record *extended = 0;\n')
    text = replace(text, '    output = bpf_ringbuf_reserve(&ambit_events, sizeof(*output), 0U);\n',
                   '''    if (object != 0 && object->nfs_handle.status != AMBIT_FH_NOT_NFS) {
        extended = bpf_ringbuf_reserve(&ambit_events, sizeof(*extended), 0U);
        output = extended != 0 ? &extended->open : 0;
    } else
        output = bpf_ringbuf_reserve(&ambit_events, sizeof(*output), 0U);
''')
    return replace(text, '        count->ring_events_submitted++;\n',
                   '''        if (extended != 0 && object != 0) {
            __builtin_memcpy(&extended->handle, &object->nfs_handle, sizeof(extended->handle));
            extended->padding = 0;
        }
        count->ring_events_submitted++;
''')


def collector(text: str) -> str:
    text = replace(text, '#include <unistd.h>', '#include <unistd.h>\n#include <stdarg.h>\n#include <bpf/libbpf.h>\n\n#include "handle.h"\n#include "write_handle.h"')
    text = replace(text, 'struct output_state {\n', 'struct output_state {\n    FILE *handle_output;\n')
    text = replace(text, '    const struct ambit_filesystem_open_record_v01 *record = data;\n',
                   '''    const struct ambit_filesystem_open_record_v01 *record = data;
    const struct ambit_nfs_fh_kernel_record *extended = size == sizeof(*extended) ? data : NULL;
    if (extended != NULL)
        size = sizeof(*record);
''')
    text = replace(text, '#ifdef AMBIT_DELIVERY_BATCH_V01\n    return ambit_delivery_append',
                   '''    if (extended != NULL && write_nfs_fh(output->handle_output, extended) != 0) {
        output->write_failures++;
        return -1;
    }
#ifdef AMBIT_DELIVERY_BATCH_V01
    return ambit_delivery_append''')
    text = replace(text, '    memset(&output, 0, sizeof(output));\n',
                   '''    memset(&output, 0, sizeof(output));
    if (getenv("AMBIT_NFS_FH_LIBBPF_DEBUG") != NULL)
        libbpf_set_print(print_relocations);
    output.handle_output = open_handle_output();
    if (output.handle_output == NULL)
        return 74;
''')
    text = replace(text, '    /* Stop can deliver final admitted events while detaching/draining. */',
                   '''    if (fclose(output.handle_output) != 0) {
        output.write_failures++;
        runtime_status = AMBIT_FILESYSTEM_RUNTIME_CALLBACK;
    }
    /* Stop can deliver final admitted events while detaching/draining. */''')
    return text


if __name__ == "__main__":
    root, dst = map(Path, sys.argv[1:])
    for name, transformation in (("filesystem_open_v01.bpf.c", bpf), ("filesystem_collector_v01.c", collector)):
        (dst / name).write_text(transformation((root / name).read_text()))
