// Exercise the library repeatedly without relying on process teardown to close descriptors.
#include "binaryguard/audit.hpp"
#include <filesystem>
#include <iostream>
#include <sys/resource.h>

int main(int argc, char** argv) {
    if (argc != 4)
        return 2;
    struct rlimit limit {};
    if (getrlimit(RLIMIT_NOFILE, &limit) != 0)
        return 2;
    if (limit.rlim_cur > 48) {
        limit.rlim_cur = 48;
        if (setrlimit(RLIMIT_NOFILE, &limit) != 0)
            return 2;
    }
    const binaryguard::AuditRequest request{argv[1], argv[2], std::string(32, 'a'), argv[3]};
    for (int i = 0; i < 128; ++i) {
        for (auto reason : {"invalid_manifest", "output_exists"}) {
            try {
                (void)binaryguard::audit(request);
                return 1;
            } catch (const binaryguard::InputError& error) {
                if (std::string(error.what()) != reason) {
                    std::cerr << i << " " << error.what() << '\n';
                    return 1;
                }
            }
        }
        if (!std::filesystem::remove(request.output))
            return 1;
    }
}
