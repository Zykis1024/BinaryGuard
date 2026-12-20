#pragma once

#include "binaryguard/policy.hpp"
#include "snapshot.hpp"
#include <nlohmann/json_fwd.hpp>

namespace binaryguard::detail {

[[nodiscard]] nlohmann::json parse_json(Bytes bytes);

// Shared evidence only. The v1 and standalone authorization policies stay separate.
[[nodiscard]] Findings hardening(const Identity& id);

struct Document {
    std::vector<std::byte> bytes;
    std::string digest;
};

[[nodiscard]] Document read_document(const Directory& dir, const std::string& leaf);

struct Program {
    std::string path, role;
    Identity identity;
};

struct Manifest {
    std::string sha256, revision, version;
    std::vector<Program> programs;
};

[[nodiscard]] Manifest verify_snapshot(const Directory& dir, const Document& document);
[[nodiscard]] Manifest load_verified(const std::string& path);

struct Decision {
    std::string path, role, architecture, sha256, build_id;
    Findings rules;
    [[nodiscard]] bool passed() const;
};

struct Assessment {
    std::vector<Decision> rows;
    [[nodiscard]] bool passed() const;
};

[[nodiscard]] Assessment assess(const Manifest& manifest, const Policy& policy);
} // namespace binaryguard::detail
