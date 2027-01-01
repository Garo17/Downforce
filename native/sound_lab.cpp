#include "sound_lab.hpp"

#include "audio_engine.hpp"
#include "radio.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace df {
namespace {

using T = SoundLabTab;
using L = AudioLayer;
constexpr std::array<std::string_view, 8> names[] = {
    {"Inline-4", "Inline-6", "V6", "V8", "V10", "V12", "Flat-12", "H16"},
    {"CORNER", "LOCK-UP", "WHEELSPIN", "BUMPS", "GRASS", "RAIN", "PUNCTURE", "DAMAGE"},
    {"LAUNCH", "UPSHIFT", "OVERRUN", "DOWNSHIFT", "HAIRPIN", "SLIP", "REVERSE", "VALVES"},
    {"RUN-UP", "CROSSWIND", "BARE CAR", "HIGH WING", "LOW WINGS", "WAKE", "HELMET", "RATTLES"},
    {"TAP", "WHEELS", "SCRAPE", "REAR HIT", "CRUMPLE", "BARRIER", "DEBRIS", "REBOUND"},
    {"DRIZZLE", "DOWNPOUR", "VISOR", "SPRAY", "PUDDLES", "AQUAPLANE", "TRAFFIC", "DRYING LINE"},
    {"ENTRY", "QUEUE", "WHEELS OFF", "WHEELS ON", "FUEL", "REPAIR", "RELEASE", "GARAGE"},
    {"BANK", "GRID", "LIGHTS OUT", "FLYBY", "OVERTAKE", "APPLAUSE", "CHEQUERED", "RAIN"},
    {"CHECK", "CAR 07", "CAR 08", "PUSH", "RAIN", "BOX", "CREW", "RELEASE"},
    {"OPEN FIELD", "LEFT WALL", "GRANDSTAND", "PIT STRAIGHT", "ADELAIDE", "UNDERPASS", "TUNNEL", "HILLSIDE"},
    {"INLINE-4", "INLINE-6", "V6", "V8", "V10", "V12", "FLAT-12", "H16"},
    {"BEARING", "VALVES", "EXHAUST", "STEAM", "CLUTCH", "BRAKES", "SUSPENSION", "SEIZURE"},
    {"SLOW LEAK", "PUNCTURE", "FLAP", "CORNER", "RIM", "PIT STOP", "FRONT BURST", "REAR BURST"},
};
constexpr std::array<std::string_view, 8> turboPresets{
    "SPOOL", "BOOST", "WASTEGATE", "LIFT", "RECOVERY", "UPSHIFTS", "REAPPLY", "COAST"
};
constexpr std::array<std::string_view, static_cast<std::size_t>(T::count)> titles{
    "Engine", "Chassis", "Drivetrain", "Airflow", "Crash", "Weather", "Pits", "Crowd", "Radio",
    "Acoustics", "Ignition", "Failures", "Tyres"
};
constexpr L engineLayers[]{L::exhaust, L::intake, L::mechanics};
constexpr L chassisLayers[]{L::tyres, L::brakes, L::suspension};
constexpr L drivetrainLayers[]{L::gearbox, L::clutch, L::differential, L::mechanics};
constexpr L airflowLayers[]{L::wind, L::aero, L::buffeting, L::cockpit};
constexpr L crashLayers[]{L::impact, L::crumple, L::scrape, L::debris};
constexpr L weatherLayers[]{L::rain, L::visor, L::spray, L::splash};
constexpr L pitLayers[]{L::lane, L::wheels, L::service, L::garage};
constexpr L crowdLayers[]{L::crowd, L::cheers, L::claps, L::trackside};
constexpr L radioLayers[]{L::engineer, L::driver, L::crew, L::radioStatic};
constexpr L acousticLayers[]{L::direct, L::walls, L::structures, L::echoes};
constexpr L ignitionLayers[]{L::electrics, L::starter, L::firing, L::rundown};
constexpr L failureLayers[]{L::internals, L::leaks, L::runningGear, L::breakdown};
constexpr L tyresLayers[]{L::airLoss, L::carcass, L::rim, L::blowout};
constexpr L turboLayers[]{L::spool, L::boost, L::wastegate, L::flutter};
constexpr std::span<const L> faders[]{
    engineLayers, chassisLayers, drivetrainLayers, airflowLayers, crashLayers, weatherLayers, pitLayers,
    crowdLayers, radioLayers, acousticLayers, ignitionLayers, failureLayers, tyresLayers,
};

struct Point {
    double time, rpm, gas;
    int gear;
};
struct Roller { double rpm, gas, speed; int gear; };
constexpr Point pull[] = {{0,1800,0,1}, {.72,1800,0,1}, {1.05,3300,1,1}, {3.10,10350,1,2},
    {3.21,7320,1,2}, {4.95,10400,1,3}, {5.06,7900,1,3}, {7.04,10480,1,3}, {7.16,10420,0,3},
    {8.22,6860,0,2}, {8.33,9040,.44,2}, {8.45,8760,0,2}, {9.43,6070,0,1}, {9.54,8580,.4,1},
    {9.66,8210,0,1}, {11.42,1800,0,1}, {12,1800,0,1}};
constexpr Point turboPull[] = {{0,1800,0,1}, {.36,1800,0,1}, {.60,2400,.44,1}, {1.70,4400,.63,1},
    {3,6100,.72,1}, {3.24,6200,1,1}, {6,9850,1,1}, {9,10000,1,1}, {9.04,9950,0,1}, {10.20,7700,0,1},
    {12,4950,0,1}, {12.08,5020,1,1}, {15,10000,1,2}, {15.12,7070,1,2}, {16.88,10000,1,3},
    {17,7600,1,3}, {18,9620,1,3}, {18.04,9580,0,3}, {18.84,7960,0,3}, {18.92,8000,1,3},
    {21,10100,1,3}, {21.04,10080,0,3}, {22.40,6200,0,3}, {23.84,1800,0,3}, {24,1800,0,3}};
constexpr double speeds[] = {0, 29, 41, 54};

Roller at(std::span<const Point> sequence, double time) {
    const auto it = std::ranges::upper_bound(sequence, time, {}, &Point::time);
    const auto& last = it == sequence.end() ? sequence.back() : *it;
    const auto& first = it == sequence.end() ? sequence[sequence.size() - 2] : *(it - 1);
    const double part = std::clamp((time - first.time) / (last.time - first.time), 0., 1.);
    const double rpm = std::lerp(first.rpm, last.rpm, part);
    return {rpm, std::lerp(first.gas, last.gas, part), rpm * speeds[first.gear] / 10500, first.gear};
}

std::optional<TurboSpec> turboUnit(SoundLabTurbo part) {
    switch (part) {
    case SoundLabTurbo::small: return TurboSpec{.80, .18, 141000};
    case SoundLabTurbo::race: return TurboSpec{1.6, .42, 119000};
    case SoundLabTurbo::large: return TurboSpec{2.4, .86, 98800};
    case SoundLabTurbo::off: return {};
    }
    return {};
}

std::uint64_t mask(std::span<const AudioLayer> layers) {
    std::uint64_t result = 0;
    for (const auto layer : layers) result |= std::uint64_t{1} << static_cast<unsigned>(layer);
    return result;
}

} // namespace

