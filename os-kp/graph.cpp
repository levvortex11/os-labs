#include "dag.h"
#include <queue>
using namespace std;

static void check_dag(Graph &g) {
    queue<string> ready;
    map<string, size_t> count;
    bool terminal = false;
    for (auto &[name, job] : g.jobs) job.next.clear();
    for (auto &[name, job] : g.jobs) {
        count[name] = job.pending = job.after.size();
        if (!job.pending) ready.push(name);
        for (auto &parent : job.after) {
            if (!g.jobs.count(parent)) throw runtime_error("unknown dependency: " + parent);
            g.jobs.at(parent).next.insert(name);
        }
    }
    for (auto &[name, job] : g.jobs)
        if (job.next.empty()) terminal = true;
    if (ready.empty() || !terminal)
        throw runtime_error("cycle: missing start or finish");
    size_t seen = 0;
    while (!ready.empty()) {
        auto id = ready.front();
        ready.pop();
        ++seen;
        for (auto &child : g.jobs.at(id).next)
            if (--count.at(child) == 0) ready.push(child);
    }
    if (seen != g.jobs.size()) throw runtime_error("cycle in graph");
}

void validate(Graph &g) {
    if (g.jobs.empty()) throw runtime_error("empty graph");
    check_dag(g);
    set<string> visited;
    vector<string> stack{g.jobs.begin()->first};
    while (!stack.empty()) {
        auto id = stack.back();
        stack.pop_back();
        if (!visited.insert(id).second) continue;
        auto &job = g.jobs.at(id);
        for (auto &p : job.after) stack.push_back(p);
        for (auto &c : job.next) stack.push_back(c);
    }
    if (visited.size() != g.jobs.size()) throw runtime_error("disconnected graph");

    // A successor of any barrier member waits for the entire group.
    map<string, set<string>> members;
    for (auto &[id, job] : g.jobs) {
        if (!job.resource.empty() && !g.slots.count(job.resource))
            throw runtime_error("unknown resource: " + job.resource);
        if (!job.barrier.empty()) {
            if (!g.barriers.count(job.barrier))
                throw runtime_error("unknown barrier: " + job.barrier);
            members[job.barrier].insert(id);
        }
    }
    for (auto &[id, job] : g.jobs) {
        auto original = job.after;
        for (auto &p : original) {
            auto &group = members[g.jobs.at(p).barrier];
            job.after.insert(group.begin(), group.end());
        }
    }
    check_dag(g);
}
