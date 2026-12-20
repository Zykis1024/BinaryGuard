#include "snapshot.hpp"
#include "binaryguard/identity.hpp"

#include <cerrno>
#include <fcntl.h>
#include <openssl/rand.h>
#include <signal.h>
#include <sys/stat.h>
#include <unistd.h>

#include <utility>

namespace binaryguard::detail {
namespace {

class Handle {
  public:
    explicit Handle(int fd) : fd_(fd) {
        if (fd_ < 0)
            throw InputError("open_failed");
    }
    Handle(const Handle&) = delete;
    Handle& operator=(const Handle&) = delete;
    ~Handle() {
        if (fd_ >= 0)
            ::close(fd_);
    }
    int get() const { return fd_; }
    int release() { return std::exchange(fd_, -1); }
    void descend(const std::string& part) {
        Handle next(::openat(fd_, part.c_str(), O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC));
        std::swap(fd_, next.fd_);
    }

  private:
    int fd_;
};

Handle open_directory(const std::string& path) {
    if (path.find('\0') != std::string::npos)
        throw InputError("invalid_path");
    const bool absolute = path.starts_with('/');
    Handle dir(::open(absolute ? "/" : ".", O_RDONLY | O_DIRECTORY | O_CLOEXEC));
    std::size_t start = absolute ? 1 : 0;
    while (start < path.size()) {
        const auto end = path.find('/', start);
        const auto part = path.substr(start, end - start);
        if (part == ".." || part.empty())
            throw InputError("invalid_path");
        if (part != ".")
            dir.descend(part);
        if (end == std::string::npos)
            break;
        start = end + 1;
    }
    return Handle(dir.release());
}

struct stat metadata(int fd) {
    struct stat info {};
    if (::fstat(fd, &info) != 0 || !S_ISREG(info.st_mode))
        throw InputError("not_regular");
    return info;
}

bool unchanged(const struct stat& a, const struct stat& b) {
    auto same = [](timespec x, timespec y) {
        return x.tv_sec == y.tv_sec && x.tv_nsec == y.tv_nsec;
    };
#if defined(__APPLE__)
    return a.st_size == b.st_size && same(a.st_mtimespec, b.st_mtimespec) &&
           same(a.st_ctimespec, b.st_ctimespec);
#else
    return a.st_size == b.st_size && same(a.st_mtim, b.st_mtim) && same(a.st_ctim, b.st_ctim);
#endif
}
} // namespace

Directory::Directory(const std::string& path) : fd_(open_directory(path).release()) {
}
Directory::~Directory() {
    ::close(fd_);
}

std::vector<std::byte> Directory::read(const std::string& relative, std::size_t limit,
                                      std::optional<std::size_t> expected) const {
    // The v1 profile allows a leaf or a single bin/ child, never a caller-controlled tree.
    const bool child = relative.starts_with("bin/");
    const auto name = relative.substr(child ? 4 : 0);
    if (name.empty() || name == "." || name == ".." || name.find('/') != std::string::npos ||
        name.find('\0') != std::string::npos)
        throw InputError("invalid_path");
    Handle parent(::fcntl(fd_, F_DUPFD_CLOEXEC, 0));
    if (child)
        parent.descend("bin");
    Handle file(
        ::openat(parent.get(), name.c_str(), O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC));
    const auto before = metadata(file.get());
    if (before.st_size <= 0 || static_cast<std::uint64_t>(before.st_size) > limit)
        throw InputError("invalid_size");
    const auto size = static_cast<std::size_t>(before.st_size);
    // Reject a manifest mismatch before allocating or hashing a large artifact.
    if (expected && size != *expected)
        throw InputError("size_mismatch");
    std::vector<std::byte> bytes(size);
    std::size_t offset = 0;
    while (offset < bytes.size()) {
        const auto count = ::read(file.get(), bytes.data() + offset, bytes.size() - offset);
        if (count < 0 && errno == EINTR)
            continue;
        if (count <= 0)
            throw InputError("short_read");
        offset += static_cast<std::size_t>(count);
    }
    if (!unchanged(before, metadata(file.get())))
        throw InputError("file_changed");
    return bytes;
}

// Compare directory identities, not path prefixes. Reject aliases of the package
// itself and its descendants, including when the working directory is inside it.
void Directory::require_outside(const Directory& package) const {
    auto identity = [](int fd) {
        struct stat st {};
        if (::fstat(fd, &st) != 0)
            throw InputError("output_directory");
        return std::pair{st.st_dev, st.st_ino};
    };
    const auto root = identity(package.fd_);
    Handle current(::fcntl(fd_, F_DUPFD_CLOEXEC, 0));
    for (unsigned depth = 0; depth < 256; ++depth) {
        const auto here = identity(current.get());
        if (here == root)
            throw InputError("output_inside_package");
        current.descend("..");
        if (identity(current.get()) == here)
            return;
    }
    throw InputError("output_directory");
}

namespace {
// Delay ordinary termination signals only while a staging name exists.
class PublicationMask {
  public:
    PublicationMask() {
        sigset_t mask;
        sigemptyset(&mask);
        for (int signal : {SIGINT, SIGTERM, SIGHUP})
            sigaddset(&mask, signal);
        if (::sigprocmask(SIG_BLOCK, &mask, &previous_) != 0)
            throw InputError("signal_mask");
    }
    ~PublicationMask() { ::sigprocmask(SIG_SETMASK, &previous_, nullptr); }

