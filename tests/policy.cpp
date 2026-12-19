#include "binaryguard/policy.hpp"
#include <algorithm>
#include <fstream>
#include <iostream>
#include <iterator>
#include <llvm/BinaryFormat/ELF.h>

namespace {
using namespace binaryguard;
namespace elf = llvm::ELF;

void expect(bool ok, const char* name) {
    if (!ok)
        throw std::runtime_error(name);
}

Identity sample() {
    Identity id;
    id.type = "DYN";
    id.architecture = "amd64";
    id.interpreter = "/lib64/ld-linux-x86-64.so.2";
    id.needed = {"libc.so.6", "libcrypto.so.3"};
    id.dynamic.flags1 = elf::DF_1_PIE;
    id.dynamic.flags = elf::DF_BIND_NOW;
    id.segments = {{elf::PT_LOAD, 6, 0, 0x1000, 256, 256, 4096},
                   {elf::PT_GNU_RELRO, 4, 0, 0x1000, 128, 128, 1},
                   {elf::PT_GNU_STACK, 6, 0, 0, 0, 0, 16}};
    return id;
}

void exercise(const Policy& policy) {
    const std::string cli = "bin/modelshield-cli", server = "bin/modelshield-server";
    auto evaluate = [&](const Identity& id) { return policy.evaluate(id, cli); };
    const auto baseline = evaluate(sample());
    expect(baseline.size() == 5 && std::all_of(baseline.begin(), baseline.end(),
                                               [](const auto& row) { return row.second.passed; }),
           "baseline");

    auto id = sample();
    std::reverse(id.segments.begin(), id.segments.end());
    std::reverse(id.needed.begin(), id.needed.end());
    expect(evaluate(id) == baseline && evaluate(id) == baseline, "ordering");
    id.dynamic.flags1 = 0;
    expect(!evaluate(id).at("elf.pie").passed, "shared object type without PIE flag");
    id = sample();
    id.dynamic.flags = 0;
    expect(!evaluate(id).at("elf.full_relro").passed, "partial RELRO");
    id.dynamic.bind_now = true;
    expect(evaluate(id).at("elf.full_relro").passed, "DT_BIND_NOW");
    id.dynamic.bind_now = false;
    id.dynamic.flags1 |= elf::DF_1_NOW;
    expect(evaluate(id).at("elf.full_relro").passed, "DF_1_NOW");
    id.segments[1].address += 256;
    expect(!evaluate(id).at("elf.full_relro").passed, "RELRO outside mapping");
    id.segments[1].memory_size = 0;
    expect(!evaluate(id).at("elf.full_relro").passed, "empty RELRO");

    id = sample();
    id.segments.back().flags = elf::PF_R;
    expect(!evaluate(id).at("elf.nx_stack").passed, "unexpected stack flags");
    id.segments.pop_back();
    expect(!evaluate(id).at("elf.nx_stack").passed, "missing stack");
    id.dynamic.rpath = id.dynamic.runpath = true;
    expect(evaluate(id).at("elf.no_search_path").reason == "rpath_and_runpath", "both paths");

    id = sample();
    id.needed.push_back("libm.so.6");
    expect(!evaluate(id).at("elf.dependencies").passed &&
               policy.evaluate(id, server).at("elf.dependencies").passed,
           "role isolation");
    id = sample();
    id.needed.push_back("ld-linux-aarch64.so.1");
    expect(!evaluate(id).at("elf.dependencies").passed, "foreign loader");
    id.architecture = "arm64";
    expect(!evaluate(id).at("elf.dependencies").passed, "interpreter mismatch");
    id.interpreter = "/lib/ld-linux-aarch64.so.1";
    expect(evaluate(id).at("elf.dependencies").passed, "native loader");

    for (auto type : {elf::PT_GNU_STACK, elf::PT_GNU_RELRO}) {
        id = sample();
        id.segments.push_back({type, 6, 0, 0, 0, 0, 1});
        try {
            (void)evaluate(id);
            throw std::runtime_error("duplicate segment accepted");
        } catch (const InputError& error) {
            expect(std::string(error.what()) == "ambiguous_segment", "wrong duplicate error");
        }
    }
}
} // namespace

int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    try {
        std::ifstream stream(argv[1], std::ios::binary);
        const std::string data(std::istreambuf_iterator<char>{stream}, {});
        exercise(binaryguard::Policy::parse(std::as_bytes(std::span(data.data(), data.size()))));
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
