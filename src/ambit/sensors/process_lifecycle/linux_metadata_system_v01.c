#define _GNU_SOURCE

#include "linux_metadata_system_v01.h"

#include <string.h>

#ifndef __linux__

enum ambit_process_linux_system_status_v01
ambit_process_linux_system_operations_v01(
    struct ambit_process_linux_metadata_ops_v01 *operations
)
{
    if (operations == NULL)
        return AMBIT_PROCESS_LINUX_SYSTEM_NULL_ARGUMENT;
    memset(operations, 0, sizeof(*operations));
    return AMBIT_PROCESS_LINUX_SYSTEM_UNSUPPORTED;
}

#else

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/magic.h>
#include <openssl/evp.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/random.h>
#include <sys/statfs.h>
#include <sys/types.h>
#include <sys/utsname.h>
#include <time.h>
#include <unistd.h>

#define AMBIT_PROCESS_CGROUP_HANDLE_BYTES 8U
#define AMBIT_PROCESS_SHA256_BYTES 32U


static int system_hostname(void *opaque, char *output, size_t capacity)
{
    (void)opaque;
    if (output == NULL || capacity == 0U)
        return -1;
    memset(output, 0, capacity);
    if (gethostname(output, capacity) != 0)
        return -1;
    output[capacity - 1U] = '\0';
    return output[0] == '\0' ? -1 : 0;
}


static int system_read_text(
    void *opaque, const char *path, char *output, size_t capacity
)
{
    size_t used = 0U;
    ssize_t count;
    char extra;
    int descriptor;
    int result = -1;

    (void)opaque;
    if (path == NULL || output == NULL || capacity < 2U)
        return -1;
    memset(output, 0, capacity);
    descriptor = open(path, O_RDONLY | O_CLOEXEC);
    if (descriptor < 0)
        return -1;
    while (used < capacity - 1U) {
        count = read(descriptor, output + used, capacity - 1U - used);
        if (count > 0) {
            used += (size_t)count;
            continue;
        }
        if (count == 0) {
            result = used == 0U ? -1 : 0;
            goto done;
        }
        if (errno != EINTR)
            goto done;
    }
    do {
        count = read(descriptor, &extra, 1U);
    } while (count < 0 && errno == EINTR);
    if (count == 0)
        result = 0;

done:
    if (close(descriptor) != 0)
        result = -1;
    return result;
}


static int system_kernel_release(
    void *opaque, char *output, size_t capacity
)
{
    struct utsname identity;
    size_t length;

    (void)opaque;
    if (output == NULL || capacity == 0U || uname(&identity) != 0)
        return -1;
    length = strlen(identity.release);
    if (length == 0U || length >= capacity)
        return -1;
    memcpy(output, identity.release, length + 1U);
    return 0;
}


static int system_sha256_file(
    void *opaque,
    const char *path,
    char output[AMBIT_PROCESS_SHA256_CAPACITY]
)
{
    static const char hexadecimal[] = "0123456789abcdef";
    unsigned char buffer[16384];
    unsigned char digest[EVP_MAX_MD_SIZE];
    unsigned int digest_length = 0U;
    EVP_MD_CTX *context = NULL;
    ssize_t count;
    size_t index;
    int descriptor = -1;
    int result = -1;

    (void)opaque;
    if (path == NULL || output == NULL)
        return -1;
    descriptor = open(path, O_RDONLY | O_CLOEXEC);
    if (descriptor < 0)
        return -1;
    context = EVP_MD_CTX_new();
    if (context == NULL || EVP_DigestInit_ex(context, EVP_sha256(), NULL) != 1)
        goto done;
    for (;;) {
        count = read(descriptor, buffer, sizeof(buffer));
        if (count > 0) {
            if (EVP_DigestUpdate(context, buffer, (size_t)count) != 1)
                goto done;
            continue;
        }
        if (count == 0)
            break;
        if (errno != EINTR)
            goto done;
    }
    if (
        EVP_DigestFinal_ex(context, digest, &digest_length) != 1
        || digest_length != AMBIT_PROCESS_SHA256_BYTES
    )
        goto done;
    for (index = 0U; index < digest_length; ++index) {
        output[index * 2U] = hexadecimal[digest[index] >> 4U];
        output[index * 2U + 1U] = hexadecimal[digest[index] & 0x0fU];
    }
    output[digest_length * 2U] = '\0';
    result = 0;

done:
    EVP_MD_CTX_free(context);
    if (close(descriptor) != 0)
        result = -1;
    return result;
}


