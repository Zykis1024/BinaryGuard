# Linux ELF layout profile

Run `binaryguard abi FILE` on a dynamic ELF64 little-endian executable.
The command checks a pinned snapshot without executing or loading the
input. Exit 0 means this layout profile passed, 1 means a policy failure
with JSON, and 2 indicates an input or process error. Reports include a
SHA-256 digest and architecture. Existing scan, inspect and ModelShield
audit contracts remain unchanged.

This profile assumes GNU/Linux amd64 or arm64 with 4096-byte pages. It checks
the canonical glibc interpreter before LOAD, offset/address congruence,
ascending disjoint virtual ranges, file-backed executable entry outside
writable mappings, and one readable LOAD covering the dynamic table at
the declared file offset. It also checks for writable and executable
permissions combined on a page and for DT_TEXTREL or DF_TEXTREL declarations.

The profile is stricter than the generic ABI. Other valid loaders, page
sizes and libc families need a different policy. These structural checks
cannot establish symbol-version availability, absence of undeclared
relocations, runtime page permissions or actual startup. Continue running
the dependency and hardening policies. The [synthetic fixtures](../tests/abi.py)
exercise both machines without executable instructions. Linux cross builds
also check original and stripped artifacts against readelf observations.

The layout logic follows the generic ELF ABI chapters on
[program headers](https://gabi.xinuos.com/elf/07-pheader.html) and
[dynamic linking](https://gabi.xinuos.com/elf/08-dynamic.html).
