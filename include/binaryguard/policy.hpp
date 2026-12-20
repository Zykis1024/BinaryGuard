#pragma once

#include "binaryguard/identity.hpp"
#include <map>
#include <set>

namespace binaryguard {

struct Finding {
    bool passed;
    std::string reason;
    bool operator==(const Finding&) const = default;
};
using Findings = std::map<std::string, Finding>;

// A policy can only be created by validating a complete v1 configuration.
class Policy {
  public:
    [[nodiscard]] static Policy parse(Bytes bytes);
    [[nodiscard]] Findings evaluate(const Identity& identity, const std::string& path) const;

  private:
    Policy() = default;
    using Names = std::set<std::string>;
    std::map<std::string, Names> allowed_;
    std::map<std::string, std::string> loaders_;
};

struct CheckResult {
    bool passed;
    std::string json;
};

[[nodiscard]] CheckResult abi_profile(const std::string& path);
[[nodiscard]] CheckResult check_manifest(const std::string& manifest, const std::string& policy);

} // namespace binaryguard
