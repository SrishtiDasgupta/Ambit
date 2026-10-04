#define _POSIX_C_SOURCE 200809L

#include <errno.h>
#include <fcntl.h>
#include <openssl/evp.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#ifndef O_NOFOLLOW
#define O_NOFOLLOW 0
#endif

enum {
    WORKER_OK = 0,
    WORKER_USAGE = 64,
    WORKER_DATA = 65,
    WORKER_INTERNAL = 70,
    WORKER_CREATE = 73,
    WORKER_IO = 74
};

static const unsigned char expected_input[] = "value\n2\n4\n6\n";

static int fail(int status, const char *message)
{
    (void)fprintf(stderr, "pilot-csv-summary: %s\n", message);
    return status;
}

static int read_input(const char *path, unsigned char output[13])
{
    struct stat metadata;
    size_t offset = 0U;
    int descriptor;

    if (lstat(path, &metadata) != 0 || !S_ISREG(metadata.st_mode)
        || metadata.st_size != 12) {
        return WORKER_DATA;
    }
    descriptor = open(path, O_RDONLY | O_NOFOLLOW);
    if (descriptor < 0) {
        return WORKER_DATA;
    }
    if (fstat(descriptor, &metadata) != 0 || !S_ISREG(metadata.st_mode)
        || metadata.st_size != 12) {
        (void)close(descriptor);
        return WORKER_DATA;
    }
    while (offset < 12U) {
        ssize_t count = read(descriptor, output + offset, 12U - offset);
        if (count <= 0) {
            (void)close(descriptor);
            return WORKER_IO;
        }
        offset += (size_t)count;
    }
    if (close(descriptor) != 0) {
        return WORKER_IO;
    }
    output[12] = '\0';
    return WORKER_OK;
}

static int sha256_hex(
    const unsigned char *input,
    size_t input_size,
    char output[65]
)
{
    unsigned char digest[EVP_MAX_MD_SIZE];
    unsigned int digest_size = 0U;
    unsigned int index;

    if (EVP_Digest(
            input,
            input_size,
            digest,
            &digest_size,
            EVP_sha256(),
            NULL
        ) != 1
        || digest_size != 32U) {
        return WORKER_INTERNAL;
    }
    for (index = 0U; index < digest_size; ++index) {
        (void)snprintf(output + (index * 2U), 3U, "%02x", digest[index]);
    }
    output[64] = '\0';
    return WORKER_OK;
}

static int write_output(const char *path, const char *value, size_t value_size)
{
    size_t offset = 0U;
    int descriptor = open(
        path,
        O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW,
        S_IRUSR | S_IWUSR
    );
    if (descriptor < 0) {
        return WORKER_CREATE;
    }
    while (offset < value_size) {
        ssize_t count = write(descriptor, value + offset, value_size - offset);
        if (count <= 0) {
            (void)close(descriptor);
            (void)unlink(path);
            return WORKER_IO;
        }
        offset += (size_t)count;
    }
    if (fsync(descriptor) != 0 || close(descriptor) != 0) {
        (void)unlink(path);
        return WORKER_IO;
    }
    return WORKER_OK;
}

int main(int argc, char **argv)
{
    unsigned char input[13];
    char digest[65];
    char result[119];
    int first;
    int second;
    int third;
    int consumed = 0;
    int status;
    int result_size;
    int sum;
    double mean;

    if (argc != 3) {
        return fail(WORKER_USAGE, "expected INPUT OUTPUT");
    }
    status = read_input(argv[1], input);
    if (status != WORKER_OK) {
        return fail(status, "input contract mismatch");
    }
    if (memcmp(input, expected_input, 12U) != 0
        || sscanf((const char *)input, "value\n%d\n%d\n%d\n%n",
            &first, &second, &third, &consumed) != 3
        || consumed != 12) {
        return fail(WORKER_DATA, "input contract mismatch");
    }
    status = sha256_hex(input, 12U, digest);
    if (status != WORKER_OK) {
        return fail(status, "digest failure");
    }
    sum = first + second + third;
    mean = (double)sum / 3.0;
    result_size = snprintf(
        result,
        sizeof(result),
        "{\"input_sha256\":\"%s\",\"mean\":%.1f,"
        "\"row_count\":3,\"sum\":%d}\n",
        digest,
        mean,
        sum
    );
    if (result_size != 118) {
        return fail(WORKER_INTERNAL, "result serialization failure");
    }
    status = write_output(argv[2], result, (size_t)result_size);
    if (status == WORKER_CREATE) {
        return fail(status, "cannot create output");
    }
    if (status != WORKER_OK) {
        return fail(status, "output write failure");
    }
    return WORKER_OK;
}
