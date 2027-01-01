#include "memory.hpp"
#include "arrays.hpp"

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <bcrypt.h>

#include <iostream>
#include <sstream>
#include <string>

namespace {

using namespace df::brain;
namespace fs = std::filesystem;

struct Handle {
    HANDLE value = INVALID_HANDLE_VALUE;
    Handle() = default;
    explicit Handle(HANDLE handle) : value(handle) {}
    Handle(const Handle&) = delete;
    Handle& operator=(const Handle&) = delete;
    ~Handle() { close(); }

    bool valid() const { return value != nullptr && value != INVALID_HANDLE_VALUE; }
    void close() {
        if (valid()) CloseHandle(value);
        value = INVALID_HANDLE_VALUE;
    }
};

constexpr DWORD maxArchive = 32 * 1024 * 1024;

void lockArchive(Handle& file, const fs::path& path) {
    file.value = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                             OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (!file.valid()) throw std::runtime_error("Cannot open the NPZ model archive");
    LARGE_INTEGER size{};
    if (!GetFileSizeEx(file.value, &size) || size.QuadPart < 4 || size.QuadPart > maxArchive)
        throw std::runtime_error("Invalid NPZ model archive size");
    std::array<unsigned char, 4> magic{};
    DWORD read = 0;
    if (!ReadFile(file.value, magic.data(), static_cast<DWORD>(magic.size()), &read, nullptr) ||
        read != magic.size() || magic != std::array<unsigned char, 4>{'P', 'K', 3, 4})
        throw std::runtime_error("Expected an NPZ model archive");
}

std::string sha256(const Handle& file) {
    LARGE_INTEGER size{}, start{};
    if (!GetFileSizeEx(file.value, &size) || size.QuadPart < 4 || size.QuadPart > maxArchive ||
        !SetFilePointerEx(file.value, start, nullptr, FILE_BEGIN))
        throw std::runtime_error("Cannot read the base model archive for hashing");
    std::vector<unsigned char> bytes(static_cast<std::size_t>(size.QuadPart));
    DWORD read = 0;
    if (!ReadFile(file.value, bytes.data(), static_cast<DWORD>(bytes.size()), &read, nullptr) ||
        read != bytes.size())
        throw std::runtime_error("Truncated base model archive");

    struct Algorithm {
        BCRYPT_ALG_HANDLE handle = nullptr;
        ~Algorithm() { if (handle) BCryptCloseAlgorithmProvider(handle, 0); }
    } algorithm;
    std::array<unsigned char, 32> hash{};
    if (BCryptOpenAlgorithmProvider(&algorithm.handle, BCRYPT_SHA256_ALGORITHM, nullptr, 0) < 0 ||
        BCryptHash(algorithm.handle, nullptr, 0, bytes.data(), static_cast<ULONG>(bytes.size()),
                   hash.data(), static_cast<ULONG>(hash.size())) < 0)
        throw std::runtime_error("Cannot hash the base model archive");
    std::string result;
    constexpr std::string_view digits = "0123456789abcdef";
    for (const auto value : hash) {
        result.push_back(digits[value >> 4]);
        result.push_back(digits[value & 15]);
    }
    return result;
}

template<std::size_t N>
void checkNames(const df::npz::Array& data, const std::array<std::string_view,N>& schema)
{
    if (data.shape!=df::npz::Shape{N}) throw std::runtime_error("Incompatible model schema.");
    for (std::size_t i=0;i<N;++i) {
        if (data.text(i)!=schema[i]) throw std::runtime_error("Incompatible model channel order.");
    }
}

void checkNumbers(const df::npz::Array& numbers)
{
    const auto ids=numbers.values<std::int64_t>({nDrivers});
    for (std::size_t i=0; i<nDrivers;++i)
        if (ids[i]!=firstNumber+std::int64_t(i)) throw std::runtime_error("Incompatible driver numbers.");
}

Model importModel(const fs::path& basePath, const fs::path& reinforcedPath, const Handle& baseFile)
{
    const auto base=df::npz::read(basePath,maxArchive);
    const auto reinforced=df::npz::read(reinforcedPath,maxArchive);
    checkNames(base.at("inputs"),inputNames);
    checkNames(base.at("outputs"),outputNames);
    checkNumbers(base.at("numbers"));
    checkNames(reinforced.at("outputs"),outputNames);
    checkNumbers(reinforced.at("numbers"));
    if (base.at("window").scalar<std::int64_t>()!=window)
        throw std::runtime_error("Incompatible recurrent window.");
    if (!reinforced.at("base").shape.empty() || reinforced.at("base").text()!=sha256(baseFile))
        throw std::runtime_error("The reinforced readout belongs to a different base model archive");
    const std::array<const char*,detail::count> keys{
        "mean","scale","wi","wh","bi","bh","out","bias","out","bias"};
    const df::npz::Shape shapes[]{
        {nInputs},{nInputs},{nDrivers,3*hidden,nInputs},{nDrivers,3*hidden,hidden},
        {nDrivers,3*hidden},{nDrivers,3*hidden},{nDrivers,nOutputs,hidden},{nDrivers,nOutputs},
        {nDrivers,nOutputs,hidden},{nDrivers,nOutputs}};
    std::array<std::vector<float>,detail::count> arrays;
    Model::Parameters parameters;
    for (std::size_t i=0;i<keys.size();++i) {
        arrays[i]=(i<detail::rlOut ? base : reinforced).at(keys[i]).values<float>(shapes[i]);
        parameters[i]=arrays[i];
    }
    return Model::fromParameters(parameters);
}
} // namespace

int wmain(int argc, wchar_t** argv) {
    if (argc != 4) {
        std::cerr << "Usage: import-memory.exe grid_memory.npz grid_reinforced.npz Adelaide.dfai\n";
        return 2;
    }
    try {
        const auto output = fs::absolute(argv[3]);
        if (output.extension() != L".dfai") throw std::runtime_error("Output must have a .dfai extension");
        const auto base = fs::absolute(argv[1]);
        const auto reinforced = fs::absolute(argv[2]);
        Handle baseFile, reinforcedFile;
        lockArchive(baseFile, base);
        lockArchive(reinforcedFile, reinforced);
        const auto model = importModel(base, reinforced, baseFile);
        model.save(output);
        std::wcout << L"Imported 26 Adelaide neural drivers to " << output.native() << L'\n';
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "Adelaide model import failed: " << error.what() << '\n';
        return 1;
    }
}
