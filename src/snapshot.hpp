#pragma once

#include <cstddef>
#include <string>
#include <vector>

namespace binaryguard::detail {

// Keep the containing directory pinned through manifest and artifact reads.
class Directory {
  public:
    explicit Directory(const std::string& path);
    Directory(const Directory&) = delete;
    Directory& operator=(const Directory&) = delete;
    ~Directory();
    [[nodiscard]] std::vector<std::byte> read(const std::string& relative, std::size_t limit) const;

    void require_outside(const Directory& package) const;
    void publish(const std::string& leaf, const std::string& data) const;

  private:
    int fd_;
};

inline constexpr std::size_t max_program = 128 * 1024 * 1024;
inline constexpr std::size_t max_manifest = 128 * 1024;

} // namespace binaryguard::detail
