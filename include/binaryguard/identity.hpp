#pragma once

#include "binaryguard/core.hpp"

#include <cstdint>
#include <stdexcept>
#include <string>
#include <vector>

namespace binaryguard {

struct InputError : std::runtime_error {
    using std::runtime_error::runtime_error;
};

struct Segment {
    std::uint32_t type, flags;
    std::uint64_t offset, address, file_size, memory_size, alignment;
};

struct DynamicFacts {
    std::uint64_t flags{}, flags1{};
    bool bind_now{}, rpath{}, runpath{}, textrel{};
};

struct Identity {
    std::string architecture, type, interpreter, build_id, sha256;
    std::uint64_t bytes{}, entry{};
    DynamicFacts dynamic;
    std::vector<Segment> segments;
    std::vector<std::string> needed;
};

// Accept only the dynamic ELF64 little-endian executable profile.
// No references to the caller's buffer escape this function.
[[nodiscard]] Identity identify(Bytes snapshot);
[[nodiscard]] std::string inspect_file(const std::string& path);
[[nodiscard]] std::string verify_manifest(const std::string& path);

} // namespace binaryguard
