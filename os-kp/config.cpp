#include "dag.h"
#include <yaml-cpp/yaml.h>
#include <nlohmann/json.hpp>
#include <fstream>
#include <sstream>
#include <filesystem>
#include <algorithm>
using namespace std;

using Fields = map<string,string>;
using Sections = map<string,Fields>;

static string trim(string s) {
    auto i = s.find_first_not_of(" \t\r\n");
    if (i == string::npos) return "";
    return s.substr(i, s.find_last_not_of(" \t\r\n") - i + 1);
}

static Sections parse(istream &in, string ext) {
    Sections result;
    if (ext == ".ini") {
        string line, section;
        while (getline(in,line)) {
            line = trim(line);
            if (line.empty() || line[0] == ';' || line[0] == '#') continue;
            if (line.front() == '[' && line.back() == ']') {
                section = trim(line.substr(1,line.size()-2));
                if (section.empty() || !result.try_emplace(section).second)
                    throw runtime_error("invalid or duplicate section");
                continue;
            }
            auto pos = line.find('=');
            if (section.empty() || pos == string::npos ||
                !result.at(section).emplace(trim(line.substr(0,pos)),trim(line.substr(pos+1))).second)
                throw runtime_error("invalid or duplicate INI field");
        }
    } else if (ext == ".json") {
        using Json = nlohmann::json;
        map<int,set<string>> keys;
        auto obj = Json::parse(in,[&](int depth, Json::parse_event_t event, Json &v){
            if (event == Json::parse_event_t::object_start) keys[depth+1].clear();
            if (event == Json::parse_event_t::key && !keys[depth].insert(v.get<string>()).second)
                throw runtime_error("duplicate JSON key");
            return true;
        });
        if (!obj.is_object()) throw runtime_error("expected JSON object");
        for (auto &[name,fields] : obj.items()) {
            if (!fields.is_object()) throw runtime_error("expected section");
            auto &dst = result[name];
            for (auto &[key,v] : fields.items())
                dst[key] = v.is_number_integer() ? v.dump() : v.get<string>();
        }
    } else if (ext == ".yaml" || ext == ".yml") {
        auto docs = YAML::LoadAll(in);
        if (docs.size()!=1 || !docs.front().IsMap()) throw runtime_error("expected YAML map");
        for (auto section : docs.front()) {
            auto name = section.first.as<string>();
            if (!section.second.IsMap() || !result.try_emplace(name).second)
                throw runtime_error("invalid or duplicate YAML section");
            for (auto item : section.second)
                if (!item.second.IsScalar() || !result[name].emplace(item.first.as<string>(),
                        item.second.as<string>()).second) throw runtime_error("bad YAML field");
        }
    } else throw runtime_error("expected .ini, .json or .yaml");
    return result;
}

Graph read_config(const string &path) {
    ifstream in(path);
    if (!in) throw runtime_error("cannot open " + path);
    Graph g;
    for (auto &[section,fields] : parse(in,filesystem::path(path).extension())) {
        istringstream words(section);
        string type, id, extra;
        if (!(words >> type >> id) || (words >> extra) || id.find(',') != string::npos)
            throw runtime_error("expected type and name: " + section);
        auto take = [&](string key) {
            auto field = fields.extract(key);
            return field.empty() ? string() : trim(field.mapped());
        };
        if (type == "job") {
            if (!g.jobs.try_emplace(id).second) throw runtime_error("duplicate job");
            auto &job = g.jobs.at(id);
            job.command = take("cmd");
            if (job.command.empty() || job.command.find('\0') != string::npos)
                throw runtime_error("missing or invalid command: " + id);
            job.resource = take("resource");
            job.barrier = take("barrier");
            string deps = take("after");
            replace(deps.begin(),deps.end(),',',' ');
            istringstream names(deps);
            while (names >> extra) job.after.insert(extra);
        } else if (type == "mutex" || type == "semaphore") {
            string value = type == "mutex" ? "1" : take("capacity");
            size_t end = 0;
            int n = stoi(value,&end);
            if (end != value.size() || n < 1 || !g.slots.emplace(id,n).second)
                throw runtime_error("invalid capacity or duplicate resource");
        } else if (type == "barrier") {
            if (!g.barriers.insert(id).second) throw runtime_error("duplicate barrier");
        } else throw runtime_error("unknown section: " + section);
        if (!fields.empty()) throw runtime_error("unknown field: " + fields.begin()->first);
    }
    return g;
}
