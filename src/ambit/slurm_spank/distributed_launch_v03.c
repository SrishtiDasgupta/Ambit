#define _POSIX_C_SOURCE 200809L

#include <slurm/slurm.h>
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

const char plugin_name[] = "ambit native distributed launch v0.3";
const char plugin_type[] = "spank";
const uint32_t plugin_version = SLURM_VERSION_NUMBER;
int slurm_spank_init_failure_mode = ESPANK_JOB_FAILURE;

static char helper_path[PATH_MAX];
static char event_socket[PATH_MAX];
static char run_id[129];
static char attempt_ordinal[16];
static int run_id_seen;
static int attempt_seen;
static int remote_configured;
static int measurement_active;

static void reset_selector_state(void)
{
    run_id[0] = '\0';
    attempt_ordinal[0] = '\0';
    run_id_seen = 0;
    attempt_seen = 0;
    remote_configured = 0;
    measurement_active = 0;
}

enum probe_result {
    PROBE_ERROR = -1,
    PROBE_INACTIVE = 0,
    PROBE_ACTIVE = 1
};

static int valid_run_id(const char *value)
{
    size_t index;
    size_t length;

    if (value == NULL)
        return 0;
    length = strlen(value);
    if (length < 1 || length >= sizeof(run_id) ||
        value[0] < 'a' || value[0] > 'z')
        return 0;
    for (index = 1; index < length; ++index) {
        char character = value[index];
        if (!((character >= 'a' && character <= 'z') ||
              (character >= '0' && character <= '9') ||
              character == '_' || character == '.' ||
              character == ':' || character == '-'))
            return 0;
    }
    return 1;
}

static int valid_attempt(const char *value)
{
    size_t index;
    size_t length;
    unsigned long parsed;
    char *end = NULL;

    if (value == NULL)
        return 0;
    length = strlen(value);
    if (length < 1 || length >= sizeof(attempt_ordinal) ||
        (length > 1 && value[0] == '0'))
        return 0;
    for (index = 0; index < length; ++index) {
        if (value[index] < '0' || value[index] > '9')
            return 0;
    }
    errno = 0;
    parsed = strtoul(value, &end, 10);
    return errno == 0 && end != NULL && *end == '\0' &&
           parsed >= 1UL && parsed <= 9999UL;
}

static int select_run(int value, const char *argument, int remote)
{
    size_t length;
    (void)value;
    (void)remote;
    if (run_id_seen || !valid_run_id(argument))
        return -1;
    length = strlen(argument);
    memcpy(run_id, argument, length + 1);
    run_id_seen = 1;
    return 0;
}

static int select_attempt(int value, const char *argument, int remote)
{
    size_t length;
    (void)value;
    (void)remote;
    if (attempt_seen || !valid_attempt(argument))
        return -1;
    length = strlen(argument);
    memcpy(attempt_ordinal, argument, length + 1);
    attempt_seen = 1;
    return 0;
}

static struct spank_option run_option = {
    "ambit-run-id", "RUN_ID", "select a pre-registered AMBIT run", 1, 0,
    select_run
};
static struct spank_option attempt_option = {
    "ambit-attempt", "ORDINAL", "select one pre-registered AMBIT attempt", 1, 0,
    select_attempt
};

static int safe_absolute_path(const char *value)
{
    const char *cursor;
    if (value == NULL || value[0] != '/' || value[1] == '\0' ||
        strlen(value) >= PATH_MAX || strstr(value, "//") != NULL)
        return 0;
    for (cursor = value; *cursor != '\0'; ++cursor) {
        if ((cursor == value || cursor[-1] == '/') && cursor[0] == '.' &&
            cursor[1] == '.' && (cursor[2] == '/' || cursor[2] == '\0'))
            return 0;
    }
    return 1;
}

static int trusted_executable(const char *path)
{
    struct stat metadata;
    if (!safe_absolute_path(path) || lstat(path, &metadata) != 0)
        return 0;
    return S_ISREG(metadata.st_mode) && metadata.st_uid == 0 &&
           (metadata.st_mode & (S_IWGRP | S_IWOTH)) == 0 &&
           (metadata.st_mode & S_IXUSR) != 0;
}

static int parse_configuration(int ac, char **av)
{
    static const char helper_prefix[] = "helper=";
    static const char socket_prefix[] = "event-socket=";
    int index;
    int helper_seen = 0;
    int socket_seen = 0;

    if (ac != 2 || av == NULL)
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
        } else if (strncmp(av[index], socket_prefix,
                           sizeof(socket_prefix) - 1) == 0) {
            if (socket_seen)
                return -1;
            value = av[index] + sizeof(socket_prefix) - 1;
            length = strlen(value);
            if (!safe_absolute_path(value) || length >= sizeof(event_socket))
                return -1;
            memcpy(event_socket, value, length + 1);
            socket_seen = 1;
        } else {
            return -1;
        }
    }
    return helper_seen && socket_seen && trusted_executable(helper_path) ? 0 : -1;
}