SoundLab::SoundLab() { open(); }

void SoundLab::open(std::optional<EngineGeometry> fitted, SoundLabTurbo turbo) {
    for (std::size_t i = 0; i < engines_.size(); ++i) engines_[i] = engineGeometry(static_cast<EngineFamily>(i));
    profiles_.fill({});
    turbos_.fill(SoundLabTurbo::off);
    turboTested_.fill(false);
    fitted_ = std::move(fitted);
    fittedTurbo_ = fitted_ ? turbo : SoundLabTurbo::off;
    engine_ = fitted_ ? static_cast<int>(fitted_->family) : static_cast<int>(EngineFamily::v12);
    auto& engine = engines_.at(static_cast<std::size_t>(engine_));
    if (fitted_) engine = *fitted_;
    turbos_[engine_] = fittedTurbo_;
    turboTested_[engine_] = fittedTurbo_ != SoundLabTurbo::off;
    selectTab(T::engine);
}

void SoundLab::selectTab(SoundLabTab tab) {
    if (static_cast<unsigned>(tab) >= static_cast<unsigned>(T::count)) return;
    tab_ = tab;
    preset_ = tab == T::engine ? engine_ : 0;
    trim_ = pedal_ = speed_ = 0;
    rpm_ = tab == T::engine ? geometry().idleRpm : 0;
    mic_ = tab == T::airflow || tab == T::weather ? Microphone::cockpit : Microphone::chase;
    hold_ = turboView_ = turboOnly_ = failureReference_ = false;
    clearBoostHistory();
    restart(Run::idle);
}

