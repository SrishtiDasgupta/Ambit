/* Type flavors let CO-RE match the split nfs module BTF rather than vmlinux.h. */
struct nfs_fh___ambit {
    unsigned short size;
    unsigned char data[AMBIT_NFS_FH_BYTES];
} __attribute__((preserve_access_index));

struct nfs_inode___ambit {
    struct nfs_fh___ambit fh;
    struct inode vfs_inode;
} __attribute__((preserve_access_index));

static __always_inline void read_nfs_handle(
    struct ambit_nfs_fh_trailer *out, struct inode *inode, struct super_block *sb)
{
    struct nfs_inode___ambit *nfs = 0;
    ambit_fs_u16 length = 0U;

    if (BPF_CORE_READ(sb, s_magic) != AMBIT_NFS_SUPER_MAGIC)
        return;
    out->status = AMBIT_FH_BTF_UNAVAILABLE;
    if (!bpf_core_field_exists(nfs->vfs_inode) || !bpf_core_field_exists(nfs->fh)
        || !bpf_core_field_exists(nfs->fh.size) || !bpf_core_field_exists(nfs->fh.data))
        return;
    nfs = (void *)((char *)inode -
        __builtin_preserve_field_info(nfs->vfs_inode, BPF_FIELD_BYTE_OFFSET));
    out->status = AMBIT_FH_READ_FAILED;
    if (bpf_core_read(&length, sizeof(length), &nfs->fh.size) != 0)
        return;
    if (length == 0 || length > AMBIT_NFS_FH_BYTES
        || length > bpf_core_field_size(nfs->fh.data)) {
        out->status = AMBIT_FH_INVALID_LENGTH;
        return;
    }
    if (bpf_core_read(out->bytes, length, &nfs->fh.data) != 0)
        return;
    out->length = length;
    out->status = AMBIT_FH_PRESENT;
}
