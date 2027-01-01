#include "circuit_raster.hpp"

#include <bit>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <bcrypt.h>
#endif

namespace df {
namespace {

struct LearningAlias { std::string_view native, legacy; };

// Match only measured fingerprints. The painted calendar layouts and High Tor
// produce the original IDs directly, including GP1 level-zero kerbs. The two
// authored layouts below differ in the last few bits of route coordinates.
constexpr LearningAlias learningAliases[]{
    // Adelaide street survey, original direction and timing line.
    {"ef6481b510a9c0347f9b3e456f9760a7703f3fa8ccc97754ec7615dc1596b259",
     "309faad744fc548feb3eae795cf7bc34f60ae997dffff86a6559d736a00c75b8"},
    // Sussy Circuit II, base and prepared GP1 variants.
    {"ccdf990f31dcf57bd85b9051dc86eace9c8b604dd37f6d365a74f2d3faff3364",
     "eed9492e31ebf236d065be0a268b137c2357bd85d613b884c057a2ca5919abfe"},
    {"e91b28397c12f7459f96df12716ae3d0dd8099df07c66ddc70078f66e3ee7bde",
     "b8efb35150085c075bed3995890562d4cd905c3506abdd5229ef42142441ca8e"}
};

std::optional<std::string_view> oldKey(std::string_view native)
{
    for (const auto& alias : learningAliases) if (alias.native == native) return alias.legacy;
    return {};
}

#ifdef _WIN32

class LearningFingerprint {
public:
    LearningFingerprint() {
        if (BCryptOpenAlgorithmProvider(&provider_, BCRYPT_SHA256_ALGORITHM, nullptr, 0) < 0) {
            throw std::runtime_error("Cannot open the circuit fingerprint provider.");
        }
        if (BCryptCreateHash(provider_, &handle_, nullptr, 0, nullptr, 0, 0) < 0) {
            BCryptCloseAlgorithmProvider(provider_, 0);
            throw std::runtime_error("Cannot initialize the circuit fingerprint.");
        }
    }
    ~LearningFingerprint() {
        BCryptDestroyHash(handle_);
        BCryptCloseAlgorithmProvider(provider_, 0);
    }
    LearningFingerprint(const LearningFingerprint&) = delete;
    LearningFingerprint& operator=(const LearningFingerprint&) = delete;

    void update(const void* data, std::size_t bytes) {
        if (bytes && BCryptHashData(handle_, static_cast<PUCHAR>(const_cast<void*>(data)),
                                   static_cast<ULONG>(bytes), 0) < 0) {
            throw std::runtime_error("Cannot update the circuit fingerprint.");
        }
    }
    void update(std::string_view ascii) { update(ascii.data(), ascii.size()); }
    std::string finish() const {
        std::array<unsigned char, 32> hash{};
        if (BCryptFinishHash(handle_, hash.data(), static_cast<ULONG>(hash.size()), 0) < 0) {
            throw std::runtime_error("Cannot finish the circuit fingerprint.");
        }
        std::string result;
        result.reserve(hash.size() * 2);
        constexpr std::string_view hex = "0123456789abcdef";
        for (const auto byte : hash) {
            result.push_back(hex[byte >> 4]);
            result.push_back(hex[byte & 15]);
        }
        return result;
    }

private:
    BCRYPT_ALG_HANDLE provider_{};
    BCRYPT_HASH_HANDLE handle_{};
};

struct LayerBytes {
    std::string shape;
    const void* data;
    std::size_t bytes;
};

std::string shape(std::size_t rows, std::optional<std::size_t> columns = {})
{
    return "(" + std::to_string(rows) + "," + (columns ? " " + std::to_string(*columns) : "") + ')';
}

template<class T>
LayerBytes describe(std::string dimensions, const std::vector<T>& layer)
{
    return {std::move(dimensions), layer.data(), layer.size() * sizeof(T)};
}

using circuit_detail::halfBits;
#endif

} // namespace

std::string Circuit::learningKey() const
{
#ifdef _WIN32
    static_assert(std::endian::native == std::endian::little && sizeof(CircuitPoint) == 2 * sizeof(double));
    std::map<std::string, LayerBytes, std::less<>> arrays;
    const auto raster = shape(rows, columns);
    arrays.emplace("cells", describe(raster, cells));
    arrays.emplace("route", describe(route.empty() ? shape(0) : shape(route.size(), 2), route));
    if (!decks.empty()) arrays.emplace("ground", describe(raster, groundCells));
    if (!routeElevations.empty()) arrays.emplace("elevations", describe(shape(routeElevations.size()), routeElevations));
    std::vector<std::uint16_t> bumps, drainage;
    for (const auto& [label, values] : layers) {
        if (adelaide && (label == "bumps" || label == "drainage")) {
            auto& halves = label == "bumps" ? bumps : drainage;
            halves.reserve(values.size());
            for (const auto value : values) halves.push_back(halfBits(value));
            arrays.emplace(label, describe(raster, halves));
        } else arrays.emplace(label, describe(raster, values));
    }
    std::vector<std::array<double, 5>> patches;
    if (!kerbs.empty()) {
        patches.reserve(kerbs.size() + 1);
        patches.push_back({1.05, 0.76, 0.020, 0.38, 0.16});
        for (const auto& patch : kerbs) {
            patches.push_back({patch.center.x, patch.center.y, patch.forward.x, patch.forward.y, double(patch.side)});
        }
        arrays.emplace("kerbs", describe(shape(patches.size(), 5), patches));
    }
    LearningFingerprint hash;
    for (const auto& [label, layer] : arrays) {
        hash.update(label);
        hash.update(layer.shape);
        hash.update(layer.data, layer.bytes);
    }
    return hash.finish();
#else
    throw std::runtime_error("Circuit learning fingerprints require Windows CNG.");
#endif
}

std::optional<std::string> Circuit::legacyLearningKey() const
{
    if (const auto alias = oldKey(learningKey())) return std::string(*alias);
    return {};
}

bool Circuit::matchesLearningKey(std::string_view recorded) const
{
    const auto native = learningKey();
    if (native == recorded) return true;
    const auto alias = oldKey(native);
    return alias && *alias == recorded;
}

} // namespace df
