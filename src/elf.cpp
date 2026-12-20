#include "binaryguard/identity.hpp"

#include <llvm/Object/ELF.h>
#include <llvm/Support/Endian.h>

#include <algorithm>
#include <limits>
#include <optional>
#include <string_view>

namespace binaryguard {
namespace {
namespace elf = llvm::ELF;
using File = llvm::object::ELF64LEFile;
using Format = llvm::object::ELF64LE;
using View = std::string_view;
using llvm::support::endian::read32le;
using llvm::support::endian::read64le;

void require(bool ok, const char* code) {
    if (!ok)
        throw InputError(code);
}

// Check by subtraction before computing any pointer or end offset.
View slice(View data, std::uint64_t start, std::uint64_t size) {
    require(start <= data.size() && size <= data.size() - start, "elf_bounds");
    return data.substr(start, size);
}

std::string text(View value) {
    require(
        !value.empty() && value.size() <= 4096 &&
            std::all_of(value.begin(), value.end(), [](char ch) { return ch >= ' ' && ch <= '~'; }),
        "elf_string");
    return std::string(value);
}

void read_notes(View notes, std::string& id) {
    while (!notes.empty()) {
        const auto header = slice(notes, 0, 12);
        const std::uint64_t namesz = read32le(header.data());
        const std::uint64_t descsz = read32le(header.data() + 4);
        const auto type = read32le(header.data() + 8);
        const auto name = slice(notes, 12, namesz);
        const auto desc_start = 12 + ((namesz + 3) & ~std::uint64_t{3});
        const auto desc = slice(notes, desc_start, descsz);
        const auto end = desc_start + ((descsz + 3) & ~std::uint64_t{3});
        require(end <= notes.size(), "elf_note");
        if (type == elf::NT_GNU_BUILD_ID && name == View("GNU\0", 4)) {
            require(id.empty() && desc.size() == 20, "elf_build_id");
            constexpr View digits = "0123456789abcdef";
            for (char c : desc) {
                const auto byte = static_cast<unsigned char>(c);
                id += digits[byte >> 4];
                id += digits[byte & 15];
            }
        }
        notes.remove_prefix(end);
    }
}

// DT_STRTAB is a virtual address. Only a single file-backed PT_LOAD mapping
// can supply its bytes. In particular, do not read the zero-filled tail.
View map_strings(View data, const Identity& result, std::uint64_t address, std::uint64_t size) {
    View table;
    for (const auto& seg : result.segments) {
        if (seg.type != elf::PT_LOAD || address < seg.address)
            continue;
        const auto delta = address - seg.address;
        if (delta > seg.file_size || size > seg.file_size - delta)
            continue;
        require(table.empty(), "elf_mapping");
        table = slice(data, seg.offset + delta, size);
    }
    require(!table.empty() && table.front() == '\0' && table.back() == '\0', "elf_mapping");
    return table;
}

void read_dynamic(View data, View dynamic, Identity& result) {
    require(!dynamic.empty() && dynamic.size() % 16 == 0 && dynamic.size() <= 65536, "elf_dynamic");
    std::optional<std::uint64_t> strings, size, flags, flags1, rpath, runpath;
    auto once = [](std::optional<std::uint64_t>& field, std::uint64_t value) {
        require(!field, "duplicate_dynamic_tag");
        field = value;
    };
    std::vector<std::uint64_t> offsets;
    bool terminated = false;
    for (std::size_t pos = 0; pos < dynamic.size(); pos += 16) {
        const auto tag = read64le(dynamic.data() + pos);
        const auto value = read64le(dynamic.data() + pos + 8);
        if (tag == elf::DT_NULL) {
            terminated = true;
            break;
        }
        if (tag == elf::DT_STRTAB) {
            once(strings, value);
        } else if (tag == elf::DT_STRSZ) {
            once(size, value);
        } else if (tag == elf::DT_FLAGS) {
            once(flags, value);
        } else if (tag == elf::DT_FLAGS_1) {
            once(flags1, value);
        } else if (tag == elf::DT_BIND_NOW) {
            require(!result.dynamic.bind_now, "duplicate_dynamic_tag");
            result.dynamic.bind_now = true;
        } else if (tag == elf::DT_TEXTREL) {
            result.dynamic.textrel = true;
        } else if (tag == elf::DT_RPATH) {
            once(rpath, value);
        } else if (tag == elf::DT_RUNPATH) {
            once(runpath, value);
        } else if (tag == elf::DT_NEEDED) {
            require(offsets.size() < 256, "elf_dependencies");
            offsets.push_back(value);
        }
    }
    require(terminated && strings && size && *size != 0, "elf_dynamic");
    const View table = map_strings(data, result, *strings, *size);
    // The presence of a path tag matters even if it names the empty string.
    // map_strings already requires a NUL-terminated table.
    require((!rpath || *rpath < table.size()) && (!runpath || *runpath < table.size()),
            "elf_path_offset");
    result.dynamic.flags = flags.value_or(0);
    result.dynamic.flags1 = flags1.value_or(0);
    result.dynamic.rpath = rpath.has_value();
    result.dynamic.runpath = runpath.has_value();
    for (auto offset : offsets) {
        require(offset < table.size(), "elf_dependency_offset");
        const auto tail = table.substr(offset, 4097);
        const auto end = tail.find('\0');
        require(end != View::npos, "elf_string");
        result.needed.push_back(text(tail.substr(0, end)));
    }
}
} // namespace

Identity identify(Bytes snapshot) {
    require(snapshot.size() >= sizeof(Format::Ehdr) &&
                reinterpret_cast<std::uintptr_t>(snapshot.data()) % alignof(Format::Ehdr) == 0,
            "elf_header");
    const View data(reinterpret_cast<const char*>(snapshot.data()), snapshot.size());
    auto file = File::create(llvm::StringRef(data.data(), data.size()));
    if (!file) {
        llvm::consumeError(file.takeError());
        throw InputError("elf_header");
    }
    const auto& h = file->getHeader();
    require(h.checkMagic() && h.getFileClass() == elf::ELFCLASS64 &&
                h.getDataEncoding() == elf::ELFDATA2LSB &&
                (h.e_ident[elf::EI_OSABI] == elf::ELFOSABI_NONE ||
                 h.e_ident[elf::EI_OSABI] == elf::ELFOSABI_LINUX) &&
                h.e_ident[elf::EI_VERSION] == elf::EV_CURRENT && h.e_version == elf::EV_CURRENT &&
                h.e_ehsize == sizeof(Format::Ehdr) &&
                (h.e_type == elf::ET_DYN || h.e_type == elf::ET_EXEC),
            "elf_header");
    require(h.e_machine == elf::EM_X86_64 || h.e_machine == elf::EM_AARCH64, "elf_machine");
    require(h.e_phnum > 0 && h.e_phnum <= 256 && h.e_phoff >= sizeof(Format::Ehdr) &&
                h.e_phoff % alignof(Format::Phdr) == 0,
            "elf_program_headers");
    // Section names and symbols are optional. Reject a truncated declared table.
    if (h.e_shoff != 0 || h.e_shnum != 0) {
        require(h.e_shoff >= sizeof(Format::Ehdr) && h.e_shnum != 0 &&
                    h.e_shentsize == sizeof(Format::Shdr),
                "elf_sections");
        slice(data, h.e_shoff, std::uint64_t{h.e_shnum} * sizeof(Format::Shdr));
    }
    auto headers = file->program_headers();
    if (!headers) {
        llvm::consumeError(headers.takeError());
        throw InputError("elf_program_headers");
    }
    Identity result;
    result.architecture = h.e_machine == elf::EM_X86_64 ? "amd64" : "arm64";
    result.type = h.e_type == elf::ET_DYN ? "DYN" : "EXEC";
    result.entry = h.e_entry;
    result.bytes = data.size();
    std::optional<View> dynamic;
    std::size_t note_budget = 1024 * 1024;
    for (const auto& p : *headers) {
        const auto content = slice(data, p.p_offset, p.p_filesz);
        result.segments.push_back(
            {p.p_type, p.p_flags, p.p_offset, p.p_vaddr, p.p_filesz, p.p_memsz, p.p_align});
        switch (p.p_type) {
        case elf::PT_LOAD:
            require(p.p_filesz <= p.p_memsz &&
                        p.p_memsz <= std::numeric_limits<std::uint64_t>::max() - p.p_vaddr,
                    "elf_load");
            break;
        case elf::PT_NOTE:
            require(content.size() <= note_budget, "elf_note");
            note_budget -= content.size();
            read_notes(content, result.build_id);
            break;
        case elf::PT_INTERP:
            require(result.interpreter.empty() && content.size() > 1 && content.back() == '\0',
                    "elf_interpreter");
            result.interpreter = text(content.substr(0, content.size() - 1));
            break;
        case elf::PT_DYNAMIC:
            require(!dynamic, "elf_dynamic");
            dynamic = content;
            break;
        default:
            break;
        }
    }
    require(!result.interpreter.empty(), "elf_interpreter");
    require(!result.build_id.empty(), "elf_build_id");
    require(dynamic.has_value(), "elf_dynamic");
    read_dynamic(data, *dynamic, result);
    result.sha256 = sha256(snapshot);
    return result;
}

} // namespace binaryguard