  private:
    sigset_t previous_{};
};

struct StagedName {
    int directory;
    const std::string& name;
    bool linked = true;
    void remove() {
        if (::unlinkat(directory, name.c_str(), 0))
            throw InputError("output_cleanup");
        linked = false;
    }
    ~StagedName() {
        if (linked)
            ::unlinkat(directory, name.c_str(), 0);
    }
};
} // namespace

void Directory::publish(const std::string& leaf, const std::string& data) const {
    if (leaf.empty() || leaf == "." || leaf == ".." || leaf.find('/') != std::string::npos ||
        leaf.find('\0') != std::string::npos)
        throw InputError("output_name");

    unsigned char random[16];
    if (RAND_bytes(random, sizeof(random)) != 1)
        throw InputError("output_random");
    std::string temp = ".binaryguard-";
    constexpr char digits[] = "0123456789abcdef";
    for (auto b : random) {
        temp += digits[b >> 4];
        temp += digits[b & 15];
    }
    if (leaf == temp)
        throw InputError("output_name");
    PublicationMask mask;
    Handle file(
        ::openat(fd_, temp.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600));
    StagedName cleanup{fd_, temp};
    // A restrictive caller umask must not leave a successful but unreadable report.
    if (::fchmod(file.get(), 0600) != 0)
        throw InputError("output_mode");
    std::size_t offset = 0;
    while (offset < data.size()) {
        const auto count = ::write(file.get(), data.data() + offset, data.size() - offset);
        if (count < 0 && errno == EINTR)
            continue;
        if (count <= 0)
            throw InputError("output_write");
        offset += static_cast<std::size_t>(count);
    }
    if (::fsync(file.get()) != 0 || ::close(file.release()) != 0)
        throw InputError("output_sync");

    // A hard link publishes a complete inode and never replaces an existing
    // entry, even if another auditor won the race or the leaf is a symlink.
    if (::linkat(fd_, temp.c_str(), fd_, leaf.c_str(), 0) != 0)
        throw InputError(errno == EEXIST ? "output_exists" : "output_publish");
    cleanup.remove();
    // The final link is visible now. A sync error means durability is unknown.
    // Never roll back by name, which could delete another writer's output.
    if (::fsync(fd_) != 0)
        throw InputError("output_sync");
}
} // namespace binaryguard::detail
