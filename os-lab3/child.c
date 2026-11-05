#define _POSIX_C_SOURCE 200809L
#include "ipc.h"
#include "parser.h"

static int wait_data(struct ipc *ipc)
{
    for (;;) {
        if (getppid() != ipc->block->parent_pid) {
            message("Parent exited; removing orphaned IPC objects.\n");
            /* Parent can no longer perform cleanup (e.g. after SIGKILL). */
            ipc->own_memory = ipc->own_ready = ipc->own_done = 1;
            return -1;
        }
        int result = semaphore_tick(ipc->ready);
        if (result != 0) return result < 0 ? -1 : 0;
    }
}

int main(int argc, char **argv)
{
    if (argc != 5) {
        message("Usage: child output-file shm-name ready-name done-name\n"); return 1;
    }
    struct ipc ipc;
    ipc_init(&ipc);
    if (ipc_open(&ipc, argv + 2) < 0) { (void)ipc_close(&ipc, 0); return 1; }
    int file = open(argv[1], O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (file < 0) system_error("open output file");
    int failed = file < 0;
    ipc.block->failed = failed;
    if (post_checked(ipc.done) < 0) failed = 1;
    struct parser parser = {0};
    while (!failed) {
        if (wait_data(&ipc) < 0) { failed = 1; break; }
        if (ipc.block->length > sizeof(ipc.block->data)) {
            message("Invalid shared block length.\n"); failed = 1;
        } else {
            for (size_t i = 0; i < ipc.block->length; ++i) {
                if (consume(&parser, (unsigned char)ipc.block->data[i], file) < 0) {
                    failed = 1; break;
                }
            }
        }
        int eof = ipc.block->eof;
        if (!failed && eof && parser.line_started && finish_line(&parser, file) < 0)
            failed = 1;
        if (failed || eof) {
            if (close_checked(file) < 0) failed = 1;
            file = -1;
        }
        ipc.block->failed = failed;
        if (post_checked(ipc.done) < 0) failed = 1;
        if (eof) break;
    }
    if (file >= 0 && close_checked(file) < 0) failed = 1;
    if (getppid() != ipc.block->parent_pid)
        ipc.own_memory = ipc.own_ready = ipc.own_done = 1;
    int remove_names = ipc.own_memory;
    if (ipc_close(&ipc, remove_names) < 0) failed = 1;
    return failed ? 1 : 0;
}
