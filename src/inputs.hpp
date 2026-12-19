#pragma once

#include "binaryguard/identity.hpp"
#include <nlohmann/json_fwd.hpp>

namespace binaryguard::detail {

[[nodiscard]] nlohmann::json parse_json(Bytes bytes);

struct Program {
    std::string path, role;
    Identity identity;
};

struct Manifest {
    std::string sha256, revision, version;
    std::vector<Program> programs;
};

// Both commands consume the same typed, identity-checked snapshots.
[[nodiscard]] Manifest load_verified(const std::string& path);

} // namespace binaryguard::detail
