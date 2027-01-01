#pragma once

#include "audio.hpp"
#include "radio.hpp"

#include <chrono>

namespace df {

class Race;
class Weekend;
struct LiveEvent;

struct RaceListener {
    double x = 0, y = 0, z = 0, heading = 0;
    Microphone microphone = Microphone::cockpit;
    std::size_t focus = 0;
};

// Each interactive view owns one adapter. Radio ageing follows elapsed
// listening time rather than the integration clock or the replay speed.
class RaceAudio {
public:
    AudioFrame sample(const Race& race, const RaceListener& listener, bool paused,
                      const Weekend* weekend, const std::shared_ptr<const RadioBank>& bank,
                      double seconds);
    void update(Audio& audio, const Race& race, const RaceListener& listener, bool paused,
                const Weekend* weekend = nullptr);
    void positionReport(const Race& race, std::size_t focus, const Weekend* weekend = nullptr);
    bool finishAgreement(const Weekend& weekend,const std::array<unsigned,2>& before,
                         const std::shared_ptr<const RadioBank>& bank);
    void reset();
    TeamRadio& radio() { return radio_; }
    const TeamRadio& radio() const { return radio_; }

private:
    struct Entry {
        int lap = 0, pace = 1, mixture = 1, tactic = 0, pit = -1, timed = 0, warnedTyres = 0, warnedFuel = 0;
        unsigned invalid = 0;
        std::size_t timedLaps = 0;
        bool finished = false, retired = false, hot = false, injured = false, box = false, sliding = false;
        int request = 0;
        std::string condition, mood, moodCandidate, sentiment;
        double moodAge = 0;
    };
    const Race* race_ = nullptr;
    const Weekend* weekend_ = nullptr;
    unsigned tick_ = 0, eventTick_ = 0, acousticTick_ = 0;
    std::size_t eventsOnTick_ = 0;
    std::size_t focus_ = audioMaxMotors;
    Microphone microphone_ = Microphone::cockpit;
    std::chrono::steady_clock::time_point clock_{};
    std::array<std::shared_ptr<const EngineSound>, audioMaxMotors> profiles_;
    std::array<float, audioMaxMotors> obstruction_{};
    std::array<Entry, 2> entries_;
    TeamRadio radio_;
    bool seeded_ = false, running_ = false, raining_ = false, wet_ = false, paused_ = true;
    double cheers_ = 0, previousWater_ = 0;
    SoundRoom room_;
    std::array<double, 4> bumpStrike_{};
    bool bottomed_ = false;

    void observe(const Race& race, const Weekend* weekend, double seconds);
    void observeRadio(const Race& race, const Weekend* weekend, const LiveEvent& event);
};

} // namespace df
