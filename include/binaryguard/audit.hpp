#pragma once

#include "binaryguard/identity.hpp"
#include <string>

namespace binaryguard {
struct AuditRequest {
    std::string manifest, policy, run_id, output;
};

// Publishes a new report and returns true for pass, false for policy rejection.
// On input or I/O failure throws InputError. A bound error report is produced
// when both input documents were readable and publication succeeds.
[[nodiscard]] bool audit(const AuditRequest& request);
} // namespace binaryguard