static int item_u32(spank_t sp, spank_item_t item, uint32_t *value)
{
    return spank_get_item(sp, item, value) == ESPANK_SUCCESS ? 0 : -1;
}

static int classify_workload_step(spank_t sp)
{
    uint32_t step_id;
    if (item_u32(sp, S_JOB_STEPID, &step_id) != 0)
        return -1;
    return step_id <= SLURM_MAX_NORMAL_STEP_ID ? 1 : 0;
}

static int text_u32(char *destination, size_t size, uint32_t value)
{
    int length = snprintf(destination, size, "%u", value);
    return length > 0 && (size_t)length < size ? 0 : -1;
}

static int text_int(char *destination, size_t size, int value)
{
    int length = snprintf(destination, size, "%d", value);
    return length > 0 && (size_t)length < size ? 0 : -1;
}

static int text_pid(char *destination, size_t size, pid_t value)
{
    int length = snprintf(destination, size, "%ld", (long)value);
    return length > 0 && (size_t)length < size ? 0 : -1;
}

static int text_monotonic(char *destination, size_t size,
                          const struct timespec *value)
{
    int length = snprintf(destination, size, "%lld",
        (long long)value->tv_sec * 1000000000LL + (long long)value->tv_nsec);
    return length > 0 && (size_t)length < size ? 0 : -1;
}

static int spawn_and_wait(char *const arguments[])
{
    char *const environment[] = { NULL };
    pid_t child;
    pid_t waited;
    int status;
    if (posix_spawn(&child, helper_path, NULL, NULL, arguments, environment) != 0)
        return -1;
    do {
        waited = waitpid(child, &status, 0);
    } while (waited < 0 && errno == EINTR);
    if (waited != child || !WIFEXITED(status))
        return -1;
    return WEXITSTATUS(status);
}

static enum probe_result probe_measurement(spank_t sp)
{
    uint32_t job_id;
    uint32_t step_id;
    char job_text[32];
    char step_text[32];
    int result;
    char *arguments[13];
    if (item_u32(sp, S_JOB_ID, &job_id) != 0 ||
        item_u32(sp, S_JOB_STEPID, &step_id) != 0 ||
        text_u32(job_text, sizeof(job_text), job_id) != 0 ||
        text_u32(step_text, sizeof(step_text), step_id) != 0)
        return PROBE_ERROR;
    arguments[0] = helper_path;
    arguments[1] = "native-probe";
    arguments[2] = "--event-socket";
    arguments[3] = event_socket;
    arguments[4] = "--run-id";
    arguments[5] = run_id;
    arguments[6] = "--attempt-ordinal";
    arguments[7] = attempt_ordinal;
    arguments[8] = "--job-id";
    arguments[9] = job_text;
    arguments[10] = "--step-id";
    arguments[11] = step_text;
    arguments[12] = NULL;
    result = spawn_and_wait(arguments);
    if (result == 0)
        return PROBE_ACTIVE;
    if (result == 3)
        return PROBE_INACTIVE;
    return PROBE_ERROR;
}

