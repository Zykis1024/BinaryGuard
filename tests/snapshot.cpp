#include "binaryguard/identity.hpp"
#include "snapshot.hpp"

#include <cstdlib>
#include <unistd.h>
#include <filesystem>
#include <fstream>
#include <string_view>

namespace fs = std::filesystem;

namespace {
struct Temp {
    fs::path root;
    ~Temp() {
        std::error_code ignored;
        fs::remove_all(root, ignored);
    }
};
}

int main() {
    auto path = (fs::canonical(fs::temp_directory_path()) / "bg-test-XXXXXX").string();
    if (!mkdtemp(path.data()))
        return 2;
    const Temp temp{path};
    const auto a = temp.root / "a";
    const auto b = temp.root / "b";
    fs::create_directory(a);
    std::ofstream(a / "input") << "old";
    const binaryguard::detail::PinnedPath pin(a / "input");
    fs::rename(a, b);
    fs::create_directory(a);
    std::ofstream(a / "input") << "replacement";
    const auto bytes = pin.parent.read(pin.leaf, 128, 3);
    if (std::string_view(reinterpret_cast<const char*>(bytes.data()), bytes.size()) != "old")
        return 1;
    try {
        (void)pin.parent.read(pin.leaf, 128, 4);
        return 1;
    } catch (const binaryguard::InputError& e) {
        if (std::string_view(e.what()) != "size_mismatch")
            return 1;
    }
    pin.parent.publish("report", "complete");
    if (fs::exists(a / "report") || fs::hard_link_count(b / "report") != 1)
        return 1;
    std::string report;
    std::ifstream(b / "report") >> report;
    return report == "complete" ? 0 : 1;
}
