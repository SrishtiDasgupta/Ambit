/* Ubuntu's installed libcrypto.so.3 exports the OpenSSL SHA256 API. */
extern unsigned char *SHA256(const unsigned char *, size_t, unsigned char *);

static int print_relocations(enum libbpf_print_level level, const char *format, va_list args)
{
    (void)level;
    return vfprintf(stderr, format, args);
}

struct ambit_nfs_fh_sidecar {
    ambit_fs_u64 entry_boot_ns;
    ambit_fs_u64 device_major;
    ambit_fs_u64 device_minor;
    ambit_fs_u64 inode;
    ambit_fs_u64 mount_namespace_inode;
    ambit_fs_u32 mount_id;
    ambit_fs_u32 pid;
    ambit_fs_u16 status;
    ambit_fs_u16 length;
    ambit_fs_u8 sha256[AMBIT_NFS_FH_SHA_BYTES];
#ifdef AMBIT_NFS_FH_DEBUG
    ambit_fs_u8 raw[AMBIT_NFS_FH_BYTES];
#endif
};

static int write_nfs_fh(FILE *stream, const struct ambit_nfs_fh_kernel_record *event)
{
    const struct ambit_nfs_fh_trailer *handle = &event->handle;
    struct ambit_nfs_fh_sidecar row = {0};

    if (!stream || handle->status < AMBIT_FH_PRESENT
        || handle->status > AMBIT_FH_INVALID_LENGTH)
        return -1;
    row.entry_boot_ns = event->open.entry_boot_ns;
    row.device_major = event->open.device_major;
    row.device_minor = event->open.device_minor;
    row.inode = event->open.inode;
    row.mount_namespace_inode = event->open.mount_namespace_inode;
    row.mount_id = event->open.mount_id;
    row.pid = event->open.pid;
    row.status = handle->status;
    row.length = handle->length;
    if (handle->status == AMBIT_FH_PRESENT) {
        if (handle->length == 0 || handle->length > sizeof(handle->bytes)
            || SHA256(handle->bytes, handle->length, row.sha256) == NULL)
            return -1;
#ifdef AMBIT_NFS_FH_DEBUG
        memcpy(row.raw, handle->bytes, handle->length);
#endif
    } else if (handle->length != 0) {
        return -1;
    }
    return fwrite(&row, sizeof(row), 1U, stream) == 1U ? 0 : -1;
}

static FILE *open_handle_output(void)
{
    const char *path = getenv("AMBIT_NFS_FH_OUTPUT");
    int descriptor;
    FILE *stream;
    if (path == NULL || path[0] != '/')
        return NULL;
    descriptor = open(path, O_WRONLY | O_CLOEXEC | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
    if (descriptor < 0)
        return NULL;
    stream = fdopen(descriptor, "wb");
    if (stream == NULL)
        close(descriptor);
    return stream;
}
