#pragma once
#include <map>
#include <set>
#include <string>
#include <vector>
#include <stdexcept>

struct Job {
    std::string command, resource, barrier;
    std::set<std::string> after, next;
    size_t pending = 0;
};
struct Graph {
    std::map<std::string, Job> jobs;
    std::map<std::string, int> slots;
    std::set<std::string> barriers;
};
Graph read_config(const std::string &path);
void validate(Graph &g);
int execute(Graph &g, int limit);