static int system_clock_sample(
    void *opaque,
    enum ambit_process_linux_clock_v01 clock,
    ambit_u64 *seconds,
    ambit_u32 *nanoseconds
)
{
    struct timespec sample;
    clockid_t clock_id;

    (void)opaque;
    if (seconds == NULL || nanoseconds == NULL)
        return -1;
    if (clock == AMBIT_PROCESS_LINUX_CLOCK_BOOTTIME)
        clock_id = CLOCK_BOOTTIME;
    else if (clock == AMBIT_PROCESS_LINUX_CLOCK_REALTIME)
        clock_id = CLOCK_REALTIME;
    else
        return -1;
    if (
        clock_gettime(clock_id, &sample) != 0
        || sample.tv_sec < 0
        || sample.tv_nsec < 0
        || sample.tv_nsec >= 1000000000L
    )
        return -1;
    *seconds = (ambit_u64)sample.tv_sec;
    *nanoseconds = (ambit_u32)sample.tv_nsec;
    return 0;
}


static int system_random_bytes(
    void *opaque, ambit_u8 *output, size_t length
)
{
    size_t used = 0U;
    ssize_t count;

    (void)opaque;
    if (output == NULL || length == 0U)
        return -1;
    while (used < length) {
        count = getrandom(output + used, length - used, 0U);
        if (count > 0) {
            used += (size_t)count;
            continue;
        }
        if (count < 0 && errno == EINTR)
            continue;
        return -1;
    }
    return 0;
}


static int system_process_identity(
    void *opaque, ambit_u32 *pid, ambit_u32 *euid
)
{
    pid_t process_id;
    uid_t effective_user_id;

    (void)opaque;
    if (pid == NULL || euid == NULL)
        return -1;
    process_id = getpid();
    effective_user_id = geteuid();
    if (
        process_id <= 0
        || (uintmax_t)process_id > UINT32_MAX
    )
        return -1;
    *pid = (ambit_u32)process_id;
    *euid = (ambit_u32)effective_user_id;
    if ((uid_t)*euid != effective_user_id)
        return -1;
    return 0;
}


static int system_cgroup_id(
    void *opaque, const char *path, ambit_u64 *result
)
{
    struct file_handle *handle;
    struct statfs filesystem;
    int mount_id = 0;
    int status;

    (void)opaque;
    if (path == NULL || result == NULL || statfs(path, &filesystem) != 0)
        return -1;
    if ((unsigned long)filesystem.f_type != (unsigned long)CGROUP2_SUPER_MAGIC)
        return -1;
    handle = calloc(
        1U, sizeof(*handle) + AMBIT_PROCESS_CGROUP_HANDLE_BYTES
    );
    if (handle == NULL)
        return -1;
    handle->handle_bytes = AMBIT_PROCESS_CGROUP_HANDLE_BYTES;
    status = name_to_handle_at(AT_FDCWD, path, handle, &mount_id, 0);
    if (
        status != 0
        || handle->handle_bytes != AMBIT_PROCESS_CGROUP_HANDLE_BYTES
    ) {
        free(handle);
        return -1;
    }
    memcpy(result, handle->f_handle, sizeof(*result));
    free(handle);
    return *result == 0U ? -1 : 0;
}


enum ambit_process_linux_system_status_v01
ambit_process_linux_system_operations_v01(
    struct ambit_process_linux_metadata_ops_v01 *operations
)
{
    if (operations == NULL)
        return AMBIT_PROCESS_LINUX_SYSTEM_NULL_ARGUMENT;
    memset(operations, 0, sizeof(*operations));
    operations->hostname = system_hostname;
    operations->read_text = system_read_text;
    operations->kernel_release = system_kernel_release;
    operations->sha256_file = system_sha256_file;
    operations->clock_sample = system_clock_sample;
    operations->random_bytes = system_random_bytes;
    operations->process_identity = system_process_identity;
    operations->cgroup_id = system_cgroup_id;
    return AMBIT_PROCESS_LINUX_SYSTEM_OK;
}

#endif /* __linux__ */
