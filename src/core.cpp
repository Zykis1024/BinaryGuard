#include "binaryguard/core.hpp"
#include "binaryguard/version.hpp"

#include <llvm/Config/llvm-config.h>
#include <llvm/Object/ObjectFile.h>
#include <llvm/Support/Error.h>
#include <llvm/Support/MemoryBufferRef.h>
#include <nlohmann/json.hpp>
#include <openssl/crypto.h>
#include <openssl/evp.h>

#include <array>
#include <stdexcept>
#include <string_view>

namespace binaryguard {

std::string sha256(Bytes bytes) {
    std::array<unsigned char, 32> digest{};
    std::size_t size = 0;
    if (EVP_Q_digest(nullptr, "SHA256", nullptr, bytes.data(), bytes.size(),
                     digest.data(), &size) != 1 || size != digest.size()) {
        throw std::runtime_error("sha256_unavailable");
    }
    constexpr std::string_view digits = "0123456789abcdef";
    std::string hex;
    hex.reserve(2 * digest.size());
    for (const auto byte : digest) {
        hex.push_back(digits[byte >> 4]);
        hex.push_back(digits[byte & 15]);
    }
    return hex;
}

ObjectKind object_kind(Bytes bytes) {
    if (bytes.empty()) {
        return ObjectKind::invalid;
    }
    const llvm::StringRef data(reinterpret_cast<const char*>(bytes.data()), bytes.size());
    auto result = llvm::object::ObjectFile::createObjectFile(llvm::MemoryBufferRef(data, "sample"));
    if (!result) {
        llvm::consumeError(result.takeError());
        return ObjectKind::invalid;
    }
    if ((*result)->isELF()) {
        return ObjectKind::elf;
    }
    if ((*result)->isMachO()) {
        return ObjectKind::macho;
    }
    return ObjectKind::other;
}

std::string version_json() {
    const nlohmann::json info{
        {"name", "binaryguard"}, {"version", version}, {"audit_available", false},
        {"llvm", LLVM_VERSION_STRING}, {"openssl", OpenSSL_version(OPENSSL_VERSION)},
        {"json", nlohmann::json::meta().at("version").at("string")}
    };
    return info.dump();
}

}
