#include "binaryguard/core.hpp"
#include "binaryguard/version.hpp"

#include <exception>
#include <iostream>
#include <string_view>

int main(int argc, char** argv) {
    constexpr std::string_view usage = "Usage: binaryguard version [--json] | --help\n";
    const std::string_view command = argc > 1 ? argv[1] : "";
    try {
        if (argc == 2 && command == "--help") {
            std::cout << usage;
        } else if (argc == 2 && command == "version") {
            std::cout << "binaryguard " << binaryguard::version << '\n';
        } else if (argc == 3 && command == "version" && std::string_view(argv[2]) == "--json") {
            std::cout << binaryguard::version_json() << '\n';
        } else {
            std::cerr << usage;
            return 2;
        }
        return std::cout.flush() ? 0 : 2;
    } catch (const std::exception&) {
        std::cerr << "binaryguard: command failed\n";
        return 2;
    }
}
