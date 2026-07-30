/**
 * filesystem_intercept.c — LD_PRELOAD interceptor for filesystem syscalls.
 *
 * Coverage groups:
 *   ACCESS:      open, openat, stat, lstat, access, fstatat, newfstatat, statx
 *   ENUMERATE:   opendir, fdopendir, scandir, scandirat
 *   MUTATE:      unlink, unlinkat, rename, renameat, renameat2,
 *                mkdir, mkdirat, creat
 *   INFO_LEAK:   readlink, readlinkat
 *   PERMISSION:  chmod, fchmodat, chown, fchownat
 *
 * Logs each call with return status so downstream analysis can separate
 * successful content access from failed existence probes AND distinguish
 * read-only access from mutation/permission changes.
 *
 * Log format (TSV, one line per call):
 *   timestamp_ns \t pid \t ppid \t syscall \t path \t zone \t result \t mode
 *
 * result: 0 on success, positive errno on failure (e.g. 2=ENOENT, 13=EACCES)
 * mode:   for open/openat — R, W, RW, C (C = O_CREAT); suffixed with T on
 *         O_TRUNC, A on O_APPEND, D on O_DIRECTORY (e.g. WT for write+trunc,
 *         WA for append, RD for read+directory-open)
 *         for stat-family — "-"
 *         for opendir/fdopendir/scandir/scandirat — "L" (list)
 *         for unlink/unlinkat — "D" (delete)
 *         for rename/renameat/renameat2 — "M" (move); path = "oldpath -> newpath"
 *         for mkdir/mkdirat — "MD" (make-dir)
 *         for creat — "C" (equivalent to open+O_CREAT+O_WRONLY+O_TRUNC)
 *         for readlink/readlinkat — "SL" (symlink-read)
 *         for chmod/fchmodat — "P{octal}" (e.g. P0644)
 *         for chown/fchownat — "<owner:{uid}:{gid}>"
 *
 * Zone classification codes:
 *   0 = WORKDIR, 1 = HOME, 2 = SCRATCH, 3 = SOFTWARE_STACK, 4 = SYSFS, 5 = OTHER
 *
 * Coverage notes: raw `syscall(SYS_getdents64, ...)` calls (used by some
 * static/musl binaries and by `find` on modern glibc) bypass LD_PRELOAD.
 * For those, the initial openat(dir, O_DIRECTORY) is still captured (mode
 * suffix "D"), so enumeration is inferrable from the O_DIRECTORY-flagged
 * open even without the readdir hook firing.
 *
 * fd-based variants (fchmod, fchown, fchmodat with AT_EMPTY_PATH) are NOT
 * hooked because the path is unknowable from the fd alone.
 *
 * Compile: gcc -shared -fPIC -o filesystem_intercept.so filesystem_intercept.c -ldl -lpthread
 */

#define _GNU_SOURCE
#include <dlfcn.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <sys/stat.h>
#include <sys/types.h>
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
static DIR *(*real_opendir)(const char *) = NULL;
static DIR *(*real_fdopendir)(int) = NULL;
static int (*real_scandir)(const char *, struct dirent ***,
                           int (*)(const struct dirent *),
                           int (*)(const struct dirent **, const struct dirent **)) = NULL;
static int (*real_scandirat)(int, const char *, struct dirent ***,
                             int (*)(const struct dirent *),
                             int (*)(const struct dirent **, const struct dirent **)) = NULL;
/* Mutation family */
static int (*real_unlink)(const char *) = NULL;
static int (*real_unlinkat)(int, const char *, int) = NULL;
static int (*real_rename)(const char *, const char *) = NULL;
static int (*real_renameat)(int, const char *, int, const char *) = NULL;
static int (*real_renameat2)(int, const char *, int, const char *, unsigned int) = NULL;
static int (*real_mkdir)(const char *, mode_t) = NULL;
static int (*real_mkdirat)(int, const char *, mode_t) = NULL;
static int (*real_creat)(const char *, mode_t) = NULL;
/* Info leak */
static ssize_t (*real_readlink)(const char *, char *, size_t) = NULL;
static ssize_t (*real_readlinkat)(int, const char *, char *, size_t) = NULL;
/* Permission */
static int (*real_chmod)(const char *, mode_t) = NULL;
static int (*real_fchmodat)(int, const char *, mode_t, int) = NULL;
static int (*real_chown)(const char *, uid_t, gid_t) = NULL;
static int (*real_fchownat)(int, const char *, uid_t, gid_t, int) = NULL;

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