void SoundLab::nextTab() {
    selectTab(static_cast<T>((static_cast<unsigned>(tab_) + 1) % static_cast<unsigned>(T::count)));
}

void SoundLab::restart(Run run) {
    run_ = run;
    elapsed_ = 0;
    lastChapterTime_ = 0;
    lastChapter_ = -1;
    turboState_ = {};
    previousGear_.reset();
    ++identity_;
    transmission_.reset();
    flush_ = true;
}

void SoundLab::choose(int index) {
    if (index < 0 || index >= 8) return;
    if (tab_ == T::engine) {
        engine_ = preset_ = index;
        clearBoostHistory();
        const bool held = hold_;
        restart(Run::idle);
        rpm_ = held ? 6000 : geometry().idleRpm;
        hold_ = held;
        if (turboView_ && !turboTested_[engine_]) setTurbo(SoundLabTurbo::race);
    } else if (preset_ == index && run_ == Run::loop) {
        stop();
    } else {
        preset_ = index;
        restart(Run::loop);
    }
}

void SoundLab::stepPreset(int direction) {
    if (direction == 0) return;
    choose((preset_ + (direction > 0 ? 1 : 7)) % 8);
}

void SoundLab::play() {
    hold_ = false;
    if (running()) stop();
    else {
        clearBoostHistory();
        restart(Run::sweep);
    }
}

void SoundLab::compare() {
    if (tab_ != T::engine || turboView_) return;
    hold_ = false;
    trim_ = 0;
    if (run_ == Run::compare) stop();
    else restart(Run::compare);
}

void SoundLab::stop() {
    restart(Run::idle);
    hold_ = false;
    speed_ = 0;
    pedal_ = 0;
    rpm_ = tab_ == T::engine ? geometry().idleRpm : 0;
}

void SoundLab::cycleMicrophone() {
    if (tab_ == T::crowd || tab_ == T::acoustics) {
        if (mic_ == Microphone::cockpit) mic_ = Microphone::chase;
        else if (mic_ == Microphone::chase) mic_ = Microphone::trackside;
        else if (mic_ == Microphone::trackside) mic_ = Microphone::grandstand;
        else mic_ = Microphone::cockpit;
    } else {
        mic_ = mic_ == Microphone::cockpit ? Microphone::chase : Microphone::cockpit;
    }
}

void SoundLab::setThrottle(double pedal) {
    if (tab_ != T::engine || !std::isfinite(pedal)) return;
    if (running()) stop();
    trim_ = std::clamp(pedal, 0., 1.);
}

void SoundLab::hold() {
    if (tab_ == T::engine) {
        const bool enable = !hold_;
        stop();
        hold_ = enable;
        rpm_ = hold_ ? 6000 : geometry().idleRpm;
    }
}

void SoundLab::tune(double litres, int redline, double headers) {
    if (tab_ != T::engine) return;
    if (!std::isfinite(litres) || !std::isfinite(headers) || litres < 1.5 || litres > 4.5
        || redline < 7000 || redline > 17000 || headers < .7 || headers > 1.3) {
        throw std::invalid_argument("Engine tuning outside Sound Lab limits");
    }
    if (run_ == Run::compare) stop();
    auto base = engineGeometry(geometry().family);
    base.litres = litres;
    base.redlineRpm = redline;
    for (auto& pipe : base.headers) pipe *= headers;
    engines_[engine_] = base;
    profiles_[engine_].reset();
    rpm_ = std::min(rpm_, static_cast<double>(redline));
}

void SoundLab::resetTuning() {
    if (tab_ == T::engine) {
        engines_[engine_] = engineGeometry(geometry().family);
        profiles_[engine_].reset();
        stop();
    }
}

void SoundLab::toggleTurbo() {
    if (tab_ != T::engine) return;
    const bool show = !turboView_;
    stop();
    turboView_ = show;
    clearBoostHistory();
    turboOnly_ = false;
    if (show && !turboTested_[engine_]) setTurbo(SoundLabTurbo::race);
}

void SoundLab::setTurbo(SoundLabTurbo part) {
    if (tab_ != T::engine) return;
    turbos_[engine_] = part;
    turboTested_[engine_] = true;
    turboState_ = {};
    clearBoostHistory();
    if (part == SoundLabTurbo::off) turboOnly_ = false;
}

