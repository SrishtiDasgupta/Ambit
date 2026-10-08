#include "vmlinux.h"

#include <bpf/bpf_helpers.h>
#include <bpf/bpf_tracing.h>


SEC("tracepoint/syscalls/sys_enter_openat")
int ambit_probe_trace_enter_openat(void *context)
{
    (void)context;
    return 0;
}


SEC("tracepoint/syscalls/sys_exit_openat")
int ambit_probe_trace_exit_openat(void *context)
{
    (void)context;
    return 0;
}


SEC("fentry/security_file_open")
int BPF_PROG(ambit_probe_fentry_file_open_dpath, struct file *file)
{
    char path[128] = {};

    (void)bpf_d_path(&file->f_path, path, sizeof(path));
    return 0;
}


SEC("kprobe/security_file_open")
int BPF_KPROBE(ambit_probe_kprobe_file_open_dpath, struct file *file)
{
    char path[128] = {};

    (void)bpf_d_path(&file->f_path, path, sizeof(path));
    return 0;
}


SEC("lsm/file_open")
int BPF_PROG(
    ambit_probe_lsm_file_open_dpath,
    struct file *file,
    const struct cred *credentials
)
{
    char path[128] = {};

    (void)credentials;
    (void)bpf_d_path(&file->f_path, path, sizeof(path));
    return 0;
}


SEC("fentry/vfs_read")
int BPF_PROG(ambit_probe_fentry_vfs_read_dpath, struct file *file)
{
    char path[128] = {};

    (void)bpf_d_path(&file->f_path, path, sizeof(path));
    return 0;
}


SEC("fentry/vfs_write")
int BPF_PROG(ambit_probe_fentry_vfs_write_dpath, struct file *file)
{
    char path[128] = {};

    (void)bpf_d_path(&file->f_path, path, sizeof(path));
    return 0;
}


char LICENSE[] SEC("license") = "GPL";
