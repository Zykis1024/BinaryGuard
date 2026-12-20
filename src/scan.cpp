#include "binaryguard/scan.hpp"
#include "binaryguard/version.hpp"
#include "inputs.hpp"

#include <algorithm>
#include <filesystem>
#include <iterator>
#include <optional>
#include <llvm/BinaryFormat/ELF.h>
#include <nlohmann/json.hpp>

namespace binaryguard {
namespace {
using Json = nlohmann::json;
using Names = std::set<std::string>;
using Strings = std::map<std::string, std::string>;
using Path = std::filesystem::path;
namespace elf = llvm::ELF;

const Strings descriptions{
    {"elf.pie", "Build a position-independent executable with the PIE flag."},
    {"elf.full_relro", "Require a mapped RELRO region and immediate binding."},
    {"elf.nx_stack", "Declare a read/write, non-executable stack."},
    {"elf.no_search_path", "Remove embedded RPATH and RUNPATH tags."},
    {"elf.dependencies", "Check the interpreter and direct dependencies against the policy."},
    {"elf.no_wx", "Keep writable and executable permissions on separate load segments."}};

void require(bool ok, const char* code) {
    if (!ok)
        throw InputError(code);
}

bool safe_name(std::string_view name) {
    constexpr auto chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_+.-";
    return !name.empty() && name.size() <= 255 && !name.starts_with('.') &&
           name.find_first_not_of(chars) == std::string_view::npos;
}

bool relative_uri(std::string_view path) {
    if (path.empty() || path.size() > 1024 || path.ends_with('/'))
        return false;
    for (;;) {
        const auto end = path.find('/');
        if (!safe_name(path.substr(0, end)))
            return false;
        if (end == path.npos)
            return true;
        path.remove_prefix(end + 1);
    }
}

struct Profile {
    std::string digest;
    Strings levels, interpreters;
    Names allowed;
};

Profile profile(const Path& file) {
    const detail::PinnedPath input(file);
    const auto doc = detail::read_document(input.parent, input.leaf);
    try {
        const auto cfg = detail::parse_json(doc.bytes);
        require(cfg.is_object() && cfg.size() == 4 &&
                    cfg.at("schema") == "binaryguard/scan-policy/v1",
                "scan_schema");
        Profile p;
        p.digest = doc.digest;
        const auto& rules = cfg.at("rules");
        require(rules.is_object() && rules.size() == descriptions.size(), "scan_rules");
        for (const auto& rule : descriptions) {
            const auto level = rules.at(rule.first).get<std::string>();
            require(level == "error" || level == "warning", "scan_level");
            p.levels.emplace(rule.first, level);
        }
        const auto& loaders = cfg.at("interpreters");
        require(loaders.is_object() && loaders.size() == 2, "scan_interpreters");
        for (const auto* arch : {"amd64", "arm64"}) {
            auto value = loaders.at(arch).get<std::string>();
            require(value.starts_with('/') && relative_uri(std::string_view(value).substr(1)),
                    "scan_interpreter");
            p.interpreters.emplace(arch, value);
        }
        const auto& allow = cfg.at("allow");
        require(allow.is_array() && allow.size() <= 256, "scan_allow");
        for (const auto& item : allow) {
            const auto name = item.get<std::string>();
            require(safe_name(name) && p.allowed.insert(name).second, "scan_library");
        }
        return p;
    } catch (const Json::exception&) {
        throw InputError("invalid_scan_policy");
    }
}

Identity read_program(const Path& path, std::size_t& remaining) {
    const detail::PinnedPath input(path);
    // Directory::read checks the tighter limit before allocation on the same fd.
    auto bytes = input.parent.read(input.leaf, std::min(remaining, detail::max_program));
    remaining -= bytes.size();
    auto id = identify(bytes);
    std::sort(id.needed.begin(), id.needed.end());
    require(!id.needed.empty() && std::adjacent_find(id.needed.begin(), id.needed.end()) ==
                                      id.needed.end(), "scan_dependencies");
    require(id.interpreter.size() <= 1024 && std::all_of(id.needed.begin(), id.needed.end(),
                [](const auto& lib) { return lib.size() <= 255; }), "scan_name_limit");
    return id;
}

Json difference(const Names& a, const Names& b) {
    std::vector<std::string> out;
    std::set_difference(a.begin(), a.end(), b.begin(), b.end(), std::back_inserter(out));
    return out;
}

Json policy_delta(const Profile& before, const Profile& after) {
    Json levels = Json::object(), interpreters = Json::object();
    for (const auto& [key, level] : before.levels) {
        if (level != after.levels.at(key))
            levels[key] = {{"from", level}, {"to", after.levels.at(key)}};
    }
    for (const auto& [arch, path] : before.interpreters) {
        if (path != after.interpreters.at(arch))
            interpreters[arch] = {{"from", path}, {"to", after.interpreters.at(arch)}};
    }
    return {{"before_sha256", before.digest}, {"allow_added", difference(after.allowed, before.allowed)},
            {"allow_removed", difference(before.allowed, after.allowed)},
            {"levels", levels}, {"interpreters", interpreters}};
}

struct Evaluation {
    Json rules = Json::object();
    Json denied = Json::array();
    unsigned errors{}, warnings{};
};

Evaluation evaluate(const Identity& id, const Profile& p) {
    auto checks = detail::hardening(id);
    const bool wx = std::any_of(id.segments.begin(), id.segments.end(), [](const Segment& s) {
        return s.type == elf::PT_LOAD && (s.flags & elf::PF_W) && (s.flags & elf::PF_X);
    });
    checks.emplace("elf.no_wx", Finding{!wx, wx ? "writable_executable_load" : "no_wx_load"});
    Evaluation result;
    const auto& expected = p.interpreters.at(id.architecture);
    const auto loader = Path(expected).filename().string();
    for (const auto& name : id.needed)
        if (name != loader && !p.allowed.contains(name))
            result.denied.push_back(name);
    const bool interpreter = id.interpreter == expected;
    checks.emplace("elf.dependencies",
                   Finding{interpreter && result.denied.empty(),
                           !interpreter ? "wrong_interpreter" : !result.denied.empty()
                               ? "unlisted_dependency" : "interpreter_and_dependencies_allowed"});
    require(checks.size() == descriptions.size(), "incomplete_scan");
    for (const auto& [key, finding] : checks) {
        const auto& level = p.levels.at(key);
        if (!finding.passed) {
            if (level == "error")
                ++result.errors;
            else
                ++result.warnings;
        }
        result.rules[key] = {{"status", finding.passed ? "pass" : level}, {"reason", finding.reason}};
    }
    return result;
}

Json comparison(const Identity& before, const Evaluation& prior, const Identity& after,
                const Evaluation& current) {
    require(before.architecture == after.architecture, "scan_architecture_mismatch");
    Json changes = Json::object();
    for (const auto& [key, rule] : current.rules.items()) {
        const auto& old = prior.rules.at(key);
        if (old != rule)
            changes[key] = {{"from", old}, {"to", rule}};
    }
    const Names a(before.needed.begin(), before.needed.end());
    const Names b(after.needed.begin(), after.needed.end());
    return {{"before_sha256", before.sha256}, {"before_interpreter", before.interpreter},
            {"before_denied", prior.denied}, {"before_decision", prior.errors ? "reject" : "pass"},
            {"needed_added", difference(b, a)}, {"needed_removed", difference(a, b)},
            {"rule_changes", changes}};
}

Json sarif(const Json& rows, const std::string& source, const Profile& p) {
    Json rules = Json::array(), results = Json::array();
    for (const auto& [id, description] : descriptions) {
        rules.push_back({{"id", id}, {"shortDescription", {{"text", description}}},
                         {"defaultConfiguration", {{"level", p.levels.at(id)}}}});
    }
    const Json physical = {{"artifactLocation", {{"uri", source}}}};
    for (const auto& row : rows) {
        const auto name = row.at("name").get<std::string>();
        for (const auto& [id, rule] : row.at("rules").items()) {
            if (rule.at("status") == "pass")
                continue;
            const auto stable = source + "\n" + name + "\n" + id;
            const auto fingerprint = sha256(std::as_bytes(std::span(stable)));
            const auto message = name + " (" + rule.at("reason").get<std::string>() + "). " +
                                 descriptions.at(id);
            results.push_back({{"ruleId", id}, {"level", rule.at("status")},
                               {"message", {{"text", message}}},
                               {"locations", Json::array({Json{{"physicalLocation", physical}}})},
                               {"partialFingerprints", {{"binaryguard/v1", fingerprint}}},
                               {"properties", {{"artifact", name}, {"sha256", row.at("sha256")}}}});
        }
    }
    Json driver = {{"name", "BinaryGuard"}, {"semanticVersion", version},
                   {"informationUri", "https://github.com/Zykis1024/BinaryGuard"}, {"rules", rules}};
    const Json run = {{"tool", {{"driver", driver}}}, {"results", results},
                      {"properties", {{"policySha256", p.digest}}}};
    return {{"version", "2.1.0"},
            {"$schema", "https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json"},
            {"runs", Json::array({run})}};
}
} // namespace

CheckResult scan(const ScanRequest& req) {
    require(!req.policy.empty() && !req.files.empty() && req.files.size() <= 64 &&
                (req.baseline_file.empty() || (req.files.size() == 1 && req.baseline_policy.empty())) &&
                req.sarif.empty() == req.source.empty(), "scan_arguments");
    if (!req.sarif.empty())
        require(relative_uri(req.source), "scan_source");
    require(req.max_bytes > 0 && req.max_bytes <= max_scan_bytes, "scan_budget");
    auto remaining = req.max_bytes;
    const auto p = profile(req.policy);
    Json report = {{"schema", "binaryguard/scan/v1"}, {"tool_version", version},
                   {"policy_sha256", p.digest}, {"artifacts", Json::array()}};
    std::optional<Profile> prior;
    if (!req.baseline_policy.empty()) {
        prior = profile(req.baseline_policy);
        report["policy_diff"] = policy_delta(*prior, p);
    }
    // Basenames are stable labels, never absolute build paths. Bound retained
    // metadata and release each ELF byte snapshot before reading the next one.
    std::map<std::string, Path> files;
    for (const auto& path : req.files) {
        const auto name = Path(path).filename().string();
        require(safe_name(name) && files.emplace(name, path).second, "scan_label");
    }
    unsigned errors = 0, warnings = 0;
    auto& rows = report["artifacts"];
    for (const auto& [name, path] : files) {
        const auto id = read_program(path, remaining);
        const auto current = evaluate(id, p);
        errors += current.errors;
        warnings += current.warnings;
        Json row = {{"name", name}, {"architecture", id.architecture}, {"sha256", id.sha256},
                    {"bytes", id.bytes}, {"build_id", id.build_id}, {"interpreter", id.interpreter},
                    {"needed", id.needed}, {"denied", current.denied}, {"rules", current.rules},
                    {"decision", current.errors ? "reject" : "pass"}};
        if (prior) {
            row["comparison"] = comparison(id, evaluate(id, *prior), id, current);
        } else if (!req.baseline_file.empty()) {
            const auto before = read_program(req.baseline_file, remaining);
            row["comparison"] = comparison(before, evaluate(before, p), id, current);
        }
        rows.push_back(std::move(row));
    }
    report["summary"] = {{"files", rows.size()}, {"errors", errors}, {"warnings", warnings}};
    report["decision"] = errors ? "reject" : "pass";
    const auto output = report.dump();
    if (!req.sarif.empty()) {
        const detail::PinnedPath target(req.sarif);
        target.parent.publish(target.leaf, sarif(rows, req.source, p).dump() + "\n");
    }
    return {errors == 0, output};
}
} // namespace binaryguard