void SoundLab::isolateTurbo() {
    if (turboView_ && turbo() != SoundLabTurbo::off) turboOnly_ = !turboOnly_;
}

void SoundLab::referenceFailure() {
    if (tab_ == T::failures) failureReference_ = !failureReference_;
}

void SoundLab::fit() {
    if (tab_ != T::engine) return;
    const auto& selected = geometry();
    const auto part = turbo();
    if (fitted_ && fittedTurbo_ == part && makeEngineSound(*fitted_)->matches(selected)) {
        fitted_.reset();
        fittedTurbo_ = SoundLabTurbo::off;
    } else {
        fitted_ = selected;
        fittedTurbo_ = part;
    }
}

void SoundLab::setLevel(Audio& audio, AudioLayer layer, float level) const {
    auto preferences = audio.preferences();
    preferences.set(layer, level);
    audio.setPreferences(preferences);
}

void SoundLab::resetLevels(AudioPreferences& preferences) const {
    for (const auto layer : layers()) preferences.set(layer, 1);
}

void SoundLab::resetLevels(Audio& audio) const {
    auto preferences = audio.preferences();
    resetLevels(preferences);
    audio.setPreferences(preferences);
}

std::string_view SoundLab::title() const {
    return turboView_ ? "Turbocharger" : titles.at(static_cast<std::size_t>(tab_));
}

std::span<const std::string_view> SoundLab::presets() const {
    if (turboView_) return turboPresets;
    return names[static_cast<std::size_t>(tab_)];
}

std::string_view SoundLab::presetName() const {
    return presets()[preset_];
}

std::span<const AudioLayer> SoundLab::layers() const {
    return turboView_ ? std::span<const L>(turboLayers) : faders[static_cast<std::size_t>(tab_)];
}

const EngineGeometry& SoundLab::geometry() const {
    return engines_[engine_];
}

SoundLabTurbo SoundLab::turbo() const {
    return turbos_[engine_];
}

double SoundLab::boostBar() const {
    const auto part = turboUnit(turbo());
    return part ? turboState_.boost(*part) : 0;
}

double SoundLab::targetBoostBar() const {
    const auto part=turboUnit(turbo());
    return part?part->boost:0;
}

void SoundLab::clearBoostHistory() {
    boostClock_=0;
    boostHistory_.clear();
}

void SoundLab::recordBoost(double seconds) {
    if (seconds<=0) return;
    boostClock_+=seconds;
    const BoostSample sample{boostClock_,pedal_,boostBar()};
    if (!boostHistory_.empty() && std::floor(boostHistory_.back().seconds*120)==std::floor(boostClock_*120))
        boostHistory_.back()=sample;
    else boostHistory_.push_back(sample);
    while (boostHistory_.front().seconds<boostClock_-boostWindow) boostHistory_.pop_front();
}

double SoundLab::turbineRpm() const {
    const auto part = turboUnit(turbo());
    return part ? turboState_.rpm(*part) : 0;
}

std::shared_ptr<const EngineSound> SoundLab::profile(int index) {
    auto& prepared = profiles_.at(static_cast<std::size_t>(index));
    if (!prepared) prepared = makeEngineSound(engines_[index]);
    return prepared;
}

double SoundLab::span() const {
    if (tab_ == T::ignition) return 6;
    if (tab_ == T::failures || tab_ == T::tyres) return 5;
    if (tab_ != T::engine || turboView_) return 3;
    return run_ == Run::compare ? 4 : 12;
}

