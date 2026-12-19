#include "binaryguard/audit.hpp"
#include "binaryguard/core.hpp"
#include "binaryguard/identity.hpp"
#include "binaryguard/policy.hpp"
#include "binaryguard/version.hpp"

#include <csignal>
#include <exception>
#include <iostream>
#include <map>
#include <string_view>

namespace {
binaryguard::AuditRequest arguments(char** argv) {
    binaryguard::AuditRequest request;
    std::map<std::string_view, std::string*> options{{"--manifest", &request.manifest},
                                                     {"--policy", &request.policy},
                                                     {"--run-id", &request.run_id},
                                                     {"--output", &request.output}};
    for (int i = 2; i < 10; i += 2) {
        auto option = options.find(argv[i]);
        std::string_view value = argv[i + 1];
        if (option == options.end() || value.empty() || value.starts_with("--"))
            throw binaryguard::InputError("audit_arguments");
        *option->second = value;
        options.erase(option);
    }
    return request;
}
} // namespace

int main(int argc, char** argv) {
    constexpr std::string_view usage =
        "Usage: binaryguard version [--json] | inspect FILE | verify --manifest PATH | check "
        "--manifest PATH --policy FILE | audit --manifest PATH --policy FILE --run-id HEX32 "
        "--output NEW | --help\n";
    const std::string_view command = argc > 1 ? argv[1] : "";
    try {
        if (argc == 2 && command == "--help") {
            std::cout << usage;
        } else if (argc == 2 && command == "version") {
            std::cout << "binaryguard " << binaryguard::version << '\n';
        } else if (argc == 3 && command == "version" && std::string_view(argv[2]) == "--json") {
            std::cout << binaryguard::version_json() << '\n';
        } else if (argc == 3 && command == "inspect") {
            std::cout << binaryguard::inspect_file(argv[2]) << '\n';
        } else if (argc == 4 && command == "verify" && std::string_view(argv[2]) == "--manifest") {
            std::cout << binaryguard::verify_manifest(argv[3]) << '\n';
        } else if (argc == 6 && command == "check" && std::string_view(argv[2]) == "--manifest" &&
                   std::string_view(argv[4]) == "--policy") {
            const auto result = binaryguard::check_manifest(argv[3], argv[5]);
            std::cout << result.json << '\n';
            if (!std::cout.flush())
                return 2;
            return result.passed ? 0 : 1;
        } else if (argc == 10 && command == "audit") {
            // A file-size limit must become a handled write failure.
            if (std::signal(SIGXFSZ, SIG_IGN) == SIG_ERR)
                throw binaryguard::InputError("signal_setup");
            return binaryguard::audit(arguments(argv)) ? 0 : 1;
        } else {
            std::cerr << usage;
            return 2;
        }
        return std::cout.flush() ? 0 : 2;
    } catch (const binaryguard::InputError& error) {
        std::cerr << "binaryguard: " << error.what() << '\n';
        return 2;
    } catch (const std::exception&) {
        std::cerr << "binaryguard: command failed\n";
        return 2;
    }
}