static int invoke_task_event(spank_t sp, const char *action,
                             int use_current_process_pid,
                             int include_job_argv)
{
    uint32_t job_id;
    uint32_t step_id;
    int local_task_id;
    int global_task_id;
    pid_t task_pid;
    struct timespec callback_time;
    char job_text[32];
    char step_text[32];
    char local_text[32];
    char global_text[32];
    char pid_text[32];
    char callback_text[32];
    int job_argc = 0;
    char **job_argv = NULL;
    char **arguments = NULL;
    size_t argument_slots;
    size_t argument_bytes = 0;
    int index;
    int result = -1;
    if (item_u32(sp, S_JOB_ID, &job_id) != 0 ||
        item_u32(sp, S_JOB_STEPID, &step_id) != 0 ||
        spank_get_item(sp, S_TASK_ID, &local_task_id) != ESPANK_SUCCESS ||
        spank_get_item(sp, S_TASK_GLOBAL_ID, &global_task_id) != ESPANK_SUCCESS)
        return -1;
    if (use_current_process_pid)
        task_pid = getpid();
    else if (spank_get_item(sp, S_TASK_PID, &task_pid) != ESPANK_SUCCESS)
        return -1;
    if (local_task_id < 0 || global_task_id < 0 || task_pid < 1 ||
        clock_gettime(CLOCK_MONOTONIC, &callback_time) != 0 ||
        text_u32(job_text, sizeof(job_text), job_id) != 0 ||
        text_u32(step_text, sizeof(step_text), step_id) != 0 ||
        text_int(local_text, sizeof(local_text), local_task_id) != 0 ||
        text_int(global_text, sizeof(global_text), global_task_id) != 0 ||
        text_pid(pid_text, sizeof(pid_text), task_pid) != 0 ||
        text_monotonic(callback_text, sizeof(callback_text), &callback_time) != 0)
        return -1;
    if (include_job_argv) {
        if (spank_get_item(sp, S_JOB_ARGV, &job_argc, &job_argv) !=
                ESPANK_SUCCESS ||
            job_argc < 1 || job_argc > 256 || job_argv == NULL)
            return -1;
        for (index = 0; index < job_argc; ++index) {
            size_t length;
            if (job_argv[index] == NULL)
                return -1;
            length = strlen(job_argv[index]);
            if (length < 1 || length > 65535U ||
                argument_bytes > 65536U - (length + 1U))
                return -1;
            argument_bytes += length + 1U;
        }
    }
    argument_slots = 21U + (include_job_argv ? 1U + (size_t)job_argc : 0U);
    arguments = calloc(argument_slots, sizeof(*arguments));
    if (arguments == NULL)
        return -1;
    arguments[0] = helper_path;
    arguments[1] = (char *)action;
    arguments[2] = "--event-socket";
    arguments[3] = event_socket;
    arguments[4] = "--run-id";
    arguments[5] = run_id;
    arguments[6] = "--attempt-ordinal";
    arguments[7] = attempt_ordinal;
    arguments[8] = "--job-id";
    arguments[9] = job_text;
    arguments[10] = "--step-id";
    arguments[11] = step_text;
    arguments[12] = "--global-task-id";
    arguments[13] = global_text;
    arguments[14] = "--local-task-id";
    arguments[15] = local_text;
    arguments[16] = "--task-pid";
    arguments[17] = pid_text;
    arguments[18] = strcmp(action, "native-released") == 0
        ? "--released-monotonic-ns" : "--callback-monotonic-ns";
    arguments[19] = callback_text;
    index = 20;
    if (include_job_argv) {
        arguments[index++] = "--job-argv";
        for (int job_index = 0; job_index < job_argc; ++job_index)
            arguments[index++] = job_argv[job_index];
    }
    arguments[index] = NULL;
    if ((size_t)index + 1U == argument_slots && spawn_and_wait(arguments) == 0)
        result = 0;
    free(arguments);
    return result;
}

static int invoke_finalize(spank_t sp)
{
    uint32_t job_id;
    uint32_t step_id;
    char job_text[32];
    char step_text[32];
    char *arguments[13];
    if (item_u32(sp, S_JOB_ID, &job_id) != 0 ||
        item_u32(sp, S_JOB_STEPID, &step_id) != 0 ||
        text_u32(job_text, sizeof(job_text), job_id) != 0 ||
        text_u32(step_text, sizeof(step_text), step_id) != 0)
        return -1;
    arguments[0] = helper_path;
    arguments[1] = "native-finalize";
    arguments[2] = "--event-socket";
    arguments[3] = event_socket;
    arguments[4] = "--run-id";
    arguments[5] = run_id;
    arguments[6] = "--attempt-ordinal";
    arguments[7] = attempt_ordinal;
    arguments[8] = "--job-id";
    arguments[9] = job_text;
    arguments[10] = "--step-id";
    arguments[11] = step_text;
    arguments[12] = NULL;
    return spawn_and_wait(arguments) == 0 ? 0 : -1;
}

static int load_job_script_selectors(spank_t sp)
{
    char *selected_run = NULL;
    char *selected_attempt = NULL;
    int has_run;
    int has_attempt;

    has_run = spank_option_getopt(sp, &run_option, &selected_run) ==
        ESPANK_SUCCESS;
    has_attempt = spank_option_getopt(sp, &attempt_option,
                                      &selected_attempt) == ESPANK_SUCCESS;
    if (!has_run && !has_attempt)
        return 0;
    if (!has_run || !has_attempt ||
        select_run(0, selected_run, 1) != 0 ||
        select_attempt(0, selected_attempt, 1) != 0)
        return -1;
    return 1;
}

