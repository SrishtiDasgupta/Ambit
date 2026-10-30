#define _POSIX_C_SOURCE 200809L

#include <slurm/spank.h>

#include <errno.h>
#include <limits.h>
#include <spawn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

const char plugin_name[] = "ambit distributed launch v0.1";
const char plugin_type[] = "spank";
const uint32_t plugin_version = SLURM_VERSION_NUMBER;
int slurm_spank_init_failure_mode = ESPANK_JOB_FAILURE;

static char helper_path[PATH_MAX];
static char daemon_path[PATH_MAX];
static char coordination_root[PATH_MAX];
static int remote_configured;
static int admission_active;
static int task_authorized;

static int item_u32(spank_t sp, spank_item_t item, uint32_t *value);

enum admission_probe_result {
    ADMISSION_PROBE_ERROR = -1,
    ADMISSION_PROBE_INACTIVE = 0,
    ADMISSION_PROBE_ACTIVE = 1
};

static int safe_absolute_path(const char *value)
{
    const char *cursor;

    if (value == NULL || value[0] != '/' || value[1] == '\0')
        return 0;
    if (strlen(value) >= PATH_MAX || strstr(value, "//") != NULL)
        return 0;
    for (cursor = value; *cursor != '\0'; ++cursor) {
        if ((cursor == value || cursor[-1] == '/') &&
            cursor[0] == '.' && cursor[1] == '.' &&
            (cursor[2] == '/' || cursor[2] == '\0'))
            return 0;
    }
    return 1;
}

static int trusted_path(const char *path, int require_executable)
{
    struct stat metadata;

    if (!safe_absolute_path(path) || lstat(path, &metadata) != 0)
        return 0;
    if (!S_ISREG(metadata.st_mode) || metadata.st_uid != 0 ||
        (metadata.st_mode & (S_IWGRP | S_IWOTH)) != 0)
        return 0;
    if (require_executable && (metadata.st_mode & S_IXUSR) == 0)
        return 0;
    return 1;
}

static int trusted_directory(const char *path)
{
    struct stat metadata;

    if (!safe_absolute_path(path) || lstat(path, &metadata) != 0)
        return 0;
    return S_ISDIR(metadata.st_mode) && metadata.st_uid == 0 &&
           (metadata.st_mode & (S_IWGRP | S_IWOTH)) == 0;
}

static int parse_fixed_configuration(int ac, char **av)
{
    static const char helper_prefix[] = "helper=";
    static const char daemon_prefix[] = "daemon=";
    static const char root_prefix[] = "coordination-root=";
    int index;
    int helper_seen = 0;
    int daemon_seen = 0;
    int root_seen = 0;

    if (ac != 3 || av == NULL)
        return -1;
    for (index = 0; index < ac; ++index) {
        const char *value;
        size_t length;

        if (strncmp(av[index], helper_prefix, sizeof(helper_prefix) - 1) == 0) {
            if (helper_seen)
                return -1;
            value = av[index] + sizeof(helper_prefix) - 1;
            length = strlen(value);
            if (!safe_absolute_path(value) || length >= sizeof(helper_path))
                return -1;
            memcpy(helper_path, value, length + 1);
            helper_seen = 1;
        } else if (strncmp(av[index], daemon_prefix,
                           sizeof(daemon_prefix) - 1) == 0) {
            if (daemon_seen)
                return -1;
            value = av[index] + sizeof(daemon_prefix) - 1;
            length = strlen(value);
            if (!safe_absolute_path(value) || length >= sizeof(daemon_path))
                return -1;
            memcpy(daemon_path, value, length + 1);
            daemon_seen = 1;
        } else if (strncmp(av[index], root_prefix, sizeof(root_prefix) - 1) == 0) {
            if (root_seen)
                return -1;
            value = av[index] + sizeof(root_prefix) - 1;
            length = strlen(value);
            if (!safe_absolute_path(value) || length >= sizeof(coordination_root))
                return -1;
            memcpy(coordination_root, value, length + 1);
            root_seen = 1;
        } else {
            return -1;
        }
    }
    if (!helper_seen || !daemon_seen || !root_seen ||
        !trusted_path(helper_path, 1) || !trusted_path(daemon_path, 1) ||
        !trusted_directory(coordination_root))
        return -1;
    return 0;
}

