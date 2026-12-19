#include "binaryguard/identity.hpp"
#include "snapshot.hpp"

#include <nlohmann/json.hpp>

#include <algorithm>
#include <filesystem>
#include <set>
#include <string_view>
#include <utility>

namespace binaryguard {
namespace {
using Json = nlohmann::json;
using detail::Directory;

void check(bool ok, const char* reason) {
    if (!ok)
        throw InputError(reason);
}

Json parse(Bytes bytes) {
    // The default JSON DOM would silently retain the last occurrence of a key.
    std::vector<std::set<std::string>> objects;
    const auto callback = [&](int depth, Json::parse_event_t event, Json& value) {
        using Event = Json::parse_event_t;
        check(depth <= 24, "json_depth");
        if (event == Event::object_start)
            objects.emplace_back();
        if (event == Event::key)
            check(objects.back().insert(value.get<std::string>()).second, "duplicate_key");
        if (event == Event::object_end)
            objects.pop_back();
        return true;
    };
    const auto* start = reinterpret_cast<const char*>(bytes.data());
    return Json::parse(start, start + bytes.size(), callback);
}

bool hex40(const std::string& value) {
    return value.size() == 40 && value.find_first_not_of("0123456789abcdef") == std::string::npos;
}

bool valid_version(std::string_view value) {
    if (std::count(value.begin(), value.end(), '.') != 2)
        return false;
    return !value.starts_with('.') && !value.ends_with('.') && value.find("..") == value.npos &&
           value.find_first_not_of(".0123456789") == value.npos;
}

Json facts(const Identity& f) {
    Json segments = Json::array();
    for (const auto& seg : f.segments) {
        segments.push_back({{"type", seg.type},
                            {"flags", seg.flags},
                            {"offset", seg.offset},
                            {"vaddr", seg.address},
                            {"filesz", seg.file_size},
                            {"memsz", seg.memory_size},
                            {"align", seg.alignment}});
    }
    return {{"architecture", f.architecture},
            {"type", f.type},
            {"entry", f.entry},
            {"interpreter", f.interpreter},
            {"needed", f.needed},
            {"build_id", f.build_id},
            {"bytes", f.bytes},
            {"sha256", f.sha256},
            {"program_headers", std::move(segments)}};
}

void validate_rows(const Json& data) {
    static const std::set<std::string> allowed{
        "schema", "platform", "architecture", "version",  "revision", "binaryguard", "artifacts",
        "base",   "runtime",  "packages",     "compiler", "cmake",    "flags",       "llama_cpp"};
    check(data.is_object(), "invalid_manifest");
    for (const auto& item : data.items())
        check(allowed.contains(item.key()), "manifest_field");
    const auto& schema = data.at("schema");
    check(schema.is_number_unsigned() && schema == 1 && data.at("platform") == "linux" &&
              data.at("binaryguard") == "pending" &&
              (data.at("architecture") == "amd64" || data.at("architecture") == "arm64") &&
              hex40(data.at("revision").get<std::string>()) &&
              valid_version(data.at("version").get<std::string>()),
          "manifest_identity");
    const auto& rows = data.at("artifacts");
    check(rows.is_array() && rows.size() == 2, "program_count");
    std::set<std::string> paths;
    for (const auto& row : rows) {
        check(row.is_object() && row.size() == 10, "program_fields");
        const auto path = row.at("path").get<std::string>();
        check((path == "bin/modelshield-cli" && row.at("role") == "publisher") ||
                  (path == "bin/modelshield-server" && row.at("role") == "inference"),
              "program_role");
        check(paths.insert(path).second, "duplicate_program");
        for (const auto* key : {"platform", "architecture", "revision", "version"})
            check(row.at(key) == data.at(key), "program_identity");
        check(row.at("bytes").is_number_unsigned() && row.at("bytes") > 0 &&
                  row.at("bytes") <= detail::max_program && row.at("needed").is_array() &&
                  !row.at("needed").empty() && row.at("needed").size() <= 256,
              "program_fields");
    }
}

Json verify_one(const Directory& dir, const Json& row) {
    const auto path = row.at("path").get<std::string>();
    const auto bytes = dir.read(path, detail::max_program);
    check(bytes.size() == row.at("bytes"), "size_mismatch");
    const auto value = identify(bytes);
    check(row.at("architecture") == value.architecture, "architecture_mismatch");
    check(row.at("sha256") == value.sha256, "digest_mismatch");
    check(row.at("build_id") == value.build_id, "build_id_mismatch");
    auto expected = row.at("needed").get<std::vector<std::string>>();
    auto actual = value.needed;
    std::sort(expected.begin(), expected.end());
    std::sort(actual.begin(), actual.end());
    check(expected == actual && std::adjacent_find(actual.begin(), actual.end()) == actual.end(),
          "dependencies_mismatch");
    Json result = facts(value);
    result["path"] = path;
    result["role"] = row.at("role");
    return result;
}
} // namespace

std::string inspect_file(const std::string& path) {
    const std::filesystem::path file(path);
    const Directory dir(file.parent_path().string());
    return facts(identify(dir.read(file.filename().string(), detail::max_program))).dump();
}

std::string verify_manifest(const std::string& path) {
    const std::filesystem::path file(path);
    const Directory dir(file.parent_path().string());
    const auto bytes = dir.read(file.filename().string(), detail::max_manifest);
    try {
        const auto data = parse(bytes);
        validate_rows(data);
        Json results = Json::array();
        for (const auto& row : data.at("artifacts"))
            results.push_back(verify_one(dir, row));
        return Json{{"identity_match", true},
                    {"manifest_sha256", sha256(bytes)},
                    {"revision", data.at("revision")},
                    {"version", data.at("version")},
                    {"artifacts", std::move(results)}}
            .dump();
    } catch (const Json::exception&) {
        throw InputError("invalid_manifest");
    }
}
} // namespace binaryguard