static int invoke_job_finalize(spank_t sp)
{
    uint32_t job_id;
    char job_text[32];
    char *arguments[11];

    if (item_u32(sp, S_JOB_ID, &job_id) != 0 ||
        text_u32(job_text, sizeof(job_text), job_id) != 0)
        return -1;
    arguments[0] = helper_path;
    arguments[1] = "native-finalize-job";
    arguments[2] = "--event-socket";
    arguments[3] = event_socket;
    arguments[4] = "--run-id";
    arguments[5] = run_id;
    arguments[6] = "--attempt-ordinal";
    arguments[7] = attempt_ordinal;
    arguments[8] = "--job-id";
    arguments[9] = job_text;
    arguments[10] = NULL;
    return spawn_and_wait(arguments) == 0 ? 0 : -1;
}

int slurm_spank_init(spank_t sp, int ac, char **av)
{
    reset_selector_state();
    if (spank_option_register(sp, &run_option) != ESPANK_SUCCESS ||
        spank_option_register(sp, &attempt_option) != ESPANK_SUCCESS) {
        slurm_spank_log("AMBIT: measurement options could not be registered");
        return ESPANK_JOB_FAILURE;
    }
    if (!spank_remote(sp))
        return ESPANK_SUCCESS;
    if (parse_configuration(ac, av) != 0) {
        slurm_spank_log("AMBIT: invalid native launch configuration");
        return ESPANK_JOB_FAILURE;
    }
    remote_configured = 1;
    return ESPANK_SUCCESS;
}

int slurm_spank_init_post_opt(spank_t sp, int ac, char **av)
{
    enum probe_result result;
    int step_class;
    (void)ac;
    (void)av;
    if (!spank_remote(sp))
        return ESPANK_SUCCESS;
    if (!remote_configured || run_id_seen != attempt_seen) {
        slurm_spank_log("AMBIT: explicit measurement selector is incomplete");
        return ESPANK_JOB_FAILURE;
    }
    if (!run_id_seen)
        return ESPANK_SUCCESS;
    step_class = classify_workload_step(sp);
    if (step_class < 0) {
        slurm_spank_log("AMBIT: Slurm step identity is unavailable");
        return ESPANK_JOB_FAILURE;
    }
    if (step_class == 0)
        return ESPANK_SUCCESS;
    result = probe_measurement(sp);
    if (result != PROBE_ACTIVE) {
        slurm_spank_log("AMBIT: explicit measurement selector was not admitted");
        return ESPANK_JOB_FAILURE;
    }
    measurement_active = 1;
    return ESPANK_SUCCESS;
}

int slurm_spank_task_post_fork(spank_t sp, int ac, char **av)
{
    (void)ac;
    (void)av;
    if (measurement_active && invoke_task_event(sp, "native-register", 0, 0) != 0)
        slurm_spank_log("AMBIT: native rank registration failed");
    return ESPANK_SUCCESS;
}

int slurm_spank_task_init_privileged(spank_t sp, int ac, char **av)
{
    (void)ac;
    (void)av;
    if (!measurement_active)
        return ESPANK_SUCCESS;
    if (invoke_task_event(sp, "native-authorize", 1, 1) != 0) {
        slurm_spank_log("AMBIT: exact native rank launch was not authorized");
        return ESPANK_JOB_FAILURE;
    }
    if (invoke_task_event(sp, "native-released", 1, 0) != 0) {
        slurm_spank_log("AMBIT: native rank release was not retained");
        return ESPANK_JOB_FAILURE;
    }
    return ESPANK_SUCCESS;
}

int slurm_spank_exit(spank_t sp, int ac, char **av)
{
    (void)ac;
    (void)av;
    if (remote_configured && measurement_active && invoke_finalize(sp) != 0)
        slurm_spank_log("AMBIT: native launch finalization evidence is incomplete");
    return ESPANK_SUCCESS;
}

int slurm_spank_job_epilog(spank_t sp, int ac, char **av)
{
    int selector_state;

    reset_selector_state();
    if (parse_configuration(ac, av) != 0) {
        slurm_spank_log("AMBIT: invalid job-epilog configuration");
        return ESPANK_SUCCESS;
    }
    selector_state = load_job_script_selectors(sp);
    if (selector_state < 0) {
        slurm_spank_log("AMBIT: job-epilog measurement selector is invalid");
        return ESPANK_SUCCESS;
    }
    if (selector_state > 0 && invoke_job_finalize(sp) != 0)
        slurm_spank_log(
            "AMBIT: allocation-terminal finalization evidence is incomplete"
        );
    /* Never drain a node because measurement cleanup evidence is incomplete. */
    return ESPANK_SUCCESS;
}
