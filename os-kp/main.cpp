#include "dag.h"
#include <iostream>
#include <csignal>
#include <sys/wait.h>
#include <sys/prctl.h>
#include <unistd.h>
#include <chrono>
#include <cerrno>
#include <semaphore.h>
using namespace std;

static volatile sig_atomic_t stopped = 0;
static void interrupt(int) { stopped = 1; }

struct Semaphore {
    sem_t value;
    explicit Semaphore(int capacity) {
        if (sem_init(&value,0,capacity) != 0) throw runtime_error("sem_init failed");
    }
    Semaphore(const Semaphore &) = delete;
    ~Semaphore() { sem_destroy(&value); }
};

static pid_t launch(const string &cmd) {
    pid_t pid = fork();
    if (pid == 0) {
        if (setpgid(0,0) < 0) _exit(126);
        signal(SIGINT,SIG_DFL);
        signal(SIGTERM,SIG_DFL);
        execl("/bin/sh","sh","-c",cmd.c_str(),(char *)nullptr);
        _exit(127);
    }
    if (pid > 0) setpgid(pid,pid);
    return pid;
}

int execute(Graph &g, int limit) {
    using Clock = chrono::steady_clock;
    auto start = Clock::now();
    auto log = [&](string event, string id, pid_t pid) {
        cout << chrono::duration_cast<chrono::milliseconds>(Clock::now()-start).count()
             << " ms " << event << " " << id << " pid=" << pid << endl;
    };
    set<string> ready;
    map<string,Semaphore> resources;
    for (auto &[name,capacity] : g.slots) resources.try_emplace(name,capacity);
    map<pid_t,string> running;
    for (auto &[id,j] : g.jobs) if (!j.pending) ready.insert(id);
    size_t done = 0;
    pid_t failed = -1;
    while (!stopped && done < g.jobs.size()) {
        for (auto it = ready.begin(); it != ready.end() && !stopped &&
                running.size() < static_cast<size_t>(limit); ) {
            auto &job = g.jobs.at(*it);
            auto &r = job.resource;
            if (!r.empty() && sem_trywait(&resources.at(r).value) != 0) {
                if (errno == EAGAIN) { ++it; continue; }
                if (errno == EINTR) continue;
                perror("sem_trywait"); stopped = 1; break;
            }
            pid_t pid = launch(job.command);
            if (pid < 0) { perror("fork"); stopped = 1; break; }
            running.emplace(pid,*it);
            log("START",*it,pid);
            it = ready.erase(it);
        }
        if (stopped || running.empty()) break;
        // A short nonblocking poll also handles signals arriving just before waitpid.
        int status = 0;
        pid_t pid = waitpid(-1,&status,WNOHANG);
        if (!pid) { usleep(1000); continue; }
        if (pid < 0) {
            if (errno == EINTR) continue;
            perror("waitpid"); break;
        }
        if (!running.count(pid)) continue;
        string id = running.at(pid);
        if (!WIFEXITED(status) || WEXITSTATUS(status) != 0) {
            log("FAIL",id,pid);
            failed = pid;
            cerr << id << (WIFEXITED(status) ? " exit=" : " signal=")
                 << (WIFEXITED(status) ? WEXITSTATUS(status) : WTERMSIG(status)) << endl;
            break;
        }
        running.erase(pid);
        log("DONE",id,pid);
        ++done;
        auto &job = g.jobs.at(id);
        if (!job.resource.empty() && sem_post(&resources.at(job.resource).value) != 0) {
            perror("sem_post"); break;
        }
        for (auto &child : job.next)
            if (--g.jobs.at(child).pending == 0) ready.insert(child);
    }
    if (done == g.jobs.size()) return 0;
    for (auto &[pid,id] : running) {
        kill(-pid,SIGKILL);
        if (pid != failed) log("CANCEL",id,pid);
    }
    while (waitpid(-1,nullptr,0) > 0 || errno == EINTR) {}
    return 1;
}

int main(int argc, char **argv) {
    try {
        if (argc != 3) throw runtime_error("usage: ./dag FILE MAX_JOBS");
        size_t end = 0;
        int limit = stoi(argv[2],&end);
        if (argv[2][end] || limit < 1) throw runtime_error("invalid MAX_JOBS");
        Graph graph = read_config(argv[1]);
        validate(graph);
        if (prctl(PR_SET_CHILD_SUBREAPER,1) < 0) { perror("prctl"); return 1; }
        signal(SIGINT,interrupt);
        signal(SIGTERM,interrupt);
        return execute(graph,limit);
    } catch (const exception &e) {
        cerr << "Error: " << e.what() << endl;
        return 2;
    }
}