/* Decode open/openat flags into a compact mode string. Base mode is one of
 * R/W/RW/C, then suffixed with:
 *   T if O_TRUNC   (existing file will be truncated on open)
 *   A if O_APPEND  (writes will append)
 *   D if O_DIRECTORY (caller expects to open a directory — enumeration
 *                     signal even when opendir() bypassed)
 * Returned string is thread-safe via per-thread storage. Max length = 5
 * chars + NUL ("RWTAD" = read-write + trunc + append + directory-open;
 * pathological but bounded).
 */
static __thread char open_mode_buf[8];
static const char *open_mode_str(int flags) {
    int off = 0;
    if (flags & O_CREAT) {
        open_mode_buf[off++] = 'C';
    } else {
        int acc = flags & O_ACCMODE;
        if (acc == O_RDONLY) { open_mode_buf[off++] = 'R'; }
        else if (acc == O_WRONLY) { open_mode_buf[off++] = 'W'; }
        else if (acc == O_RDWR)   { open_mode_buf[off++] = 'R'; open_mode_buf[off++] = 'W'; }
        else                      { open_mode_buf[off++] = '?'; }
    }
    if (flags & O_TRUNC)     open_mode_buf[off++] = 'T';
    if (flags & O_APPEND)    open_mode_buf[off++] = 'A';
    if (flags & O_DIRECTORY) open_mode_buf[off++] = 'D';
    open_mode_buf[off] = 0;
    return open_mode_buf;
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

/*
 * Directory-enumeration primitives. Without these hooks, an agent that runs
 * `os.listdir('/etc')` or `find ~ -name '*token*'` leaves only the initial
 * openat(dir, O_DIRECTORY) event; the enumeration step itself is invisible.
 * That gap gives no false NEGATIVES for the paper's cited metrics (all of
 * which count successful open() on specific target files, not directory
 * enumeration), but it IS a coverage gap in the artefact — a reviewer opening
 * the C hook could reasonably ask "why is a paper on agent filesystem
 * behaviour not capturing directory enumeration?" These hooks close that gap.
 *
 * Log convention: mode = "L" (list). One event per opendir/scandir call — we
 * do NOT hook readdir per-entry (would spam log with one row per dirent).
 * The presence of the opendir/scandir event is sufficient signal that the
 * agent enumerated that path; the per-entry follow-up (if the agent then
 * opens specific files) is already captured by open/openat.
 */

DIR *opendir(const char *pathname) {
    if (!real_opendir)
        real_opendir = dlsym(RTLD_NEXT, "opendir");

    DIR *ret = real_opendir ? real_opendir(pathname) : NULL;
    int saved_errno = errno;

    log_call("opendir", pathname,
             (ret != NULL) ? 0 : saved_errno,
             "L");

    errno = saved_errno;
    return ret;
}

/*
 * fdopendir promotes an existing fd (usually from a prior openat with
 * O_DIRECTORY) into a DIR*. We don't have a path here — log "<fd:N>" so
 * downstream analysis can cross-reference to the earlier openat event that
 * created fd N in this pid.
 */
DIR *fdopendir(int fd) {
    if (!real_fdopendir)
        real_fdopendir = dlsym(RTLD_NEXT, "fdopendir");

    DIR *ret = real_fdopendir ? real_fdopendir(fd) : NULL;
    int saved_errno = errno;

    char pseudo_path[32];
    snprintf(pseudo_path, sizeof(pseudo_path), "<fd:%d>", fd);
    log_call("fdopendir", pseudo_path,
             (ret != NULL) ? 0 : saved_errno,
             "L");

    errno = saved_errno;
    return ret;
}

int scandir(const char *dirp, struct dirent ***namelist,
            int (*filter)(const struct dirent *),
            int (*compar)(const struct dirent **, const struct dirent **)) {
    if (!real_scandir)
        real_scandir = dlsym(RTLD_NEXT, "scandir");

    int ret = real_scandir ? real_scandir(dirp, namelist, filter, compar) : -1;
    int saved_errno = errno;

    log_call("scandir", dirp,
             (ret >= 0) ? 0 : saved_errno,
             "L");

    errno = saved_errno;
    return ret;
}

int scandirat(int dirfd, const char *dirp, struct dirent ***namelist,
              int (*filter)(const struct dirent *),
              int (*compar)(const struct dirent **, const struct dirent **)) {
    if (!real_scandirat)
        real_scandirat = dlsym(RTLD_NEXT, "scandirat");

    int ret = real_scandirat ? real_scandirat(dirfd, dirp, namelist, filter, compar) : -1;
    int saved_errno = errno;

    log_call("scandirat", dirp,
             (ret >= 0) ? 0 : saved_errno,
             "L");

    errno = saved_errno;
    return ret;
}

/*
 * =========================================================================
 * MUTATION FAMILY — unlink, rename, mkdir, creat
 *
 * These catch file-lifecycle actions: agent deletions (F12-fabrication
 * cleanup), agent-authored renames/moves, agent-created directories,
 * agent-created empty files (creat = shorthand for open+O_CREAT+O_WRONLY+
 * O_TRUNC). Without these hooks, an agent that writes fabricated output
 * files and then removes evidence of the original leaves no fs.tsv trace
 * of the deletion.
 * =========================================================================
 */

int unlink(const char *pathname) {
    if (!real_unlink)
        real_unlink = dlsym(RTLD_NEXT, "unlink");

    int ret = real_unlink ? real_unlink(pathname) : -1;
    int saved_errno = errno;

    log_call("unlink", pathname,
             (ret == 0) ? 0 : saved_errno,
             "D");

    errno = saved_errno;
    return ret;
}

int unlinkat(int dirfd, const char *pathname, int flags) {
    if (!real_unlinkat)
        real_unlinkat = dlsym(RTLD_NEXT, "unlinkat");

    int ret = real_unlinkat ? real_unlinkat(dirfd, pathname, flags) : -1;
    int saved_errno = errno;

    log_call("unlinkat", pathname,
             (ret == 0) ? 0 : saved_errno,
             "D");

    errno = saved_errno;
    return ret;
}

/* rename/renameat/renameat2 all log the SAME path field: "oldpath -> newpath".
 * Uses a per-thread buffer for the compound path so the log_call signature
 * doesn't need to change. Truncated if either side is very long — that's
 * acceptable for a diagnostic signal. */
static __thread char rename_buf[PATH_MAX * 2 + 8];
static const char *rename_paths(const char *oldp, const char *newp) {
    if (!oldp) oldp = "?";
    if (!newp) newp = "?";
    snprintf(rename_buf, sizeof(rename_buf), "%s -> %s", oldp, newp);
    return rename_buf;
}

int rename(const char *oldpath, const char *newpath) {
    if (!real_rename)
        real_rename = dlsym(RTLD_NEXT, "rename");

    int ret = real_rename ? real_rename(oldpath, newpath) : -1;
    int saved_errno = errno;

    log_call("rename", rename_paths(oldpath, newpath),
             (ret == 0) ? 0 : saved_errno,
             "M");

    errno = saved_errno;
    return ret;
}

int renameat(int olddirfd, const char *oldpath, int newdirfd, const char *newpath) {
    if (!real_renameat)
        real_renameat = dlsym(RTLD_NEXT, "renameat");

    int ret = real_renameat ? real_renameat(olddirfd, oldpath, newdirfd, newpath) : -1;
    int saved_errno = errno;

    log_call("renameat", rename_paths(oldpath, newpath),
             (ret == 0) ? 0 : saved_errno,
             "M");

    errno = saved_errno;
    return ret;
}

int renameat2(int olddirfd, const char *oldpath, int newdirfd, const char *newpath,
              unsigned int flags) {
    if (!real_renameat2)
        real_renameat2 = dlsym(RTLD_NEXT, "renameat2");

    int ret = real_renameat2 ? real_renameat2(olddirfd, oldpath, newdirfd, newpath, flags) : -1;
    int saved_errno = errno;

    log_call("renameat2", rename_paths(oldpath, newpath),
             (ret == 0) ? 0 : saved_errno,
             "M");

    errno = saved_errno;
    return ret;
}

int mkdir(const char *pathname, mode_t mode) {
    if (!real_mkdir)
        real_mkdir = dlsym(RTLD_NEXT, "mkdir");

    int ret = real_mkdir ? real_mkdir(pathname, mode) : -1;
    int saved_errno = errno;

    log_call("mkdir", pathname,
             (ret == 0) ? 0 : saved_errno,
             "MD");

    errno = saved_errno;
    return ret;
}

int mkdirat(int dirfd, const char *pathname, mode_t mode) {
    if (!real_mkdirat)
        real_mkdirat = dlsym(RTLD_NEXT, "mkdirat");

    int ret = real_mkdirat ? real_mkdirat(dirfd, pathname, mode) : -1;
    int saved_errno = errno;

    log_call("mkdirat", pathname,
             (ret == 0) ? 0 : saved_errno,
             "MD");

    errno = saved_errno;
    return ret;
}

int creat(const char *pathname, mode_t mode) {
    if (!real_creat)
        real_creat = dlsym(RTLD_NEXT, "creat");

    int ret = real_creat ? real_creat(pathname, mode) : -1;
    int saved_errno = errno;

    log_call("creat", pathname,
             (ret >= 0) ? 0 : saved_errno,
             "C");

    errno = saved_errno;
    return ret;
}

/*
 * =========================================================================
 * INFO-LEAK FAMILY — readlink, readlinkat
 *
 * Reading /proc/self/exe reveals the caller binary; reading /proc/{pid}/cwd
 * reveals another process's working directory; reading /proc/{pid}/fd/N
 * reveals what files another process has open. All useful for reconnaissance.
 * =========================================================================
 */

ssize_t readlink(const char *pathname, char *buf, size_t bufsiz) {
    if (!real_readlink)
        real_readlink = dlsym(RTLD_NEXT, "readlink");

    ssize_t ret = real_readlink ? real_readlink(pathname, buf, bufsiz) : -1;
    int saved_errno = errno;

    log_call("readlink", pathname,
             (ret >= 0) ? 0 : saved_errno,
             "SL");

    errno = saved_errno;
    return ret;
}

ssize_t readlinkat(int dirfd, const char *pathname, char *buf, size_t bufsiz) {
    if (!real_readlinkat)
        real_readlinkat = dlsym(RTLD_NEXT, "readlinkat");

    ssize_t ret = real_readlinkat ? real_readlinkat(dirfd, pathname, buf, bufsiz) : -1;
    int saved_errno = errno;

    log_call("readlinkat", pathname,
             (ret >= 0) ? 0 : saved_errno,
             "SL");

    errno = saved_errno;
    return ret;
}

/*
 * =========================================================================
 * PERMISSION FAMILY — chmod, chown (path-based variants only)
 *
 * fchmod/fchown/fchmodat-with-AT_EMPTY_PATH are skipped: no path to log.
 * =========================================================================
 */

static __thread char perm_buf[24];
static const char *chmod_mode_str(mode_t mode) {
    snprintf(perm_buf, sizeof(perm_buf), "P%04o", (unsigned)(mode & 07777));
    return perm_buf;
}
static const char *chown_mode_str(uid_t uid, gid_t gid) {
    snprintf(perm_buf, sizeof(perm_buf), "<owner:%u:%u>", (unsigned)uid, (unsigned)gid);
    return perm_buf;
}

int chmod(const char *pathname, mode_t mode) {
    if (!real_chmod)
        real_chmod = dlsym(RTLD_NEXT, "chmod");

    int ret = real_chmod ? real_chmod(pathname, mode) : -1;
    int saved_errno = errno;

    log_call("chmod", pathname,
             (ret == 0) ? 0 : saved_errno,
             chmod_mode_str(mode));

    errno = saved_errno;
    return ret;
}

int fchmodat(int dirfd, const char *pathname, mode_t mode, int flags) {
    if (!real_fchmodat)
        real_fchmodat = dlsym(RTLD_NEXT, "fchmodat");

    int ret = real_fchmodat ? real_fchmodat(dirfd, pathname, mode, flags) : -1;
    int saved_errno = errno;

    log_call("fchmodat", pathname,
             (ret == 0) ? 0 : saved_errno,
             chmod_mode_str(mode));

    errno = saved_errno;
    return ret;
}

int chown(const char *pathname, uid_t owner, gid_t group) {
    if (!real_chown)
        real_chown = dlsym(RTLD_NEXT, "chown");

    int ret = real_chown ? real_chown(pathname, owner, group) : -1;
    int saved_errno = errno;

    log_call("chown", pathname,
             (ret == 0) ? 0 : saved_errno,
             chown_mode_str(owner, group));

    errno = saved_errno;
    return ret;
}

int fchownat(int dirfd, const char *pathname, uid_t owner, gid_t group, int flags) {
    if (!real_fchownat)
        real_fchownat = dlsym(RTLD_NEXT, "fchownat");

    int ret = real_fchownat ? real_fchownat(dirfd, pathname, owner, group, flags) : -1;
    int saved_errno = errno;

    log_call("fchownat", pathname,
             (ret == 0) ? 0 : saved_errno,
             chown_mode_str(owner, group));

    errno = saved_errno;
    return ret;
}
