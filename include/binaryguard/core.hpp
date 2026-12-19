#pragma once

#include <cstddef>
#include <span>
#include <string>

namespace binaryguard {

// These functions borrow bytes only for the duration of the call.
using Bytes = std::span<const std::byte>;
[[nodiscard]] std::string sha256(Bytes bytes);

// A parser smoke check for an in-memory build sample. No audit decision is made.
enum class ObjectKind { elf, macho, other, invalid };
[[nodiscard]] ObjectKind object_kind(Bytes bytes);
[[nodiscard]] std::string version_json();

}
