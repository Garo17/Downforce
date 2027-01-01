#pragma once
#include <array>
#include <bit>
#include <cstdint>
#include <span>
#include <stdexcept>
#include <string_view>
#include <utility>

namespace df {
// Compatible with the original game's MT19937 integer and UTF-8 string seeds.
// Stream state belongs to its caller. A new driver never consumes a rival's noise.
class RandomStream {
    std::array<std::uint32_t,624> state_{};
    unsigned at_=624;
    void initialize(std::span<const std::uint32_t> key);
public:
    explicit RandomStream(std::uint64_t value);
    explicit RandomStream(std::string_view text);
    std::uint32_t word();
    double unit() {
        const auto first=word()>>5;
        const auto second=word()>>6;
        return (first*67108864.+second)/9007199254740992.;
    }
    double uniform(double low, double high) { return low+(high-low)*unit(); }
    unsigned below(unsigned n) {
        if (!n) throw std::invalid_argument("Empty random selection.");
        const unsigned shift=32-std::bit_width(n);
        unsigned x;
        do { x=word()>>shift; } while (x>=n);
        return x;
    }
    template<class Collection> void shuffle(Collection& values) {
        for (auto n=values.size();n>1;--n) std::swap(values[n-1],values[below(static_cast<unsigned>(n))]);
    }
};
} // namespace df
