#pragma once

#include "audio.hpp"
#include "powertrain.hpp"

#include <deque>
#include <optional>

namespace df {

enum class SoundLabTab {
    engine, chassis, drivetrain, airflow, crash, weather, pits, crowd, radio, acoustics, ignition, failures, tyres, count
};
enum class SoundLabTurbo { off, small, race, large };

class SoundLab {
public:
    struct BoostSample {double seconds,throttle,boost;};
    static constexpr double boostWindow=4;
    SoundLab();
    void open(std::optional<EngineGeometry> fitted = {}, SoundLabTurbo turbo = SoundLabTurbo::off);
    void selectTab(SoundLabTab tab);
    void nextTab();
    void choose(int index);
    void stepPreset(int direction);
    void play();
    void compare();
    void stop();
    void cycleMicrophone();
    void setThrottle(double pedal);
    void hold();
    void tune(double litres, int redline, double headers);
    void resetTuning();
    void toggleTurbo();
    void setTurbo(SoundLabTurbo turbo);
    void isolateTurbo();
    void referenceFailure();
    void fit();
    const std::optional<EngineGeometry>& fitted() const { return fitted_; }
    SoundLabTurbo fittedTurbo() const { return fittedTurbo_; }
    void setLevel(Audio& audio, AudioLayer layer, float level) const;
    void resetLevels(Audio& audio) const;
    void resetLevels(AudioPreferences& preferences) const;

    AudioFrame sample(double seconds, bool fullThrottle = false,
                      const std::shared_ptr<const RadioBank>& bank = {});
    void update(Audio& audio, double seconds, bool fullThrottle = false, bool muted = false);

    SoundLabTab tab() const { return tab_; }
    std::string_view title() const;
    int preset() const { return preset_; }
    std::string_view presetName() const;
    std::span<const std::string_view> presets() const;
    std::span<const AudioLayer> layers() const;
    bool running() const { return run_ != Run::idle; }
    bool looping() const { return run_ == Run::loop; }
    bool holding() const { return hold_; }
    bool turboView() const { return turboView_; }
    bool turboOnly() const { return turboOnly_; }
    bool cleanReference() const { return failureReference_; }
    Microphone microphone() const { return mic_; }
    const EngineGeometry& geometry() const;
    SoundLabTurbo turbo() const;
    double rpm() const { return rpm_; }
    double speed() const { return speed_; }
    double throttle() const { return pedal_; }
    double seconds() const { return elapsed_; }
    double pressure() const { return turboState_.pressure; }
    double boostBar() const;
    double targetBoostBar() const;
    const auto& boostHistory() const {return boostHistory_;}
    double wastegate() const { return turboState_.gate; }
    double flutter() const { return turboState_.flutter; }
    double turbineRpm() const;
    const RadioTransmission* transmission() const { return transmission_.get(); }

private:
    enum class Run { idle, sweep, loop, compare };
    std::array<EngineGeometry, 8> engines_;
    std::array<SoundLabTurbo, 8> turbos_{};
    std::array<bool, 8> turboTested_{};
    std::array<std::shared_ptr<const EngineSound>, 8> profiles_{};
    std::optional<EngineGeometry> fitted_;
    SoundLabTurbo fittedTurbo_ = SoundLabTurbo::off;
    SoundLabTab tab_ = SoundLabTab::engine;
    int engine_ = static_cast<int>(EngineFamily::v12), preset_ = 0;
    int lastChapter_ = -1;
    unsigned identity_ = 1;
    std::uint64_t serial_ = 0;
    double elapsed_ = 0, lastChapterTime_ = 0, rpm_ = 1800, speed_ = 0, pedal_ = 0, trim_ = 0;
    std::optional<int> previousGear_;
    Run run_ = Run::idle;
    Microphone mic_ = Microphone::chase;
    TurboState turboState_;
    double boostClock_=0;
    std::deque<BoostSample> boostHistory_;
    bool hold_ = false, turboView_ = false, turboOnly_ = false, failureReference_ = false, flush_ = true;
    std::shared_ptr<const RadioTransmission> transmission_;

    void restart(Run run);
    void clearBoostHistory();
    void recordBoost(double seconds);
    double span() const;
    void engine(AudioFrame& frame, double delta, bool fullThrottle, int chapter, double time);
    void rig(AudioFrame& frame, int chapter, double time, double prior, bool entered,
             const std::shared_ptr<const RadioBank>& bank);
    std::shared_ptr<const EngineSound> profile(int index);
};

} // namespace df
