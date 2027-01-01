#pragma once

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <numbers>
#include <span>
#include <type_traits>

#if defined(_MSC_VER) && defined(_M_X64)
#include <intrin.h>
#endif

namespace df::research {

// Bit streams used by the original PCG64 research scripts. Keep them isolated
// from the per-driver MT19937 streams and the active simulation RNG.
class EvolutionStream {
public:
    explicit EvolutionStream(std::uint32_t seed) : EvolutionStream(std::span(&seed, 1)) {}

    explicit EvolutionStream(std::span<const std::uint32_t> entropy)
    {
        constexpr auto a = std::uint32_t{0x931e8875};
        constexpr auto b = std::uint32_t{0x58f38ded};
        std::uint32_t hash = 0x43b0d7e5;
        auto scramble = [&](std::uint32_t value) {
            value ^= hash;
            hash *= a;
            value *= hash;
            return value ^ (value >> 16);
        };
        std::array<std::uint32_t, 4> pool{};
        for (std::size_t i = 0; i < pool.size(); ++i) pool[i] = scramble(i < entropy.size() ? entropy[i] : 0);
        for (std::size_t i = 0; i < pool.size(); ++i) {
            for (std::size_t j = 0; j < pool.size(); ++j) {
                if (i == j) continue;
                auto value = pool[j] * 0xca01f9ddu - scramble(pool[i]) * 0x4973f715u;
                pool[j] = value ^ (value >> 16);
            }
        }
        for (std::size_t i = pool.size(); i < entropy.size(); ++i) {
            for (auto& word : pool) {
                auto value = word * 0xca01f9ddu - scramble(entropy[i]) * 0x4973f715u;
                word = value ^ (value >> 16);
            }
        }
        hash = 0x8b51f9dd;
        std::array<std::uint32_t, 8> words{};
        for (std::size_t i = 0; i < words.size(); ++i) {
            auto value = pool[i % pool.size()] ^ hash;
            hash *= b;
            value *= hash;
            words[i] = value ^ (value >> 16);
        }
        auto pair = [&](int i) { return std::uint64_t(words[2*i+1]) << 32 | words[2*i]; };
        advanceHigh_ = (pair(2) << 1) | (pair(3) >> 63);
        advanceLow_ = (pair(3) << 1) | 1;
        low_ = advanceLow_ + pair(1);
        high_ = advanceHigh_ + pair(0) + (low_ < advanceLow_);
        advance();
    }

    std::uint64_t next64()
    {
        advance();
        return std::rotr(high_ ^ low_, int(high_ >> 58));
    }

    std::uint32_t next32()
    {
        if (hasHigh_) {
            hasHigh_ = false;
            return savedHigh_;
        }
        const auto value = next64();
        savedHigh_ = static_cast<std::uint32_t>(value >> 32);
        hasHigh_ = true;
        return static_cast<std::uint32_t>(value);
    }

    unsigned interval(unsigned maximum)
    {
        if (maximum == 0) return 0;
        const auto mask = maximum | (0xffffffffu >> (32 - std::bit_width(maximum)));
        unsigned value;
        do { value = next32() & mask; } while (value > maximum);
        return value;
    }

    double unit() { return static_cast<double>(next64() >> 11) * 0x1p-53; }

    template<class T> T normal()
    {
        constexpr bool single = std::is_same_v<T, float>;
        constexpr std::uint64_t mask = single ? 0x7fffff : 0xfffffffffffff;
        constexpr double radius = 3.6541528853610087963519472518;
        constexpr double inverseRadius = 0.27366123732975827203338247596;
        struct Table {
            std::array<T, 256> width{}, density{};
            std::array<std::uint64_t, 256> threshold{};
            Table()
            {
                constexpr auto span = double(mask + 1);
                const double edge = std::exp(-.5 * radius * radius);
                const double volume = radius * edge + std::sqrt(std::numbers::pi / 2.) * std::erfc(radius / std::sqrt(2.));
                double previous = radius;
                width[0] = T((volume / edge) / span);
                const auto integerLimit = [](double value) {
                    return static_cast<std::uint64_t>(single ? std::round(value) : value);
                };
                threshold[0] = integerLimit(radius / (volume / edge) * span);
                width[255] = T(radius / span);
                density[0] = 1;
                density[255] = T(edge);
                for (int i = 254; i >= 1; --i) {
                    const double x = std::sqrt(-2. * std::log(volume / previous + std::exp(-.5 * previous * previous)));
                    threshold[i+1] = integerLimit(span * x / previous);
                    width[i] = T(x / span);
                    density[i] = T(std::exp(-.5 * x * x));
                    previous = x;
                }
            }
        };
        static const Table table;
        auto uniform = [&]() -> T {
            if constexpr (single) return T(next32() >> 8) / T(1u << 24);
            else return T(next64() >> 11) / T(std::uint64_t{1} << 53);
        };
        for (;;) {
            const std::uint64_t bits = single ? next32() : next64();
            const auto column = bits & 255;
            const auto magnitude = (bits >> 9) & mask;
            const T value = (bits & 256 ? -1 : 1) * T(magnitude) * table.width[column];
            if (magnitude < table.threshold[column]) return value;
            if (column == 0) {
                for (;;) {
                    const T x = -T(inverseRadius) * std::log1p(-uniform());
                    const T y = -std::log1p(-uniform());
                    if (y + y > x * x) return magnitude & 256 ? -(T(radius) + x) : T(radius) + x;
                }
            }
            const auto density = table.density[column];
            if ((table.density[column - 1] - density) * uniform() + density < std::exp(-.5 * value * value)) return value;
        }
    }

    double normal(double mean, double deviation) { return mean + deviation * normal<double>(); }

private:
    std::uint64_t high_ = 0, low_ = 0, advanceHigh_ = 0, advanceLow_ = 0;
    std::uint32_t savedHigh_ = 0;
    bool hasHigh_ = false;

    void advance()
    {
        constexpr std::uint64_t multiplierHigh = 2549297995355413924ull;
        constexpr std::uint64_t multiplierLow = 4865540595714422341ull;
        std::uint64_t upper, lower;
#if defined(_MSC_VER) && defined(_M_X64)
        lower = _umul128(low_, multiplierLow, &upper);
#else
        const auto product = static_cast<__uint128_t>(low_) * multiplierLow;
        upper = static_cast<std::uint64_t>(product >> 64);
        lower = static_cast<std::uint64_t>(product);
#endif
        high_ = high_ * multiplierLow + low_ * multiplierHigh + upper + advanceHigh_;
        low_ = lower + advanceLow_;
        high_ += low_ < lower;
    }
};

} // namespace df::research
