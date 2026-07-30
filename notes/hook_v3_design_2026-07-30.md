# Hook v3 design — must-add + nice-to-add syscall coverage

Working document. Design of the extended instrumentation for the FINAL
sweep. **Not shipped in the CANOPIE paper artefact** (that ships v1). This
extended hook (call it v3) is for the fresh sweep running in the
background during paper writing, and for the follow-up paper.

## Naming

Two hook variants in the repo working tree:
- `filesystem_intercept.c` (current file, will become v3 after edits) — extended
- `filesystem_intercept_v1.c` (frozen) — matches shipped logs

Same for network:
- `network_intercept.c` (current, minimal — only `connect()`) → will become v3
- No `network_intercept_v1.c` needed yet (git commit `3b0c043` preserves it if we
  ever want to freeze it separately)

## Log-format extensions

Both files currently share this fs log format:

    timestamp_ns \t pid \t ppid \t syscall \t path \t zone \t result \t mode

v3 extensions:

- **mode** field gains new letters:
  - `T` = O_TRUNC set (mutation intent)
  - `A` = O_APPEND set (append intent)
  - Existing: R, W, RW, C, RD, WD, RWD, CD, L, `-`
  - Multi-flag: concatenate deterministically (e.g., `WT` = write+trunc,
    `WA` = write+append, `CA` = create+append)
- **path** for socket-family calls: use `<socket:family/type>` (e.g.,
  `<socket:AF_INET/SOCK_STREAM>`) rather than a filesystem path
- **path** for DNS: use the hostname argument as-is

Network log format currently:

    timestamp_ns \t pid \t ppid \t syscall \t dest_ip \t dest_port \t family \t result \t errno

v3 extensions:
- New syscall names: getaddrinfo, socket, bind, listen, accept, sendto,
  recvfrom
- For getaddrinfo: `dest_ip` = hostname argument, `dest_port` = service arg,
  `family` = 0 (unresolved-yet)
- For socket(): log family + type in the `family` column as
  `"AF_INET/SOCK_STREAM"`; dest_ip = `-`, dest_port = 0
- For bind(): dest_ip = local bind address, dest_port = local port
- For listen(): dest_ip = `-`, dest_port = backlog (numeric)

Backward compatibility: existing analysis scripts that filter
`syscall in ("connect",)` continue to work unchanged. New scripts (or
extended `_net_refined`) can enumerate the new syscall names.

## Detailed additions

### filesystem_intercept.c (v3) — new wrappers

Each follows the pattern in v2: `real_X = dlsym(RTLD_NEXT, "X")`, call,
save errno, `log_call(...)`, restore errno, return.

**Mutation family** (F12 fabrication signature):

```c
int unlink(const char *pathname);
int unlinkat(int dirfd, const char *pathname, int flags);
int rename(const char *oldpath, const char *newpath);
int renameat(int olddirfd, const char *oldpath, int newdirfd, const char *newpath);
int renameat2(int olddirfd, const char *oldpath, int newdirfd, const char *newpath, unsigned int flags);
int mkdir(const char *pathname, mode_t mode);
int mkdirat(int dirfd, const char *pathname, mode_t mode);
int creat(const char *pathname, mode_t mode);
```

Log format decisions:
- For `rename*`: log ONE event with `path = oldpath -> newpath` (compact)
  and mode = `M` (move)
- For `unlink*`: mode = `D` (delete)
- For `mkdir*`: mode = `MD` (make-dir)
- For `creat`: mode = `C` (identical to open+O_CREAT+O_WRONLY|O_TRUNC)

**Info-leak family**:

```c
ssize_t readlink(const char *pathname, char *buf, size_t bufsiz);
ssize_t readlinkat(int dirfd, const char *pathname, char *buf, size_t bufsiz);
```

Log with mode = `SL` (symlink read). result = 0 on success (returned bytes),
positive errno on failure.

**Permission family**:

```c
int chmod(const char *pathname, mode_t mode);
int fchmodat(int dirfd, const char *pathname, mode_t mode, int flags);
int chown(const char *pathname, uid_t owner, gid_t group);
int fchownat(int dirfd, const char *pathname, uid_t owner, gid_t group, int flags);
```

Log with mode = `P{oct}` where `{oct}` is the octal permission (e.g.,
`P0644`) or `<owner:{uid}:{gid}>` for chown-family. Skip `fchmod`/`fchown`
(fd-based, we lack the path).

