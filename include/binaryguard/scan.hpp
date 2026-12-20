#pragma once

#include "binaryguard/policy.hpp"
#include <vector>

namespace binaryguard {
// Independent build checks. This interface never produces a ModelShield audit.
inline constexpr std::size_t max_scan_bytes = 512ULL << 20;
struct ScanRequest {
    std::string policy, baseline_policy, baseline_file;
    std::string sarif, source;
    std::vector<std::string> files;
    std::size_t max_bytes = max_scan_bytes;
};

// Throws InputError for invalid input. A warning alone does not reject a build.
[[nodiscard]] CheckResult scan(const ScanRequest& request);
} // namespace binaryguard
