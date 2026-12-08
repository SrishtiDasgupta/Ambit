#!/bin/bash
set -euo pipefail
export LC_ALL=C
kernel=$(uname -r)
bpftool="/usr/lib/linux-tools-${kernel%-generic}/bpftool"
if [[ ! -x "$bpftool" ]]; then bpftool=$(command -v bpftool); fi
"$bpftool" btf dump file /sys/kernel/btf/vmlinux format c > vmlinux.h
"$bpftool" btf dump file /sys/kernel/btf/vmlinux format raw |
    awk '/STRUCT .nfs_fh./ {n=3} n>0 {print; n--}' > nfs-fh-layout.txt
"$bpftool" btf dump file /sys/kernel/btf/nfs format raw |
    awk '/STRUCT .nfs_inode./ {n=25} n>0 {print; n--}' > nfs-inode-layout.txt
/usr/bin/python3 -B generate.py sources/filesystem .
clang-14 -O2 -g -target bpf -mcpu=v3 -D__TARGET_ARCH_x86 -DAMBIT_FILESYSTEM_KERNEL_INPUT_PATH_V01 \
    -Wall -Werror -I . -I sources/filesystem -c filesystem_open_v01.bpf.c -o filesystem-prototype.bpf.o
cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic -I sources/filesystem -I . \
    -DAMBIT_FILESYSTEM_ASYNC_OUTPUT_V01 -DAMBIT_DELIVERY_BATCH_V01 \
    filesystem_collector_v01.c sources/filesystem/filesystem_runtime_v01.c \
    sources/filesystem/filesystem_bpf_load_v01.c -o filesystem-prototype -lbpf -l:libcrypto.so.3
cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic sources/isc_perf_workload.c -o workload
cc -std=gnu11 -O2 -Wall -Wextra -Werror -fPIC -shared sources/isc_poll100.c -o poll100.so -ldl -lbpf
sha256sum filesystem-prototype filesystem-prototype.bpf.o workload poll100.so