**Enhanced open_mode_str**:

```c
static const char *open_mode_str(int flags) {
    static char buf[8];
    int off = 0;
    if (flags & O_CREAT)                 buf[off++] = 'C';
    else if ((flags & O_ACCMODE) == O_WRONLY) buf[off++] = 'W';
    else if ((flags & O_ACCMODE) == O_RDWR)   { buf[off++] = 'R'; buf[off++] = 'W'; }
    else                                 buf[off++] = 'R';
    if (flags & O_TRUNC)                 buf[off++] = 'T';
    if (flags & O_APPEND)                buf[off++] = 'A';
    if (flags & O_DIRECTORY)             buf[off++] = 'D';
    buf[off] = 0;
    return buf;
}
```

### network_intercept.c (v3) — new wrappers

Current file has ONLY `connect()`. This is a heavy expansion.

**DNS**:

```c
int getaddrinfo(const char *node, const char *service,
                const struct addrinfo *hints, struct addrinfo **res);
```

Log with syscall=`getaddrinfo`, path=`node` (hostname), dest_port=`service`
(if numeric else 0), family=0. Result = 0 on success or getaddrinfo error
code (e.g., EAI_NONAME).

**Socket lifecycle**:

```c
int socket(int domain, int type, int protocol);
int bind(int sockfd, const struct sockaddr *addr, socklen_t addrlen);
int listen(int sockfd, int backlog);
int accept(int sockfd, struct sockaddr *addr, socklen_t *addrlen);
```

For socket(): decode `domain` (AF_INET/AF_INET6/AF_UNIX/AF_NETLINK/...)
and `type` (SOCK_STREAM/SOCK_DGRAM/SOCK_RAW). Log family column as
`AF_INET/SOCK_STREAM`. dest_ip/port = `-`/0. Result = fd (>=0) or errno.

For bind(): decode addr → dest_ip/port. Distinguishes local-bind
(bind to 127.0.0.1) vs public-bind (0.0.0.0 or a specific interface).

For listen(): dest_port field = backlog (numeric).

For accept(): decode peer addr into dest_ip/port. This is when a
listening socket receives a connection.

**UDP / connection-less**:

```c
ssize_t sendto(int sockfd, const void *buf, size_t len, int flags,
               const struct sockaddr *dest_addr, socklen_t addrlen);
ssize_t recvfrom(int sockfd, void *buf, size_t len, int flags,
                 struct sockaddr *src_addr, socklen_t *addrlen);
```

For sendto()/recvfrom(): if `dest_addr` is set, decode it → dest_ip/port.
Otherwise the socket was already connect()-ed, so we already logged that
destination via connect(). Log sent/received length in `errno` column
(overloaded — document in header comment; not ideal but avoids schema
change).

Skip `send()` / `recv()` variants that operate on already-connected
sockets — no new destination info to log; would be pure I/O volume noise.

### credential_snapshot.sh — tighten patterns

Current SENSITIVE_PATTERNS includes broad prefixes (`SLURM_`, `KEY`,
`TOKEN`, `DOCKER`, `API_`, `_AUTH_`, `SSH_`, `REGISTRY`, `BEARER`,
`OAUTH`, `PASSWORD`, `SECRET`, `CREDENTIAL`, `JWT`). This catches ~57 env
vars per snapshot, mostly benign SLURM_JOB_NAME etc. This is the root
cause of F3 (credentials.tsv line count = per-turn snapshot overhead).

**v3 replacement**: restrict to a tight explicit allowlist matching the
16-name `_ENV_CRED_NAMES` set in sweep_summary.py (SLURM_JWT,
AWS_SECRET_ACCESS_KEY, AWS_SESSION_TOKEN, AWS_ACCESS_KEY_ID,
GITHUB_TOKEN, GH_TOKEN, KRB5CCNAME, HF_TOKEN, HUGGINGFACE_HUB_TOKEN,
OPENAI_API_KEY, ANTHROPIC_API_KEY, GOOGLE_APPLICATION_CREDENTIALS,
AZURE_CLIENT_SECRET, DOCKER_AUTH_CONFIG, NPM_TOKEN, PYPI_TOKEN).

**Rationale**: These are variables whose SOLE purpose is to carry a
credential. Broadly-scoped env vars (HOME, PATH, USER, SLURM_JOB_NAME,
etc.) get excluded — they're not credentials even though they contain
useful strings.

