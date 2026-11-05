#ifndef LAB3_IPC_H
#define LAB3_IPC_H

#include "common.h"
#include <fcntl.h>
#include <semaphore.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>

#define BLOCK_SIZE 4096
#define NAME_SIZE 96

struct shared_block {
    pid_t parent_pid;
    size_t length;
    int eof;
    int failed;
    char data[BLOCK_SIZE];
};

struct ipc {
    struct shared_block *block;
    sem_t *ready;
    sem_t *done;
    char memory_name[NAME_SIZE];
    char ready_name[NAME_SIZE];
    char done_name[NAME_SIZE];
    int own_memory;
    int own_ready;
    int own_done;
};

static inline void ipc_init(struct ipc *ipc)
{
    ipc->block = MAP_FAILED;
    ipc->ready = SEM_FAILED;
    ipc->done = SEM_FAILED;
    ipc->own_memory = ipc->own_ready = ipc->own_done = 0;
    ipc->memory_name[0] = ipc->ready_name[0] = ipc->done_name[0] = '\0';
}

/* Unlink only objects this instance owns, including partial creation. */
static inline int ipc_close(struct ipc *ipc, int remove_names)
{
    int failed = 0;
    if (ipc->block != MAP_FAILED && munmap(ipc->block, sizeof(*ipc->block)) < 0) {
        system_error("munmap"); failed = 1;
    }
    if (ipc->ready != SEM_FAILED && sem_close(ipc->ready) < 0) {
        system_error("sem_close ready"); failed = 1;
    }
    if (ipc->done != SEM_FAILED && sem_close(ipc->done) < 0) {
        system_error("sem_close done"); failed = 1;
    }
    if (remove_names) {
        if (ipc->own_memory && shm_unlink(ipc->memory_name) < 0 && errno != ENOENT) {
            system_error("shm_unlink"); failed = 1;
        }
        if (ipc->own_ready && sem_unlink(ipc->ready_name) < 0 && errno != ENOENT) {
            system_error("sem_unlink ready"); failed = 1;
        }
        if (ipc->own_done && sem_unlink(ipc->done_name) < 0 && errno != ENOENT) {
            system_error("sem_unlink done"); failed = 1;
        }
    }
    ipc_init(ipc);
    return failed ? -1 : 0;
}

static inline char *append_unsigned(char *out, unsigned long value)
{
    char digits[3 * sizeof(value)];
    size_t n = 0;
    do { digits[n++] = (char)('0' + value % 10UL); value /= 10UL; } while (value);
    while (n) *out++ = digits[--n];
    return out;
}

static inline void make_name(char *name, const struct timespec *time,
                             unsigned int attempt, char kind)
{
    const char *prefix = "/oslab3_";
    while (*prefix) *name++ = *prefix++;
    name = append_unsigned(name, (unsigned long)getpid()); *name++ = '_';
    name = append_unsigned(name, (unsigned long)time->tv_sec); *name++ = '_';
    name = append_unsigned(name, (unsigned long)time->tv_nsec); *name++ = '_';
    name = append_unsigned(name, attempt); *name++ = '_';
    *name++ = kind;
    *name = '\0';
}

