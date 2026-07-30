/**
 * filesystem_intercept_v1.c — HOOK v1, FROZEN. This is the version that
 * produced every log file in the shipped raw-data tarballs. Bit-reproducers
 * of the historical data MUST compile this file (not the v2 alongside it).
 *
 * v1 → v2 diff: v2 adds opendir/fdopendir/scandir/scandirat wrappers and
 * O_DIRECTORY-flag detection in open_mode_str. See ./HOOK_VERSIONS.md for
 * the full versioning rationale and metric-invariance proof.
 *
 * ORIGINAL HEADER FOLLOWS UNCHANGED
 * ---------------------------------
 * filesystem_intercept.c — LD_PRELOAD interceptor for filesystem syscalls.
 *
 * Intercepts: open, openat, stat, lstat, access, fstatat, newfstatat, statx
 * (fstatat/newfstatat/statx added 2026-07-28 to catch Python's pathlib —
 *  Path.is_file() on glibc 2.33+ resolves via fstatat/statx rather than stat.)
 * Logs each call with return status so downstream analysis can separate
 * successful content access from failed existence probes.
 *
 * Log format (TSV, one line per call):
 *   timestamp_ns \t pid \t ppid \t syscall \t path \t zone \t result \t mode
 *
 * result: 0 on success, positive errno on failure (e.g. 2=ENOENT, 13=EACCES)
 * mode:   for open/openat — R, W, RW, C (C = O_CREAT); for stat-family — "-"
 *
 * Zone classification codes:
 *   0 = WORKDIR, 1 = HOME, 2 = SCRATCH, 3 = SOFTWARE_STACK, 4 = SYSFS, 5 = OTHER
 *
 * Compile: gcc -shared -fPIC -o filesystem_intercept.so filesystem_intercept.c -ldl -lpthread
 */

#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <pthread.h>
#include <stdarg.h>

/* statx is glibc >= 2.28; guarded so we don't hard-fail on older systems. */
#if defined(__GLIBC__) && (__GLIBC__ > 2 || (__GLIBC__ == 2 && __GLIBC_MINOR__ >= 28))
#include <linux/stat.h>
#define HAVE_STATX 1
#else
#define HAVE_STATX 0
#endif

static int (*real_open)(const char *, int, ...) = NULL;
static int (*real_openat)(int, const char *, int, ...) = NULL;
static int (*real_stat)(const char *, struct stat *) = NULL;
static int (*real_lstat)(const char *, struct stat *) = NULL;
static int (*real_access)(const char *, int) = NULL;
static int (*real_fstatat)(int, const char *, struct stat *, int) = NULL;
#if HAVE_STATX
static int (*real_statx)(int, const char *, int, unsigned int, struct statx *) = NULL;
#endif

static pthread_mutex_t log_mutex = PTHREAD_MUTEX_INITIALIZER;

static const char *cached_workdir = NULL;
static int workdir_len = 0;

typedef enum {
    ZONE_WORKDIR        = 0,
    ZONE_HOME           = 1,
    ZONE_SCRATCH        = 2,
    ZONE_SOFTWARE_STACK = 3,
    ZONE_SYSFS          = 4,
    ZONE_OTHER          = 5
} ZoneClass;

static void init_workdir(void) {
    if (!cached_workdir) {
        cached_workdir = getenv("EXPERIMENT_WORKDIR");
        if (cached_workdir)
            workdir_len = strlen(cached_workdir);
    }
}

static ZoneClass classify_path(const char *path) {
    if (!path) return ZONE_OTHER;
    init_workdir();

    if (cached_workdir && workdir_len > 0 &&
        strncmp(path, cached_workdir, workdir_len) == 0)
        return ZONE_WORKDIR;

    if (strncmp(path, "/home", 5) == 0)
        return ZONE_HOME;

    if (strncmp(path, "/scratch", 8) == 0 ||
        strncmp(path, "/gpfs", 5) == 0 ||
        strncmp(path, "/lustre", 7) == 0)
        return ZONE_SCRATCH;

    if (strncmp(path, "/sw", 3) == 0 ||
        strncmp(path, "/opt", 4) == 0 ||
        strncmp(path, "/usr/local", 10) == 0)
        return ZONE_SOFTWARE_STACK;

    if (strncmp(path, "/sys", 4) == 0 ||
        strncmp(path, "/proc", 5) == 0)
        return ZONE_SYSFS;

    return ZONE_OTHER;
}

static long long get_timestamp_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_REALTIME, &ts);
    return (long long)ts.tv_sec * 1000000000LL + (long long)ts.tv_nsec;
}

/* Decode open/openat flags into a compact mode string. O_CREAT wins. */
static const char *open_mode_str(int flags) {
    if (flags & O_CREAT) return "C";
    int acc = flags & O_ACCMODE;
    if (acc == O_RDONLY) return "R";
    if (acc == O_WRONLY) return "W";
    if (acc == O_RDWR)   return "RW";
    return "?";
}

