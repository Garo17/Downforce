#pragma once

#include "audio.hpp"

namespace df {

struct TyreInput {
    double speed, load, lateral, longitudinal, brake;
    double water = 0, wear = 0;
    bool offRoad = false, aquaplaning = false;
};

TyreSound tyreSound(std::size_t corner, const TyreInput& input, bool cockpit);

class TyreVoice {
public:
    // A nearby listener hears the left and right patches separately. A distant
    // microphone receives a mono source before propagation and spatial panning.
    bool render(const TyreSounds& targets, unsigned identity, bool cockpit, bool stereo,
                std::span<float> output);

private:
    struct Corner {
        TyreSound last;
        float hub = 0, tread = 0, end = 0;
        std::uint32_t seed = 0;
        std::array<float, 256> history{};
        unsigned cursor = 0;
        double shortSum = 0, midSum = 0, longSum = 0;
        float noise();
    };
    std::array<Corner, 4> wheels_{};
    bool cockpit_ = false;
};

} // namespace df
