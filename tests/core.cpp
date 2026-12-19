#include "binaryguard/core.hpp"
#include "binaryguard/version.hpp"

#include <nlohmann/json.hpp>

#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <string_view>

namespace {

binaryguard::Bytes bytes(std::string_view value) {
    return std::as_bytes(std::span(value.data(), value.size()));
}

bool test_digest() {
    using binaryguard::sha256;
    return sha256({}) == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        && sha256(bytes("abc")) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        && sha256(bytes({"a\0b", 3})) ==
            "59b271ae1bbcb1d31d41929817f4b16fb439eb4f31520b5ad1d5ce98920a7138";
}

bool test_metadata() {
    const auto info = nlohmann::json::parse(binaryguard::version_json());
    return info.at("version").get<std::string>() == binaryguard::version
        && info.at("audit_available").is_boolean() && !info.at("audit_available").get<bool>()
        && info.at("llvm").get<std::string>().starts_with("18.")
        && info.at("json").get<std::string>().starts_with("3.");
}

bool test_object(const char* path) {
    std::ifstream file(path, std::ios::binary);
    if (!file) {
        return false;
    }
    const std::string sample(std::istreambuf_iterator<char>{file}, {});
#ifdef __APPLE__
    constexpr auto expected = binaryguard::ObjectKind::macho;
#else
    constexpr auto expected = binaryguard::ObjectKind::elf;
#endif
    return !file.bad() && binaryguard::object_kind(bytes(sample)) == expected;
}

}

int main(int argc, char** argv) {
    if (argc != 3) {
        return 2;
    }
    const std::string_view name = argv[1];
    bool ok = false;
    if (name == "sha256") {
        ok = test_digest();
    } else if (name == "metadata") {
        ok = test_metadata();
    } else if (name == "object") {
        ok = test_object(argv[2]);
    } else if (name == "invalid") {
        using namespace binaryguard;
        ok = object_kind({}) == ObjectKind::invalid
          && object_kind(bytes("no object")) == ObjectKind::invalid
          && object_kind(bytes("\x7f" "ELF")) == ObjectKind::invalid;
    }
    if (!ok) {
        std::cerr << "failed check: " << name << '\n';
    }
    return ok ? 0 : 1;
}