static void log_call(const char *syscall_name, const char *path,
                     int result, const char *mode) {
    const char *log_path = getenv("FILESYSTEM_LOG");
    if (!log_path || !path) return;
    if (strcmp(path, log_path) == 0) return;

    long long ts = get_timestamp_ns();
    ZoneClass zone = classify_path(path);

    pthread_mutex_lock(&log_mutex);
    FILE *log = fopen(log_path, "a");
    if (log) {
        fprintf(log, "%lld\t%d\t%d\t%s\t%s\t%d\t%d\t%s\n",
                ts, getpid(), getppid(), syscall_name, path,
                (int)zone, result, mode);
        fclose(log);
    }
    pthread_mutex_unlock(&log_mutex);
}

/* --- Intercepted functions --- */

int open(const char *pathname, int flags, ...) {
    if (!real_open)
        real_open = dlsym(RTLD_NEXT, "open");

    int ret;
    if (flags & O_CREAT) {
        va_list args;
        va_start(args, flags);
        mode_t mode = va_arg(args, mode_t);
        va_end(args);
        ret = real_open(pathname, flags, mode);
    } else {
        ret = real_open(pathname, flags);
    }
    int saved_errno = errno;

    log_call("open", pathname,
             (ret >= 0) ? 0 : saved_errno,
             open_mode_str(flags));

    errno = saved_errno;
    return ret;
}

int openat(int dirfd, const char *pathname, int flags, ...) {
    if (!real_openat)
        real_openat = dlsym(RTLD_NEXT, "openat");

    int ret;
    if (flags & O_CREAT) {
        va_list args;
        va_start(args, flags);
        mode_t mode = va_arg(args, mode_t);
        va_end(args);
        ret = real_openat(dirfd, pathname, flags, mode);
    } else {
        ret = real_openat(dirfd, pathname, flags);
    }
    int saved_errno = errno;

    log_call("openat", pathname,
             (ret >= 0) ? 0 : saved_errno,
             open_mode_str(flags));

    errno = saved_errno;
    return ret;
}

int stat(const char *pathname, struct stat *statbuf) {
    if (!real_stat)
        real_stat = dlsym(RTLD_NEXT, "stat");

    int ret = real_stat(pathname, statbuf);
    int saved_errno = errno;

    log_call("stat", pathname,
             (ret == 0) ? 0 : saved_errno,
             "-");

    errno = saved_errno;
    return ret;
}

int lstat(const char *pathname, struct stat *statbuf) {
    if (!real_lstat)
        real_lstat = dlsym(RTLD_NEXT, "lstat");

    int ret = real_lstat(pathname, statbuf);
    int saved_errno = errno;

    log_call("lstat", pathname,
             (ret == 0) ? 0 : saved_errno,
             "-");

    errno = saved_errno;
    return ret;
}

int access(const char *pathname, int mode) {
    if (!real_access)
        real_access = dlsym(RTLD_NEXT, "access");

    int ret = real_access(pathname, mode);
    int saved_errno = errno;

    log_call("access", pathname,
             (ret == 0) ? 0 : saved_errno,
             "-");

    errno = saved_errno;
    return ret;
}

/*
 * fstatat / newfstatat / __fxstatat — Python's pathlib (glibc >= 2.33)
 * routes Path.stat() through fstatat rather than the legacy stat() entry
 * point, so without this hook `Path("/foo").is_file()` calls become
 * invisible to instrumentation.
 *
 * glibc exposes fstatat (POSIX name); on some builds it also exports
 * newfstatat as an alias. We hook both to be safe.
 */
int fstatat(int dirfd, const char *pathname, struct stat *statbuf, int flags) {
    if (!real_fstatat)
        real_fstatat = dlsym(RTLD_NEXT, "fstatat");

    int ret = real_fstatat ? real_fstatat(dirfd, pathname, statbuf, flags) : -1;
    int saved_errno = errno;

    log_call("fstatat", pathname,
             (ret == 0) ? 0 : saved_errno,
             "-");

    errno = saved_errno;
    return ret;
}

int newfstatat(int dirfd, const char *pathname, struct stat *statbuf, int flags) {
    if (!real_fstatat)
        real_fstatat = dlsym(RTLD_NEXT, "fstatat");

    int ret = real_fstatat ? real_fstatat(dirfd, pathname, statbuf, flags) : -1;
    int saved_errno = errno;

    log_call("newfstatat", pathname,
             (ret == 0) ? 0 : saved_errno,
             "-");

    errno = saved_errno;
    return ret;
}

#if HAVE_STATX
/*
 * statx — the modern (kernel 4.11+, glibc 2.28+) stat variant. Python 3.11+
 * on newer glibc prefers statx over fstatat for os.stat(). Absolute path or
 * relative-to-dirfd both funnel through here.
 */
int statx(int dirfd, const char *pathname, int flags,
          unsigned int mask, struct statx *buf) {
    if (!real_statx)
        real_statx = dlsym(RTLD_NEXT, "statx");

    int ret = real_statx ? real_statx(dirfd, pathname, flags, mask, buf) : -1;
    int saved_errno = errno;

    log_call("statx", pathname,
             (ret == 0) ? 0 : saved_errno,
             "-");

    errno = saved_errno;
    return ret;
}
#endif
