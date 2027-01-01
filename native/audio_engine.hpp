#pragma once

#include "audio.hpp"
#include "powertrain.hpp"

namespace df {

struct EnginePressure {
    float left = 0, right = 0, intake = 0, metal = 0;
};

struct EngineStrokes;

struct EngineSound {
    static constexpr int phaseSamples = 1024;
    static constexpr int pulseFrames = audioSampleRate * 22 / 1000;
    static constexpr int valveFrames = audioSampleRate * 8 / 1000;
    static constexpr int firstRpm = 1000, stepRpm = 250, lastRpm = 17000;
    static constexpr int rows = (lastRpm - firstRpm) / stepRpm + 1;
    using Cycle = std::array<EnginePressure, phaseSamples>;
    explicit EngineSound(const EngineGeometry& source);
    ~EngineSound();

    const EngineGeometry geometry;
    std::vector<Cycle> cycles;
    std::array<std::array<float, pulseFrames>, 4> exhaust{};
    std::array<float, 16> firingPhase{};
    std::unique_ptr<const EngineStrokes> strokes;
    bool matches(const EngineGeometry& source) const;
    float missedExhaust(std::uint32_t cylinders, float phase, float rpm, float bankBias) const;
};

// Each firing starts a pressure response that can ring into the next block.
class EngineStrokeVoice {
public:
    void reset(unsigned identity);
    void render(const EngineSound& sound, const Motor& motor, float rpm, float pitch, bool exterior, bool trackside);
    EnginePressure at(std::size_t frame) const;

private:
    // A 4 m primary (the geometry limit) delays the impulse by under 8 ms.
    static constexpr auto frames = audioBlockFrames + EngineSound::pulseFrames + audioSampleRate * 8 / 1000;
    std::array<std::array<float, frames>, 4> pressure_{};
    float phase_ = 0, rpm_ = 0, load_ = 0, airbox_ = 0, wander_ = 0;
    float limiterAge_ = 0, shift_ = 0, overrun_ = 0;
    int gear_ = 0;
    bool started_ = false, blip_ = false, hot_ = false;
    std::uint32_t random_ = 1;

    float noise();
};

class EngineRoar {
public:
    EngineRoar();
    void render(const AudioFrame& frame, const std::array<float, audioMaxMotors>& passingGains,
                float level, float bedGain, std::span<float> mix);
    void silence();

private:
    static constexpr int pulseFrames = audioSampleRate * 8 / 1000 + 1;
    // Up to three primary lengths plus two collector lengths at the lowest Doppler ratio.
    static constexpr int frames = audioBlockFrames + pulseFrames + audioSampleRate / 20 + 1;
    using Pulse = std::array<float, pulseFrames>;

    struct Voice {
        std::shared_ptr<const EngineSound> profile;
        float phase = 0, rate = 0, pitch = 1, left = 0, right = 0, shade = 0;
    };
    const Pulse near_, far_;
    std::array<Voice, audioMaxMotors> voices_{};
    std::array<std::array<float, frames>, 2> pressure_{};
    std::uint32_t random_ = 1989;

    void emit(float at, float left, float right, float shade);
    void renderVoice(Voice& voice, const Motor* motor, float diffuseGain, float passingGain);
};

} // namespace df
