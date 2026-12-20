#include "binaryguard/policy.hpp"
#include "snapshot.hpp"

#include <algorithm>
#include <bit>
#include <llvm/BinaryFormat/ELF.h>
#include <nlohmann/json.hpp>

namespace binaryguard {
namespace {
namespace elf = llvm::ELF;

bool maps(const Segment& load, const Segment& dynamic) {
    if (dynamic.address < load.address || dynamic.offset < load.offset)
        return false;
    const auto delta = dynamic.address - load.address;
    return delta == dynamic.offset - load.offset && delta <= load.file_size &&
           dynamic.file_size <= load.file_size - delta && dynamic.memory_size >= dynamic.file_size &&
           dynamic.memory_size <= load.memory_size - delta && (load.flags & elf::PF_R) != 0;
}
} // namespace

CheckResult abi_profile(const std::string& path) {
    const detail::PinnedPath file(path);
    const auto id = identify(file.parent.read(file.leaf, detail::max_program));
    const auto& segments = id.segments;
    const auto dynamic = std::find_if(segments.begin(), segments.end(),
                                      [](const auto& s) { return s.type == elf::PT_DYNAMIC; });
    if (dynamic == segments.end())
        throw InputError("elf_dynamic");

    const auto loader = id.architecture == "amd64" ? "/lib64/ld-linux-x86-64.so.2"
                                                    : "/lib/ld-linux-aarch64.so.1";
    constexpr std::uint64_t page = 4096;
    bool aligned = true, ordered = true, permissions = true, early = false;
    std::uint64_t end = 0;
    unsigned entry_count = 0, dynamic_count = 0;
    std::vector<const Segment*> loads;
    for (const auto& s : segments) {
        if (s.type == elf::PT_INTERP)
            early = loads.empty();
        if (s.type != elf::PT_LOAD)
            continue;
        aligned &= s.address % page == s.offset % page &&
                   (s.alignment <= 1 || (std::has_single_bit(s.alignment) &&
                                        s.address % s.alignment == s.offset % s.alignment));
        ordered &= s.address >= end;
        end = s.address + s.memory_size; // identify checked for overflow
        if (id.entry >= s.address && id.entry - s.address < s.file_size &&
            (s.flags & elf::PF_X) && !(s.flags & elf::PF_W))
            ++entry_count;
        if (maps(s, *dynamic))
            ++dynamic_count;
        if (s.memory_size) {
            constexpr auto wx = elf::PF_W | elf::PF_X;
            permissions &= (s.flags & wx) != wx;
            // Compare page numbers without rounding a 64-bit end address up.
            for (const auto* other : loads) {
                if (other->memory_size && (other->address + other->memory_size - 1) / page >=
                                               s.address / page)
                    permissions &= ((other->flags | s.flags) & wx) != wx;
            }
        }
        loads.push_back(&s);
    }
    const std::map<std::string, bool> checks{
        {"canonical_interpreter", early && id.interpreter == loader},
        {"congruent_loads", aligned}, {"ordered_disjoint_loads", ordered},
        {"executable_entry", entry_count == 1}, {"mapped_dynamic", dynamic_count == 1},
        {"separate_wx_pages", permissions},
        {"no_text_relocations", !id.dynamic.textrel && !(id.dynamic.flags & elf::DF_TEXTREL)}};
    const bool passed = std::all_of(checks.begin(), checks.end(), [](const auto& row) { return row.second; });
    nlohmann::json report = {{"schema", "binaryguard/linux-abi/v1"}, {"sha256", id.sha256},
                             {"architecture", id.architecture}, {"page_bytes", page},
                             {"checks", checks}, {"passed", passed}};
    return {passed, report.dump()};
}
} // namespace binaryguard