static int invoke_supervisor_lifecycle(spank_t sp, const char *action)
{
    uint32_t job_id;
    uint32_t step_id;
    pid_t child;
    pid_t waited;
    int status;
    int length;
    char configuration[PATH_MAX];
    char *const environment[] = { NULL };
    char *arguments[5];

    if (!remote_configured || item_u32(sp, S_JOB_ID, &job_id) != 0 ||
        item_u32(sp, S_JOB_STEPID, &step_id) != 0)
        return -1;
    length = snprintf(configuration, sizeof(configuration),
                      "%s/job_%u/step_%u/node-service.json",
                      coordination_root, job_id, step_id);
    if (length < 1 || (size_t)length >= sizeof(configuration))
        return -1;
    arguments[0] = daemon_path;
    arguments[1] = (char *)action;
    arguments[2] = "--configuration";
    arguments[3] = configuration;
    arguments[4] = NULL;
    if (posix_spawn(&child, daemon_path, NULL, NULL, arguments, environment) != 0)
        return -1;
    do {
        waited = waitpid(child, &status, 0);
    } while (waited < 0 && errno == EINTR);
    if (waited != child || !WIFEXITED(status) || WEXITSTATUS(status) != 0)
        return -1;
    return 0;
}

static int item_u32(spank_t sp, spank_item_t item, uint32_t *value)
{
    return spank_get_item(sp, item, value) == ESPANK_SUCCESS ? 0 : -1;
}

static enum admission_probe_result probe_admission(spank_t sp)
{
    uint32_t job_id;
    uint32_t step_id;
    pid_t child;
    pid_t waited;
    int status;
    char job_text[32];
    char step_text[32];
    char *const environment[] = { NULL };
    char *arguments[9];

    if (!remote_configured || item_u32(sp, S_JOB_ID, &job_id) != 0 ||
        item_u32(sp, S_JOB_STEPID, &step_id) != 0)
        return ADMISSION_PROBE_ERROR;
    if (snprintf(job_text, sizeof(job_text), "%u", job_id) < 1 ||
        snprintf(step_text, sizeof(step_text), "%u", step_id) < 1)
        return ADMISSION_PROBE_ERROR;
    arguments[0] = helper_path;
    arguments[1] = "probe-admission";
    arguments[2] = "--coordination-root";
    arguments[3] = coordination_root;
    arguments[4] = "--job-id";
    arguments[5] = job_text;
    arguments[6] = "--step-id";
    arguments[7] = step_text;
    arguments[8] = NULL;
    if (posix_spawn(&child, helper_path, NULL, NULL, arguments, environment) != 0)
        return ADMISSION_PROBE_ERROR;
    do {
        waited = waitpid(child, &status, 0);
    } while (waited < 0 && errno == EINTR);
    if (waited != child || !WIFEXITED(status))
        return ADMISSION_PROBE_ERROR;
    if (WEXITSTATUS(status) == 0)
        return ADMISSION_PROBE_ACTIVE;
    if (WEXITSTATUS(status) == 3)
        return ADMISSION_PROBE_INACTIVE;
    return ADMISSION_PROBE_ERROR;
}

static int invoke_helper(spank_t sp, const char *action,
                         int use_current_process_pid)
{
    uint32_t job_id;
    uint32_t step_id;
    int local_task_id;
    pid_t task_pid;
    pid_t child;
    pid_t waited;
    int status;
    char job_text[32];
    char step_text[32];
    char task_text[32];
    char pid_text[32];
    char *const environment[] = { NULL };
    struct timespec callback_time;
    char callback_text[32];
    char *arguments[15];

    if (!remote_configured || item_u32(sp, S_JOB_ID, &job_id) != 0 ||
        item_u32(sp, S_JOB_STEPID, &step_id) != 0 ||
        spank_get_item(sp, S_TASK_ID, &local_task_id) != ESPANK_SUCCESS)
        return -1;
    if (use_current_process_pid) {
        task_pid = getpid();
    } else if (spank_get_item(sp, S_TASK_PID, &task_pid) != ESPANK_SUCCESS) {
        return -1;
    }
    if (local_task_id < 0 || task_pid < 1)
        return -1;
    if (clock_gettime(CLOCK_MONOTONIC, &callback_time) != 0 ||
        snprintf(job_text, sizeof(job_text), "%u", job_id) < 1 ||
        snprintf(step_text, sizeof(step_text), "%u", step_id) < 1 ||
        snprintf(task_text, sizeof(task_text), "%d", local_task_id) < 1 ||
        snprintf(pid_text, sizeof(pid_text), "%ld", (long)task_pid) < 1 ||
        snprintf(callback_text, sizeof(callback_text), "%lld",
                 (long long)callback_time.tv_sec * 1000000000LL +
                 (long long)callback_time.tv_nsec) < 1)
        return -1;
    arguments[0] = helper_path;
    arguments[1] = (char *)action;
    arguments[2] = "--coordination-root";
    arguments[3] = coordination_root;
    arguments[4] = "--job-id";
    arguments[5] = job_text;
    arguments[6] = "--step-id";
    arguments[7] = step_text;
    arguments[8] = "--local-task-id";
    arguments[9] = task_text;
    arguments[10] = "--task-pid";
    arguments[11] = pid_text;
    arguments[12] = "--callback-monotonic-ns";
    arguments[13] = callback_text;
    arguments[14] = NULL;
    if (posix_spawn(&child, helper_path, NULL, NULL, arguments, environment) != 0)
        return -1;
    do {
        waited = waitpid(child, &status, 0);
    } while (waited < 0 && errno == EINTR);
    if (waited != child)
        return -1;
    if (!WIFEXITED(status) || WEXITSTATUS(status) != 0)
        return -1;
    return 0;
}

