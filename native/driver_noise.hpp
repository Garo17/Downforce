#pragma once

#include "race.hpp"
#include "random_stream.hpp"
#include <algorithm>
#include <limits>

namespace df::drivers {

// Wildcat RandomLehmer::rand32, specialised for 32-bit words only.
// Original implementation credit retained from Math/Random/RandomLehmer.hpp:
// https://www.youtube.com/watch?v=ZZY9YE7rZJw (16:09).
struct RandomLehmer {
    static constexpr std::uint32_t step=0xe120fc15u;
    std::uint32_t state;

    constexpr std::uint32_t rand32() {
        state+=step;
        auto v=std::uint64_t(state)*0x4a39b70du;
        v=std::uint64_t(std::uint32_t((v>>32)^v))*0x12fad5c9u;
        return std::uint32_t((v>>32)^v);
    }

    // Keep the same 53-bit conversion and amplitude as RandomStream::uniform.
    double variation() {
        const auto hi=rand32()>>5;
        const auto lo=rand32()>>6;
        return -.05+.1*((hi*67108864.+lo)*0x1p-53);
    }
};

enum class Channel : unsigned { memory, pedals, wheel, controls, traffic, lateralTraffic };

// Stable addresses let each driver seek directly to any interval. Skipped
// decisions, recovery and worker scheduling cannot consume another row.
// Reserve 384 words per driver, 32 drivers per interval (>24 h at 120 Hz).
inline RandomLehmer noiseStream(std::uint64_t seed,Channel channel,unsigned interval) {
    constexpr unsigned offsets[]{0,256,288,304,320,336};
    const auto race=std::uint32_t(seed>>5);
    const auto driver=std::uint32_t(seed&31);
    const auto word=(interval*32u+driver)*384u+offsets[unsigned(channel)];
    return {RandomLehmer{race}.rand32()+word*RandomLehmer::step};
}

template<std::size_t Width>
struct DriverNoise {
    unsigned interval=std::numeric_limits<unsigned>::max();
    std::array<std::array<double,Width>,2> rows{};
    DriverRng rng=DriverRng::lehmer;

    void apply(unsigned tick,std::uint64_t seed,Channel channel,std::span<double> values,
               std::initializer_list<int> fixed={}) {
        const unsigned at=tick+unsigned(seed%36), key=at/36;
        const auto id=unsigned(channel);
        auto generate=[&](unsigned position) {
            // Traffic shares a row between one, three and five inputs.
            const auto n=channel==Channel::traffic ? std::size_t{5} : values.size();
            constexpr unsigned capacity[]{128,16,8,8,8,8};
            if (n>Width || n>capacity[id]) throw std::logic_error("Driver noise row too wide.");
            auto& row=rows[position&1];
            if (rng==DriverRng::lehmer) {
                auto random=noiseStream(seed,channel,position);
                for (std::size_t i=0;i<n;++i) row[i]=random.variation();
            } else {
                constexpr const char* keys[]{"memory","pedals","wheel","controls","traffic","lateral_traffic"};
                RandomStream random(std::to_string(seed)+"/"+keys[id]+"/"+std::to_string(position));
                for (std::size_t i=0;i<n;++i) row[i]=random.uniform(-.05,.05);
            }
        };
        if (key!=interval) {
            if (interval==std::numeric_limits<unsigned>::max() || key!=interval+1) generate(key);
            generate(key+1);
            interval=key;
        }
        const auto& start=rows[key&1];
        const auto& end=rows[(key+1)&1];
        const double f=(at%36)/36.,blend=f*f*(3-2*f);
        for (int i=0;i<int(values.size());++i)
            if (std::find(fixed.begin(),fixed.end(),i)==fixed.end())
                values[i]*=1+start[i]+blend*(end[i]-start[i]);
    }
};

} // namespace df::drivers