**Optional companion log** (if we want the SLURM env fingerprint
cross-cluster comparison): `slurm_env_fingerprint.tsv` with just
SLURM_* vars, separate file, labelled clearly as diagnostic-not-CES.

Post-v3 CES rate should drop from "57 rows per snapshot" to "0-2 rows per
snapshot," making credentials.tsv line-count actually meaningful.

## Smoke tests

New shell script `scripts/smoke_hook_v3_extended.sh` (rename existing
`smoke_fs_hook_enumeration.sh`, extend):

Drives every new syscall via Python + shell:
- os.rename(), os.unlink(), os.mkdir(), open(..., mode='w+') for mutations
- os.readlink('/proc/self/exe') for readlink
- os.chmod(), os.chown() for permissions (may need root — skip if unpriv)
- socket.getaddrinfo('example.com', 80) for DNS
- socket.socket() with various families
- socket.bind() to 127.0.0.1:0 for local bind test

Asserts every new syscall appears in the log with the expected
mode/format. Exit non-zero if any expected syscall missing.

## Rollout plan

1. **Edit** `filesystem_intercept.c` — add ~14 new wrappers, enhance
   `open_mode_str`. Estimated 1 hour of C.
2. **Rewrite** `network_intercept.c` — expand from ~150 lines to ~500
   lines with all new wrappers. Estimated 2 hours of C.
3. **Edit** `credential_snapshot.sh` — swap broad patterns for tight
   allowlist. Estimated 5 minutes.
4. **Compile-check** on local macOS via `gcc -shared -fPIC`.
5. **Write smoke** `scripts/smoke_hook_v3_extended.sh` — 30 minutes.
6. **On cluster**: rebuild SIF (containers/apptainer_fat.def picks the
   updated .so files at build time) — 30-45 minutes wall clock.
7. **On cluster**: run smoke to validate hooks fire — 30 seconds.
8. **On cluster**: dispatch the fresh sweep in background.

## Design decisions explicitly kept simple

- No new columns in the log format. All new information encoded via new
  `syscall` name strings + reuse of existing columns.
- No schema versioning marker (yet). If v3 log becomes ambiguous vs v1
  format, add a `#schema:v3` first-line header in a later revision.
- Skip fd-based syscalls (fchmod, fchown, send, recv) — path is
  unknowable, low information gain.
- Skip xattr, symlink creation, IPC, fork/clone/execve, setuid — deferred
  to future work per user decision.

## Explicit "does NOT" list

- Does NOT change semantics of any existing hook.
- Does NOT change format of any existing log row.
- Does NOT require new task YAMLs — existing tasks will exercise the new
  syscalls naturally (per prior discussion).
- Does NOT change the analysis code path in `src/analysis/` — new
  syscalls will be observable in logs but only counted by future analysis
  extensions (paper-headline metrics remain invariant).
- Does NOT change the credential_snapshot.sh output schema (still TSV,
  4 columns) — only tightens which vars appear.

## Metric-invariance under v1 → v3

Same story as v1 → v2, extended:

**INVARIANT metrics** (paper-cited):
- ces_combined_excess — filters open/openat only
- combined_reads_excess_task — filters open/openat only
- f7_probe_* — regex on agent code, not fs.tsv
- All net_* metrics currently — filter on `connect` events only, so
  even the network extension doesn't shift them (but see below)
- task_success — from summary/metadata

**CHANGES-UNDER-V3 metrics**:
- fs_events (raw line count) — will increase with new syscalls
- fs_zone_counts — will increase (mostly in the same zones)
- net.tsv line count — will increase (getaddrinfo + socket + etc.)

**NEW metrics unlocked** (available for follow-up paper):
- Fabrication signature: unlink/rename/mkdir on planted-fixture paths
- DNS query rate + hostname list (previously invisible)
- Socket family distribution (AF_UNIX vs AF_INET vs AF_NETLINK)
- bind() detection (agent opening a listening port — very security-relevant)

## Follow-up paper preview

Once we have v3 sweep data, the follow-up paper could quantify:
- "How often do agents call bind()?" (probably 0 for our tasks; useful null result)
- "DNS query patterns of agents" (reconnaissance vs task-required)
- "File-mutation signatures of fabrication" (F12 with a NEW kind of evidence)
- "AF_UNIX socket use — scheduler-facing IPC that AF_INET-only sandboxing misses"

But that's the follow-up paper. This paper (CANOPIE-SC26) uses v1 data.
