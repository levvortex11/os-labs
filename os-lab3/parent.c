#define _POSIX_C_SOURCE 200809L
#include "ipc.h"
#include <poll.h>
#include <signal.h>
#include <sys/wait.h>

static volatile sig_atomic_t stopped = 0;

static void stop_handler(int signal_number)
{
    (void)signal_number;
    stopped = 1;
}

static int read_filename(char *name, size_t capacity)
{
    size_t used = 0;
    while (!stopped) {
        char c;
        ssize_t n = read(STDIN_FILENO, &c, 1);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) { system_error("read filename"); return -1; }
        if (n == 0) break;
        if (c == '\n') {
            if (used == 0 || (used == 1 && name[0] == '\r')) { used = 0; continue; }
            break;
        }
        if (c == '\0' || used + 1 >= capacity) {
            message("Invalid or too long filename.\n"); return -1;
        }
        name[used++] = c;
    }
    if (stopped) return -1;
    if (used && name[used - 1] == '\r') --used;
    name[used] = '\0';
    if (!used) { message("Filename is required.\n"); return -1; }
    return 0;
}

static int child_finished(pid_t child, int *reaped, int *status)
{
    if (*reaped) return 1;
    pid_t result = waitpid(child, status, WNOHANG);
    if (result < 0 && errno == EINTR) return 0;
    if (result < 0) { system_error("waitpid"); return -1; }
    if (result == child) { *reaped = 1; return 1; }
    return 0;
}

static int wait_ack(struct ipc *ipc, pid_t child, int *reaped, int *status)
{
    while (!stopped) {
        int result = semaphore_tick(ipc->done);
        if (result != 0) return result < 0 ? -1 : 0;
        int dead = child_finished(child, reaped, status);
        if (dead != 0) {
            if (dead > 0) message("Child exited before acknowledgement.\n");
            return -1;
        }
    }
    return -1;
}

int main(int argc, char **argv)
{
    if (argc > 2) { message("Usage: ./parent [path-to-child]\n"); return 1; }
    struct sigaction action = {0};
    action.sa_handler = stop_handler;
    if (sigemptyset(&action.sa_mask) < 0 ||
        sigaction(SIGINT, &action, NULL) < 0 ||
        sigaction(SIGTERM, &action, NULL) < 0) {
        system_error("sigaction"); return 1;
    }
    char filename[4096];
    if (read_filename(filename, sizeof(filename)) < 0) return 1;
    struct ipc ipc;
    ipc_init(&ipc);
    if (ipc_create(&ipc) < 0) { (void)ipc_close(&ipc, 1); return 1; }
    pid_t child = fork();
    if (child < 0) {
        system_error("fork"); (void)ipc_close(&ipc, 1); return 1;
    }
    if (child == 0) {
        /* Do not inherit the parent's graceful-stop handlers before exec. */
        action.sa_handler = SIG_DFL;
        if (sigaction(SIGINT, &action, NULL) < 0 ||
            sigaction(SIGTERM, &action, NULL) < 0) {
            system_error("sigaction child"); _exit(1);
        }
        if (stopped) _exit(1);
        /* exec discards inherited mappings; child reopens the named objects. */
        char *path = argc == 2 ? argv[1] : "./child";
        char *args[] = {path, filename, ipc.memory_name,
                        ipc.ready_name, ipc.done_name, NULL};
        execv(path, args);
        system_error("execv"); _exit(1);
    }

    int reaped = 0, status = 0, failed = 0, completed = 0;
    /* Startup acknowledgement: child has attached and opened the output file. */
    if (wait_ack(&ipc, child, &reaped, &status) < 0 || ipc.block->failed) failed = 1;
    while (!failed && !stopped) {
        struct pollfd input = {STDIN_FILENO, POLLIN, 0};
        int ready = poll(&input, 1, 100);
        if (ready < 0 && errno == EINTR) continue;
        if (ready < 0) { system_error("poll stdin"); failed = 1; break; }
        int dead = child_finished(child, &reaped, &status);
        if (dead != 0) {
            if (dead > 0) message("Child exited while waiting for input.\n");
            failed = 1; break;
        }
        if (ready == 0) continue;
        if (input.revents & POLLNVAL) {
            message("Invalid stdin descriptor.\n"); failed = 1; break;
        }
        ssize_t n = read(STDIN_FILENO, ipc.block->data, sizeof(ipc.block->data));
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) { system_error("read stdin"); failed = 1; break; }
        ipc.block->length = (size_t)n;
        ipc.block->eof = n == 0;
        if (post_checked(ipc.ready) < 0 ||
            wait_ack(&ipc, child, &reaped, &status) < 0 || ipc.block->failed) {
            failed = 1; break;
        }
        if (n == 0) { completed = 1; break; }
    }
    if (stopped || !completed) failed = 1;
    if (failed && !reaped && kill(child, SIGTERM) < 0 && errno != ESRCH)
        system_error("kill child");
    if (!reaped) {
        pid_t result;
        do { result = waitpid(child, &status, 0); } while (result < 0 && errno == EINTR);
        if (result < 0) { system_error("waitpid final"); failed = 1; }
        else reaped = 1;
    }
    if (!reaped || !WIFEXITED(status) || WEXITSTATUS(status) != 0) failed = 1;
    if (ipc_close(&ipc, 1) < 0) failed = 1;
    return failed ? 1 : 0;
}