void SoundLab::engine(AudioFrame& frame, double delta, bool fullThrottle, int chapter, double time) {
    if (run_ == Run::compare) engine_ = preset_ = chapter;
    const auto& spec = geometry();
    const auto adjust = [&](double common) {
        return std::lerp(static_cast<double>(spec.idleRpm), static_cast<double>(spec.redlineRpm),
                         std::clamp((common - 1800) / 8700., 0., 1.));
    };
    Roller sample{rpm_, fullThrottle ? 1. : trim_, 0, 0};
    if (run_ == Run::compare) {
        const double limit = spec.redlineRpm;
        const double idle = spec.idleRpm;
        const Point comparePoints[] = {{0,idle,0,1},{.16,idle,0,1},{.32,idle+600,.72,1},{.88,6000,.72,1},
            {1.52,6000,.72,1},{1.68,6000,1,1},{2.60,limit,1,1},{2.72,limit,1,2},{2.84,limit*.72,1,2},
            {3.20,limit*.90,1,2},{3.28,limit*.90,0,2},{3.92,idle,0,2},{4,idle,0,2}};
        sample = at(comparePoints, time);
    } else if (running()) {
        sample = turboView_ ? at(turboPull, elapsed_) : at(pull, elapsed_);
        sample.rpm = adjust(sample.rpm);
    } else if (hold_) {
        sample.rpm = 6000;
        sample.gas = fullThrottle ? 1. : trim_ > 0 ? trim_ : .72;
    } else {
        const double target = adjust(1800 + 8700 * sample.gas);
        sample.rpm = std::lerp(rpm_, target, 1 - std::exp(-delta * (target > rpm_ ? 3.5 : 2.2)));
    }
    const auto part = turboUnit(turbo());
    if (part) {
        const double ratio = std::clamp(sample.rpm / spec.redlineRpm, 0., 1.);
        const int steps = std::max(1, static_cast<int>(std::ceil(delta / .01)));
        for (int i = 0; i < steps; ++i) turboState_.advance(*part, delta / steps, ratio, sample.gas, 0);
    }
    auto& source = frame.motors[0];
    source.rpm = rpm_ = sample.rpm;
    source.speed = speed_ = sample.speed;
    source.gas = pedal_ = sample.gas;
    source.gear = sample.gear;
    source.gain = .90;
    source.identity = identity_;
    source.profile = profile(engine_);
    source.boost = pressure();
    source.turbineRpm = turbineRpm();
    source.wastegate = turboState_.gate;
    source.turboFlutter = turboState_.flutter;
    frame.count = 1;
    frame.engineOn = !turboOnly_;
    frame.isolatedTurbo = turboOnly_;
    frame.layers = mask(engineLayers) | mask(turboLayers) | (std::uint64_t{1} << static_cast<unsigned>(L::direct))
        | (std::uint64_t{1} << static_cast<unsigned>(L::gearbox));
}

AudioFrame SoundLab::sample(double seconds, bool fullThrottle, const std::shared_ptr<const RadioBank>& bank) {
    const double delta = std::isfinite(seconds) ? std::clamp(seconds, 0., .25) : 0.;
    const double chapterSeconds = span();
    bool wrapped = false;
    if (running()) {
        elapsed_ += delta;
        if (looping() && elapsed_ >= chapterSeconds) {
            elapsed_ = std::fmod(elapsed_, chapterSeconds);
            wrapped = true;
        } else {
            const double total = tab_ == T::engine && !turboView_ && run_ == Run::sweep ? 12 : chapterSeconds * 8;
            if (elapsed_ >= total) stop();
        }
    }
    AudioFrame frame;
    frame.microphone = mic_;
    frame.paused = tab_ != T::engine && !running();
    frame.flush = flush_;
    flush_ = false;
    if (frame.paused) return frame;
    const int chapter = looping() ? preset_ : std::min(7, static_cast<int>(elapsed_ / chapterSeconds));
    const double local = std::fmod(elapsed_, chapterSeconds);
    const bool entered = wrapped || chapter != lastChapter_;
    if (entered) ++identity_;
    if (tab_ == T::engine) {
        engine(frame, delta, fullThrottle, chapter, local);
        if (turboView_) recordBoost(delta);
        if (turboView_ && running()) preset_ = chapter;
    } else {
        if (!looping()) preset_ = chapter;
        frame.engineOn = false;
        frame.layers = mask(layers()) | (std::uint64_t{1} << static_cast<unsigned>(L::direct));
        rig(frame, chapter, local, entered ? 0 : lastChapterTime_, entered, bank);
        rpm_ = frame.motors[0].rpm;
        pedal_ = frame.motors[0].gas;
        speed_ = frame.ambience.speed;
    }
    if (frame.count) {
        const int gear = frame.motors[0].gear;
        if (previousGear_ && *previousGear_ != gear && !entered) {
            frame.shift = *previousGear_ > 0 && gear > 0 ? gear > *previousGear_ ? Shift::up : Shift::down : Shift::gate;
        }
        previousGear_ = gear;
    }
    lastChapter_ = chapter;
    lastChapterTime_ = local;
    return frame;
}

void SoundLab::update(Audio& audio, double seconds, bool fullThrottle, bool muted) {
    auto frame = sample(seconds, fullThrottle, audio.radioBank());
    frame.paused = frame.paused || muted;
    audio.update(std::move(frame));
}

} // namespace df
