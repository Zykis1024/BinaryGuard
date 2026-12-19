#include "binaryguard/audit.hpp"
#include "binaryguard/version.hpp"
#include "inputs.hpp"

#include <chrono>
#include <filesystem>
#include <nlohmann/json.hpp>

namespace binaryguard {
namespace {
using Clock = std::chrono::steady_clock;
using Json = nlohmann::json;

std::string render(const AuditRequest& request, const detail::Document& manifest,
                   const detail::Document& policy, const detail::Assessment* assessment) {
    Json rows = Json::array();
    const char* decision = "error";
    if (assessment) {
        decision = assessment->passed() ? "pass" : "reject";
        for (const auto& row : assessment->rows) {
            Json rules = Json::object();
            for (const auto& [key, finding] : row.rules)
                rules[key] = finding.passed ? "pass" : "reject";
            rows.push_back({{"path", row.path},
                            {"build_id", row.build_id},
                            {"sha256", row.sha256},
                            {"rules", std::move(rules)},
                            {"decision", row.passed() ? "pass" : "reject"}});
        }
    }

    const auto timestamp = std::chrono::duration_cast<std::chrono::seconds>(
                               std::chrono::system_clock::now().time_since_epoch())
                               .count();
    if (timestamp < 1)
        throw InputError("invalid_clock");
    Json report = {{"schema", 1},
                   {"run_type", "audit"},
                   {"run_id", request.run_id},
                   {"created_at", timestamp},
                   {"tool", {{"name", "binaryguard"}, {"version", version}}},
                   {"policy_sha256", policy.digest},
                   {"manifest_sha256", manifest.digest},
                   {"decision", decision},
                   {"artifacts", std::move(rows)}};
    return report.dump() + "\n";
}
} // namespace

bool audit(const AuditRequest& request) {
    const auto start = Clock::now();
    if (request.run_id.size() != 32 ||
        request.run_id.find_first_not_of("0123456789abcdef") != std::string::npos)
        throw InputError("invalid_run_id");

    const std::filesystem::path input(request.manifest), config(request.policy),
        output(request.output);
    const detail::Directory package(input.parent_path().string());
    const detail::Directory destination(output.parent_path().string());
    destination.require_outside(package);
    const auto manifest = detail::read_document(package, input.filename().string());
    const auto policy = detail::read_document(detail::Directory(config.parent_path().string()),
                                              config.filename().string());

    // Once both digests exist an input failure can be bound to this invocation.
    // Never convert a publication failure into a second publication attempt.
    auto publish = [&](const detail::Assessment* result) {
        auto data = render(request, manifest, policy, result);
        if (data.size() > 128 * 1024 || Clock::now() - start >= std::chrono::seconds(120))
            throw InputError("report_budget");
        destination.publish(output.filename().string(), data);
    };
    detail::Assessment assessment;
    try {
        const auto parsed = Policy::parse(policy.bytes);
        assessment = detail::assess(detail::verify_snapshot(package, manifest), parsed);
    } catch (const InputError&) {
        publish(nullptr);
        throw;
    }
    publish(&assessment);
    return assessment.passed();
}
} // namespace binaryguard