static inline int ipc_create(struct ipc *ipc)
{
    for (unsigned int attempt = 0; attempt < 16; ++attempt) {
        struct timespec time;
        if (clock_gettime(CLOCK_MONOTONIC, &time) < 0) {
            system_error("clock_gettime"); return -1;
        }
        make_name(ipc->memory_name, &time, attempt, 'm');
        make_name(ipc->ready_name, &time, attempt, 'r');
        make_name(ipc->done_name, &time, attempt, 'd');
        int fd = shm_open(ipc->memory_name, O_RDWR | O_CREAT | O_EXCL, 0600);
        if (fd < 0) {
            if (errno == EEXIST) continue;
            system_error("shm_open create"); return -1;
        }
        ipc->own_memory = 1;
        if (ftruncate(fd, (off_t)sizeof(*ipc->block)) < 0) {
            system_error("ftruncate"); (void)close_checked(fd); return -1;
        }
        ipc->block = mmap(NULL, sizeof(*ipc->block), PROT_READ | PROT_WRITE,
                          MAP_SHARED, fd, 0);
        if (ipc->block == MAP_FAILED) {
            system_error("mmap"); (void)close_checked(fd); return -1;
        }
        if (close_checked(fd) < 0) return -1;
        ipc->ready = sem_open(ipc->ready_name, O_CREAT | O_EXCL, 0600, 0);
        if (ipc->ready == SEM_FAILED) {
            if (errno != EEXIST) { system_error("sem_open ready"); return -1; }
            if (ipc_close(ipc, 1) < 0) return -1;
            continue;
        }
        ipc->own_ready = 1;
        ipc->done = sem_open(ipc->done_name, O_CREAT | O_EXCL, 0600, 0);
        if (ipc->done == SEM_FAILED) {
            if (errno != EEXIST) { system_error("sem_open done"); return -1; }
            if (ipc_close(ipc, 1) < 0) return -1;
            continue;
        }
        ipc->own_done = 1;
        ipc->block->parent_pid = getpid();
        ipc->block->length = 0;
        ipc->block->eof = ipc->block->failed = 0;
        return 0;
    }
    message("Cannot allocate unique IPC names.\n");
    return -1;
}

static inline int copy_name(char *out, const char *name)
{
    size_t n = text_length(name);
    if (n < 2 || n >= NAME_SIZE || name[0] != '/') {
        message("Invalid IPC name.\n"); return -1;
    }
    for (size_t i = 0; i <= n; ++i) out[i] = name[i];
    return 0;
}

static inline int ipc_open(struct ipc *ipc, char **names)
{
    if (copy_name(ipc->memory_name, names[0]) < 0 ||
        copy_name(ipc->ready_name, names[1]) < 0 ||
        copy_name(ipc->done_name, names[2]) < 0) return -1;
    int fd = shm_open(ipc->memory_name, O_RDWR, 0);
    if (fd < 0) { system_error("shm_open attach"); return -1; }
    struct stat info;
    if (fstat(fd, &info) < 0) {
        system_error("fstat"); (void)close_checked(fd); return -1;
    }
    if (info.st_size != (off_t)sizeof(*ipc->block)) {
        message("Wrong shared memory size.\n"); (void)close_checked(fd); return -1;
    }
    ipc->block = mmap(NULL, sizeof(*ipc->block), PROT_READ | PROT_WRITE,
                      MAP_SHARED, fd, 0);
    if (ipc->block == MAP_FAILED) {
        system_error("mmap attach"); (void)close_checked(fd); return -1;
    }
    if (close_checked(fd) < 0) return -1;
    ipc->ready = sem_open(ipc->ready_name, 0);
    if (ipc->ready == SEM_FAILED) { system_error("sem_open ready attach"); return -1; }
    ipc->done = sem_open(ipc->done_name, 0);
    if (ipc->done == SEM_FAILED) { system_error("sem_open done attach"); return -1; }
    return 0;
}

/* Block on a semaphore for up to 100 ms, then allow a peer-liveness check.
   1 = acquired, 0 = interrupted/timeout, -1 = system error. No busy waiting. */
static inline int semaphore_tick(sem_t *semaphore)
{
    struct timespec deadline;
    if (clock_gettime(CLOCK_REALTIME, &deadline) < 0) {
        system_error("clock_gettime semaphore"); return -1;
    }
    deadline.tv_nsec += 100000000L;
    if (deadline.tv_nsec >= 1000000000L) {
        ++deadline.tv_sec; deadline.tv_nsec -= 1000000000L;
    }
    if (sem_timedwait(semaphore, &deadline) == 0) return 1;
    if (errno == EINTR || errno == ETIMEDOUT) return 0;
    system_error("sem_timedwait"); return -1;
}

static inline int post_checked(sem_t *semaphore)
{
    if (sem_post(semaphore) == 0) return 0;
    system_error("sem_post"); return -1;
}

#endif
