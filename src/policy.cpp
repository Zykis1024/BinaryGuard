#include "binaryguard/policy.hpp"
#include "binaryguard/version.hpp"
#include "inputs.hpp"
#include "snapshot.hpp"

#include <algorithm>
#include <filesystem>
#include <llvm/BinaryFormat/ELF.h>
#include <nlohmann/json.hpp>
#include <string_view>

namespace binaryguard {
namespace {
namespace elf = llvm::ELF;
using Json = nlohmann::json;
using Names = std::set<std::string>;

void require(bool ok, const char* message) {
    if (!ok)
        throw InputError(message);
}

void fields(const Json& obj, const Names& keys) {
    require(
        obj.is_object() && obj.size() == keys.size() &&
            std::all_of(keys.begin(), keys.end(), [&](const auto& k) { return obj.contains(k); }),
        "policy_fields");
}

Names names(const Json& values) {
    require(values.is_array() && values.size() <= 256, "policy_list");
    Names result;
    for (const auto& v : values) {
        require(result.insert(v.get<std::string>()).second, "policy_duplicate");
    }
    return result;
}

bool basename(std::string_view name) {
    constexpr auto chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._+-";
    return !name.empty() && name.size() <= 255 && !name.starts_with('.') &&
           name.find_first_not_of(chars) == std::string_view::npos;
}

const Segment* unique_segment(const Identity& id, std::uint32_t type) {
    const Segment* found = nullptr;
    for (const auto& segment : id.segments) {
        if (segment.type != type)
            continue;
        require(!found, "ambiguous_segment");
        found = &segment;
    }
    return found;
}

Finding pie(const Identity& id) {
    if (id.type != "DYN")
        return {false, "not_dyn"};
    if (!(id.dynamic.flags1 & elf::DF_1_PIE))
        return {false, "missing_pie_flag"};
    return {true, "dyn_with_pie_flag"};
}

Finding relro(const Identity& id) {
    const auto* region = unique_segment(id, elf::PT_GNU_RELRO);
    if (!region || !region->memory_size)
        return {false, "missing_relro"};
    // A non-empty annotation outside the loaded image is not usable evidence.
    const bool mapped = std::any_of(id.segments.begin(), id.segments.end(), [&](const Segment& s) {
        if (s.type != elf::PT_LOAD || s.address > region->address)
            return false;
        const auto offset = region->address - s.address;
        return offset < s.memory_size && region->memory_size <= s.memory_size - offset;
    });
    if (!mapped)
        return {false, "unmapped_relro"};
    if (id.dynamic.bind_now)
        return {true, "dt_bind_now"};
    if (id.dynamic.flags & elf::DF_BIND_NOW)
        return {true, "df_bind_now"};
    if (id.dynamic.flags1 & elf::DF_1_NOW)
        return {true, "df_1_now"};
    return {false, "lazy_binding"};
}

Finding stack(const Identity& id) {
    const auto* s = unique_segment(id, elf::PT_GNU_STACK);
    if (!s)
        return {false, "missing_stack"};
    if (s->flags & elf::PF_X)
        return {false, "executable_stack"};
    if (s->flags != (elf::PF_R | elf::PF_W))
        return {false, "unexpected_stack_flags"};
    return {true, "rw_stack"};
}

Finding search_path(const DynamicFacts& dynamic) {
    if (dynamic.rpath && dynamic.runpath)
        return {false, "rpath_and_runpath"};
    if (dynamic.rpath)
        return {false, "rpath"};
    if (dynamic.runpath)
        return {false, "runpath"};
    return {true, "no_path_tags"};
}

Finding dependencies(const Identity& id, const Names& allowed, const std::string& loader) {
    const std::string prefix = id.architecture == "amd64" ? "/lib64/" : "/lib/";
    if (id.interpreter != prefix + loader)
        return {false, "wrong_interpreter"};
    for (const auto& lib : id.needed) {
        if (lib != loader && !allowed.contains(lib))
            return {false, "unlisted_dependency"};
    }
    return {true, "interpreter_and_dependencies_allowed"};
}
} // namespace

Policy Policy::parse(Bytes bytes) {
    require(!bytes.empty() && bytes.size() <= detail::max_manifest, "policy_size");
    try {
        const auto config = detail::parse_json(bytes);
        fields(config,
               {"schema", "platform", "architectures", "rules", "programs", "common", "loaders"});
        require(config.at("schema").is_number_unsigned() && config.at("schema") == 1 &&
                    config.at("platform") == "linux",
                "policy_schema");
        const Names arches{"amd64", "arm64"};
        require(names(config.at("architectures")) == arches, "policy_architectures");
        require(names(config.at("rules")) == Names{"elf.pie", "elf.full_relro", "elf.nx_stack",
                                                   "elf.no_search_path", "elf.dependencies"},
                "policy_rules");

        Policy result;
        const auto& loaders = config.at("loaders");
        fields(loaders, arches);
        for (const auto& arch : arches) {
            const auto loader = loaders.at(arch).get<std::string>();
            require(basename(loader), "policy_loader");
            result.loaders_.emplace(arch, loader);
        }
        require(result.loaders_.at("arm64") != result.loaders_.at("amd64"), "policy_loader");
        const auto common = names(config.at("common"));
        const auto& programs = config.at("programs");
        fields(programs, {"bin/modelshield-cli", "bin/modelshield-server"});
        for (const auto& [path, spec] : programs.items()) {
            fields(spec, {"role", "additional"});
            require(spec.at("role") == (path == "bin/modelshield-cli" ? "publisher" : "inference"),
                    "policy_role");
            auto allowed = common;
            for (const auto& lib : names(spec.at("additional")))
                require(allowed.insert(lib).second, "policy_duplicate");
            for (const auto& lib : allowed)
                require(basename(lib) && lib != result.loaders_.at("arm64") &&
                            lib != result.loaders_.at("amd64"),
                        "policy_library");
            result.allowed_.emplace(path, std::move(allowed));
        }
        return result;
    } catch (const Json::exception&) {
        throw InputError("invalid_policy");
    }
}

Findings detail::hardening(const Identity& id) {
    return {{"elf.pie", pie(id)}, {"elf.full_relro", relro(id)}, {"elf.nx_stack", stack(id)},
            {"elf.no_search_path", search_path(id.dynamic)}};
}

Findings Policy::evaluate(const Identity& id, const std::string& path) const {
    require(allowed_.contains(path) && loaders_.contains(id.architecture) &&
                (id.type == "EXEC" || id.type == "DYN") && !id.interpreter.empty() &&
                !id.needed.empty(),
            "policy_target");
    auto rules = detail::hardening(id);
    rules.emplace("elf.dependencies", dependencies(id, allowed_.at(path), loaders_.at(id.architecture)));
    return rules;
}

bool detail::Decision::passed() const {
    return std::all_of(rules.begin(), rules.end(),
                       [](const auto& pair) { return pair.second.passed; });
}

bool detail::Assessment::passed() const {
    return std::all_of(rows.begin(), rows.end(), [](const auto& row) { return row.passed(); });
}

detail::Assessment detail::assess(const Manifest& manifest, const Policy& policy) {
    Assessment result;
    for (const auto& program : manifest.programs) {
        const auto& id = program.identity;
        auto rules = policy.evaluate(id, program.path);
        require(rules.size() == 5, "incomplete_decision");
        result.rows.push_back({program.path, program.role, id.architecture, id.sha256, id.build_id,
                               std::move(rules)});
    }
    require(result.rows.size() == 2, "incomplete_coverage");
    std::sort(result.rows.begin(), result.rows.end(),
              [](const auto& a, const auto& b) { return a.path < b.path; });
    return result;
}

CheckResult check_manifest(const std::string& manifest_path, const std::string& policy_path) {
    const std::filesystem::path file(policy_path);
    const detail::Directory dir(file.parent_path().string());
    const auto source = detail::read_document(dir, file.filename().string());
    const auto policy = Policy::parse(source.bytes);
    const auto manifest = detail::load_verified(manifest_path);
    const auto assessment = detail::assess(manifest, policy);
    const bool passed = assessment.passed();
    Json results = Json::array();
    for (const auto& row : assessment.rows) {
        Json rules = Json::object();
        for (const auto& [key, finding] : row.rules) {
            rules[key] = {{"decision", finding.passed ? "pass" : "reject"},
                          {"reason", finding.reason}};
        }
        results.push_back({{"path", row.path},
                           {"role", row.role},
                           {"architecture", row.architecture},
                           {"sha256", row.sha256},
                           {"build_id", row.build_id},
                           {"decision", row.passed() ? "pass" : "reject"},
                           {"rules", std::move(rules)}});
    }
    Json output = {{"mode", "check"},
                   {"tool_version", version},
                   {"revision", manifest.revision},
                   {"version", manifest.version},
                   {"manifest_sha256", manifest.sha256},
                   {"policy_sha256", source.digest},
                   {"decision", passed ? "pass" : "reject"},
                   {"artifacts", std::move(results)}};
    return {passed, output.dump()};
}
} // namespace binaryguard
