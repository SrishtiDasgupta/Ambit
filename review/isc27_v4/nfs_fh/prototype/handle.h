#ifndef AMBIT_NFS_FH_HANDLE_H
#define AMBIT_NFS_FH_HANDLE_H

#define AMBIT_NFS_SUPER_MAGIC 0x6969U
#define AMBIT_NFS_FH_BYTES 128U
#define AMBIT_NFS_FH_SHA_BYTES 32U

enum ambit_nfs_fh_status {
    AMBIT_FH_NOT_NFS = 0,
    AMBIT_FH_PRESENT = 1,
    AMBIT_FH_BTF_UNAVAILABLE = 2,
    AMBIT_FH_READ_FAILED = 3,
    AMBIT_FH_INVALID_LENGTH = 4,
};

struct ambit_nfs_fh_trailer {
    ambit_fs_u16 status;
    ambit_fs_u16 length;
    ambit_fs_u8 bytes[AMBIT_NFS_FH_BYTES];
};

struct ambit_nfs_fh_kernel_record {
    struct ambit_filesystem_open_record_v01 open;
    struct ambit_nfs_fh_trailer handle;
    ambit_fs_u32 padding;
};

#endif
