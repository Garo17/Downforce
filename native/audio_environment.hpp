#pragma once

#include "audio.hpp"

namespace df {

class EnvironmentAudio {
public:
    void render(const AudioFrame& frame, const AudioPreferences& mix, std::span<float> output);
    void silence();

private:
    struct Reflection {
        struct Tap { std::size_t delay = 1; float left = 0, right = 0; };
        std::array<float, 32768> bright{}, dark{};
        std::array<Tap, 19> previous{};
        std::array<float, 17> dry{};
        std::size_t next = 0, dryNext = 0;
        float shallow = 0, deep = 0;
        void render(const AudioFrame& frame, const AudioPreferences& mix, std::span<float> output);
        void clear();
    };
    struct Crowd {
        struct Voice {
            float remaining = 0, length = 0, frequency = 0, phase = 0, pan = 0;
            bool clap = false;
        };
        std::array<Voice, 10> voices{};
        float wait = 0, envelope = 0;
        void sample(EnvironmentAudio& rng, float activity, float cheer, float pan, float clapGain,
                    float cheerGain, float& left, float& right);
    };
    Reflection acoustic_;
    Crowd terrace_;
    std::uint32_t seed_ = 196708;
    float low_ = 0, mid_ = 0, high_ = 0, side_ = 0, phase_ = 0, rotor_ = 0;
    float tailRotor_ = 0, rotorVolume_ = 0;
    float pumpPhase_ = 0, alternatorPhase_ = 0, beltPhase_ = 0, hydraulicPhase_ = 0, rackPhase_ = 0;
    float pumpSpeed_ = 0, accessoryGain_ = 0;
    float rain_ = 0, spray_ = 0, dropL_ = 0, dropR_ = 0, splash_ = 0, bump_ = 0;
    float break_ = 0, blowout_ = 0, debris_ = 0, gunPhase_ = 0, wheelPhase_ = 0, rotorWind_ = 0;

    float noise();
    float chance();
};

} // namespace df
