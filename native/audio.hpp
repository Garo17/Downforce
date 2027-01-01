#pragma once

#include <array>
#include <cstdint>
#include <filesystem>
#include <memory>
#include <span>
#include <string_view>
#include <vector>

namespace df {

inline constexpr int audioSampleRate = 48000;
inline constexpr int audioBlockFrames = audioSampleRate / 100;
inline constexpr std::size_t audioMaxMotors = 26;
using AudioBlock = std::array<std::int16_t, audioBlockFrames * 2>;
// Signed 24-bit samples, left aligned in 32-bit words for lossless encoding.
using RecordingBlock = std::array<std::int32_t, audioBlockFrames * 2>;

enum class Microphone { cockpit, chase, trackside, grandstand, helicopter };
enum class Shift { none, gate, up, down };

enum class AudioLayer {
    exhaust, intake, mechanics, gearbox, clutch, differential, tyres, brakes, suspension,
    wind, aero, buffeting, cockpit, impact, crumple, scrape, debris, rain, visor, spray, splash,
    lane, wheels, service, garage, crowd, cheers, claps, trackside, engineer, driver, crew, radioStatic,
    spool, boost, wastegate, flutter, direct, walls, structures, echoes, electrics, starter, firing,
    rundown, internals, leaks, runningGear, breakdown, airLoss, carcass, rim, blowout, rotor,
    count
};

std::string_view audioLayerName(AudioLayer layer);

struct AudioPreferences {
    std::array<float, static_cast<std::size_t>(AudioLayer::count)> levels{};
    float master = 1;
    bool muted = false;
    int channel = 0;

    AudioPreferences() { levels.fill(1); }
    float level(AudioLayer layer) const;
    void set(AudioLayer layer, float level);
    static AudioPreferences load(const std::filesystem::path& path);
    void save(const std::filesystem::path& path) const;
};

struct EngineGeometry;
struct EngineSound;
struct RadioTransmission;
namespace tv {struct Speech;}
class RadioBank;

std::shared_ptr<const EngineSound> makeEngineSound(const EngineGeometry& geometry);

// The simulation supplies targets, the mixer keeps independent phases per patch.
struct TyreSound {
    float hubHz = 0, treadHz = 0, scrub = 0, squeal = 0;
};
using TyreSounds = std::array<TyreSound, 4>; // FL, FR, RL, RR

struct Motor {
    double rpm = 0;
    double speed = 0;
    double gas = 0;
    double pan = 0;
    double gain = 0;
    int gear = 0;
    // A missing profile uses the DF-89 works engine.
    std::shared_ptr<const EngineSound> profile;
    double doppler = 1, boost = 0, turbineRpm = 0, occlusion = 0, travelTime = 0;
    double wastegate = 0, turboFlutter = 0;
    unsigned identity = 0;
    std::uint32_t misfire = 0;
    double damage = 0;
    double shiftRemaining = 0, exhaustDirection = 0;
    double ambientGain = 0; // Diffuse exhaust level before distance attenuation.
    // Fraction of the close engine heard through the ambient roar voice.
    double roarBlend = 0;
    // A detailed path can use the car's position when the sound left it.
    double directTravelTime = -1, directDoppler = 1;
    TyreSounds tyres{};
    float tyreGain = 1; // Friction travels independently of engine RPM and exhaust trim.
};

struct SoundSurface {
    double distance = 0, gain = 0, pan = 0;
};

struct SoundRoom {
    SoundSurface left, right, stand, building, roof, hill;
};

struct Ambience {
    double speed = 0, crosswind = 0, wake = 0, aero = 0, brake = 0, suspension = 0;
    double offRoad = 0, gearbox = 0, clutch = 0, differential = 0, scrape = 0, damage = 0;
    double rain = 0, water = 0, spray = 0, splash = 0;
    double lane = 0, wheelGun = 0, service = 0, garage = 0;
    double crowd = 0, crowdPan = 0, cheers = 0, trackside = 0;
    SoundRoom room;
    double rotor = 0, rotorPan = 0;
    double electrics = 0, starter = 0, firing = 0, rundown = 0;
    double fuelPump = 0, fuelCavitation = 0, alternatorRpm = 0, alternatorLoad = 0, beltSlip = 0;
    double hydraulicFlow = 0, rackSpeed = 0, rackWear = 0;
    bool backupFuelPump = false;
    double internals = 0, leaks = 0, runningGear = 0, breakdown = 0;
    double airLoss = 0, carcass = 0, rim = 0, blowout = 0;
    double impactPan = 0, tyrePan = 0, waterPan = 0, suspensionPan = 0;
    double debris = 0, proximity = 1;
};

struct AudioFrame {
    std::array<Motor, audioMaxMotors> motors{};
    std::size_t count = 0;
    double skid = 0;
    double impact = 0;
    Shift shift = Shift::none;
    bool paused = true;
    Microphone microphone = Microphone::cockpit;
    Ambience ambience;
    std::shared_ptr<const RadioTransmission> radio;
    bool engineOn = true;
    bool isolatedTurbo = false;
    bool stableIdentities = false;
    bool flush = false;
    std::uint64_t layers = ~std::uint64_t{};
    AudioLayer engineBus = AudioLayer::count;
    std::shared_ptr<const tv::Speech> broadcast;
    std::size_t speechSample = 0;
    float trackGain = 1;
};

class Audio {
public:
    Audio() noexcept;
    ~Audio();

    Audio(const Audio&) = delete;
    Audio& operator=(const Audio&) = delete;

    // The followed car is first. Keep rival indices stable across updates.
    // Report each impact once, in m/s, and send updates while focus is lost.
    void update(const std::vector<Motor>& motors, double skid, double impact, bool paused);
    void update(AudioFrame frame);
    void setPreferences(const AudioPreferences& preferences);
    const AudioPreferences& preferences() const noexcept { return preferences_; }
    // A missing or invalid recording bank leaves the rest of the mixer usable.
    bool loadRadio(const std::filesystem::path& path);
    std::shared_ptr<const RadioBank> radioBank() const noexcept { return radioBank_; }
    AudioBlock lastBlock() const;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
    AudioPreferences preferences_;
    std::shared_ptr<const RadioBank> radioBank_;
};

// Offline output goes through exactly the same mixer as the Windows device.
class AudioRenderer {
public:
    AudioRenderer();
    ~AudioRenderer();
    AudioRenderer(const AudioRenderer&) = delete;
    AudioRenderer& operator=(const AudioRenderer&) = delete;
    AudioBlock render(const AudioFrame& frame, const AudioPreferences& preferences = {});
    RecordingBlock record(const AudioFrame& frame, const AudioPreferences& preferences = {});
    void silence();

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

} // namespace df