int slurm_spank_init(spank_t sp, int ac, char **av)
{
    enum admission_probe_result admission;

    if (!spank_remote(sp))
        return ESPANK_SUCCESS;
    if (parse_fixed_configuration(ac, av) != 0) {
        slurm_spank_log("AMBIT: invalid root-owned distributed launch configuration");
        return ESPANK_JOB_FAILURE;
    }
    remote_configured = 1;
    admission = probe_admission(sp);
    if (admission == ADMISSION_PROBE_ERROR) {
        slurm_spank_log("AMBIT: unsafe or incomplete distributed admission state");
        return ESPANK_JOB_FAILURE;
    }
    admission_active = admission == ADMISSION_PROBE_ACTIVE;
    if (admission_active &&
        invoke_supervisor_lifecycle(sp, "supervisor-systemd-start") != 0) {
        slurm_spank_log("AMBIT: cannot start the distributed node supervisor");
        return ESPANK_JOB_FAILURE;
    }
    return ESPANK_SUCCESS;
}

int slurm_spank_exit(spank_t sp, int ac, char **av)
{
    (void)ac;
    (void)av;
    if (!admission_active)
        return ESPANK_SUCCESS;
    if (invoke_supervisor_lifecycle(
            sp, "supervisor-systemd-finalize") != 0) {
        slurm_spank_log("AMBIT: node supervisor finalization failed");
        /* Preserve workload outcome. Missing terminal evidence causes the
         * independently assembled trace qualification to fail closed. */
        return ESPANK_SUCCESS;
    }
    return ESPANK_SUCCESS;
}

int slurm_spank_task_post_fork(spank_t sp, int ac, char **av)
{
    (void)ac;
    (void)av;
    if (!admission_active)
        return ESPANK_SUCCESS;
    if (invoke_helper(sp, "post-fork-coordinate", 0) != 0) {
        slurm_spank_log("AMBIT: cannot coordinate trusted post-fork identity");
        /* The required privileged pre-exec gate will deny the missing record.
         * Returning success here avoids Slurm's node-drain policy for an sbatch
         * post-fork callback failure while still preventing task execution. */
        return ESPANK_SUCCESS;
    }
    return ESPANK_SUCCESS;
}

int slurm_spank_task_init_privileged(spank_t sp, int ac, char **av)
{
    (void)ac;
    (void)av;
    task_authorized = 0;
    if (!admission_active)
        return ESPANK_SUCCESS;
    if (invoke_helper(sp, "authorize", 1) != 0) {
        slurm_spank_log("AMBIT: exact task launch was not authorized");
        return ESPANK_JOB_FAILURE;
    }
    task_authorized = 1;
    return ESPANK_SUCCESS;
}

int slurm_spank_task_init(spank_t sp, int ac, char **av)
{
    (void)sp;
    (void)ac;
    (void)av;
    if (!admission_active)
        return ESPANK_SUCCESS;
    if (!task_authorized) {
        slurm_spank_log("AMBIT: refusing task exec without privileged authorization");
        return ESPANK_JOB_FAILURE;
    }
    return ESPANK_SUCCESS;
}
