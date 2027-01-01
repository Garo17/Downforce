#include "audio.hpp"
#include "adelaide_tv.hpp"
#include "audio_engine.hpp"
#include "audio_environment.hpp"
#include "audio_tyres.hpp"
#include "radio.hpp"

#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <mmsystem.h>
#pragma comment(lib, "winmm.lib")

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <mutex>
#include <numbers>
#include <optional>
#include <span>
#include <thread>

namespace df {
namespace {

constexpr int sampleRate = audioSampleRate;
constexpr int blockFrames = audioBlockFrames;
constexpr auto maxMotors = audioMaxMotors;
constexpr float tau = 2.0f * std::numbers::pi_v<float>;
constexpr float dt = 1.0f / sampleRate;

constexpr unsigned travelFrames = 65536;
constexpr unsigned travelCrossfade = sampleRate * 18 / 1000;

float finiteRange(double value, double minimum, double maximum) {
    return std::isfinite(value) ? static_cast<float>(std::clamp(value, minimum, maximum)) : 0;
}

float passProximity(const Motor& motor) {
    if (!(motor.directTravelTime >= 0)) return 0;
    const float range = static_cast<float>(motor.directTravelTime * (343. / 20.));
    const float moving = finiteRange((std::abs(motor.speed) - 2) / 10, 0, 1);
    return moving / (1 + range * range);
}

using Frame = AudioFrame;

class Mixer {
public:
    Mixer() : defaultEngine_(makeEngineSound(performance1989(7).engine)),
              firingVoices_(maxMotors), tyreVoices_(maxMotors), propagation_(2 * maxMotors * travelFrames) {
        for (size_t i = 0; i < voices_.size(); ++i) {
            voices_[i].phase = std::fmod(0.174f + static_cast<float>(i) * 0.618f, 1.0f);
            firingVoices_[i].reset(static_cast<unsigned>(i));
        }
    }

    void render(const Frame& frame, std::span<int16_t, blockFrames * 2> pcm,
                AudioPreferences preferences = {}, RecordingBlock* recording = nullptr) {
        if (frame.flush) silence();
        if (frame.paused || preferences.muted) {
            silence();
            std::ranges::fill(pcm, int16_t{0});
            if (recording) recording->fill(0);
            return;
        }
        static_assert(static_cast<unsigned>(AudioLayer::count) < 64);
        if (frame.layers != ~std::uint64_t{}) {
            for (std::size_t i = 0; i < preferences.levels.size(); ++i) {
                if (!(frame.layers & (std::uint64_t{1} << i))) preferences.levels[i] = 0;
            }
        }
        if (frame.stableIdentities && frame.count && frame.motors[0].profile
            && frame.motors[0].profile->geometry.voice1989) {
            const bool cabin = frame.microphone == Microphone::cockpit;
            for (const auto layer : {AudioLayer::wind, AudioLayer::aero}) {
                preferences.set(layer, preferences.level(layer) * (cabin ? .62f : .85f));
            }
            preferences.set(AudioLayer::buffeting, preferences.level(AudioLayer::buffeting) * .80f);
            preferences.set(AudioLayer::cockpit, preferences.level(AudioLayer::cockpit) * .74f);
        }

        std::array<float, blockFrames * 2> mix{};
        const float engineBus = frame.engineBus == AudioLayer::count ? 1.f : preferences.level(frame.engineBus);
        const auto count = std::min(frame.count, frame.motors.size());
        float enginePower = 0;
        float nearestEngine = 0;
        for (std::size_t i = 0; i < count; ++i) {
            const auto& motor = frame.motors[i];
            if ((!motor.profile || motor.profile->strokes) && motor.rpm > 0) {
                const float gain = finiteRange(motor.gain, 0, 1);
                enginePower += gain * gain;
                nearestEngine = std::max(nearestEngine, gain);
            }
        }
        // Reserve headroom for the combined pulses as several cars pass the same mic.
        const float closeTrim = 1 / std::sqrt(std::sqrt(1 + enginePower * enginePower));
        const bool rail = frame.microphone == Microphone::trackside || frame.microphone == Microphone::grandstand;
        const float otherPower = enginePower - nearestEngine * nearestEngine;
        const float nearestTrim = 1 / std::sqrt(std::sqrt(1 + otherPower * otherPower));
        const float engineLevel = engineBus * std::max({preferences.level(AudioLayer::exhaust),
            preferences.level(AudioLayer::intake), preferences.level(AudioLayer::mechanics)});
        const float targetCurve = frame.stableIdentities && frame.engineOn
            ? std::min(1.f, 3 * enginePower * engineLevel * engineLevel) : 0.f;
        if (frame.shift != Shift::none) {
            shift_ = frame.shift;
            shiftAge_ = 0;
        }
        std::array<float, maxMotors> passingGains{};
        const float tyreGain = preferences.level(AudioLayer::tyres);
        const auto renderMotor = [&](Motor motor, std::size_t slot, bool focused) {
            auto& voice = voices_[slot];
            const float share = rail && nearestEngine > 0 ? finiteRange(motor.gain / nearestEngine, 0, 1) : 0;
            const float foreground = share * share * passProximity(motor);
            const double pathGain = motor.gain;
            motor.gain *= engineBus;
            if (motor.identity && voice.identity != motor.identity) {
                voice = Voice{};
                tyreVoices_[slot] = {};
                voice.identity = motor.identity;
                voice.phase = std::fmod(.174f + .618f * static_cast<float>(motor.identity), 1.f);
                firingVoices_[slot].reset(motor.identity);
            }
            const bool local = focused && frame.microphone == Microphone::cockpit;
            // Older callers can supply a skid without a wheel solution. Race
            // frames always use the four contacts, even when all four are quiet.
            if (focused && !frame.stableIdentities && frame.skid > 0 &&
                std::ranges::none_of(motor.tyres, [](const TyreSound& t) { return t.treadHz > 0; })) {
                const double demand = .52 + .87 * finiteRange(frame.skid, 0, 1);
                for (unsigned j = 0; j < 4; ++j) {
                    motor.tyres[j] = tyreSound(j, {motor.speed, 1500, demand, 0, 0}, local);
                }
            }
            renderTyres(slot, motor, frame.microphone, focused, tyreGain, mix);
            const auto line = std::span(propagation_).subspan(slot * travelFrames, travelFrames);
            if (local) voice.travelWritten = voice.travelNext = 0;
            if (frame.engineOn) {
                const auto& profile = motor.profile ? *motor.profile : *defaultEngine_;
                if (profile.strokes) {
                    const float trim = std::lerp(closeTrim, nearestTrim, foreground);
                    motor.roarBlend = finiteRange(motor.roarBlend, 0, 1);
                    if (motor.roarBlend > 0) {
                        const float throttle = .46f + .54f * finiteRange(motor.gas, 0, 1);
                        const float shiftCut = 1 - .60f * finiteRange(motor.shiftRemaining / .055, 0, 1);
                        passingGains[slot] = 1.18f * trim * finiteRange(pathGain, 0, 1)
                            * static_cast<float>(motor.roarBlend) * throttle * shiftCut;
                    }
                    motor.gain *= trim;
                    atmospheric(voice, firingVoices_[slot], profile, motor, frame.microphone, focused,
                                preferences, line, mix);
                } else {
                    historical(voice, motor, local, focused, preferences, line, mix);
                }
            }
            if ((frame.engineOn || frame.isolatedTurbo) && (motor.turbineRpm > 0 || voice.turbine > 100)) {
                turbo(voice, motor, local, preferences, mix);
            }
        };
        std::array<bool, maxMotors> present{};
        if (!count && frame.skid > 0) {
            renderMotor(frame.motors[0], 0, true);
            present[0] = true;
        }
        for (std::size_t i = 0; i < count; ++i) {
            const auto identity = frame.motors[i].identity;
            const auto slot = frame.stableIdentities && identity > 0 && identity <= maxMotors ? identity - 1 : i;
            renderMotor(frame.motors[i], slot, i == 0);
            present[slot] = true;
        }
        for (std::size_t i = 0; i < present.size(); ++i) {
            if (!present[i] && (voices_[i].left + voices_[i].right > 0 || voices_[i].turbine > 100 || tyreVoices_[i].tail)) {
                renderMotor({}, i, i == 0 && !frame.stableIdentities);
            }
        }
        if (frame.engineOn) {
            // Give a close pass priority over the rest of the field, then let the bed
            // return as the car moves away from the microphone.
            const float start = rail ? .36f : .23f;
            const float proximity = std::clamp((nearestEngine - start) / (rail ? .46f : .42f), 0.f, 1.f)
                * std::min(1.f, engineLevel);
            const float target = 1 - .48f * proximity * proximity * (3 - 2 * proximity);
            ambientTrim_ += (target < ambientTrim_ ? .23f : .056f) * (target - ambientTrim_);
            roar_.render(frame, passingGains, engineBus * preferences.level(AudioLayer::exhaust), ambientTrim_, mix);
        }

        const float strike = finiteRange(frame.impact, 0, 35);
        if (strike > 0) {
            impact_ = std::max(impact_ * std::exp(-17 * impactAge_), std::sqrt(strike / 35));
            impactAge_ = 0;
        }

        const float impactGain = preferences.level(AudioLayer::impact);
        const float gearGain = preferences.level(AudioLayer::gearbox);
        const float pan = finiteRange(frame.ambience.impactPan, -1, 1);
        const float proximity = finiteRange(frame.ambience.proximity, 0, 1);
        for (size_t i = 0; i < blockFrames; ++i) {
            const float white = noise();
            bass_ += 0.055f * (white - bass_);
            mid_ += 0.25f * (white - mid_);
            const float strikeSound = strikeSample(white) * impactGain;
            const float effects = proximity * shiftSample(white) * gearGain;
            mix[2 * i] += effects + strikeSound * (1 - .76f * pan);
            mix[2 * i + 1] += effects + strikeSound * (1 + .76f * pan);
        }
        environment_.render(frame, preferences, mix);
        std::array<float, blockFrames * 2> receiver{};
        if (frame.broadcast || frame.trackGain!=1) {
            radio_.silence();
            const float bed=finiteRange(frame.trackGain,0,1);
            for (auto& sample:mix) sample*=bed;
            // Gameplay posts new frames independently of the 10 ms device
            // callback. Keep a continuous cursor between updates and seek
            // on first receipt or when resuming an interrupted programme.
            if (frame.broadcast!=broadcast_ || frame.speechSample>speechOffset_+audioSampleRate/8) {
                broadcast_=frame.broadcast;
                speechOffset_=frame.speechSample;
            }
            if (broadcast_) {
                const auto& voice=broadcast_->samples;
                for (size_t i=0;i<blockFrames && speechOffset_<voice.size();++i) {
                    const auto sample=.72f*finiteRange(voice[speechOffset_++],-1,1);
                    receiver[i*2]=receiver[i*2+1]=sample;
                }
            }
        } else {
            broadcast_.reset();
            radio_.render(frame.radio, frame.microphone, preferences, mix, receiver);
        }
        const float master = finiteRange(preferences.master, 0, 2);
        const float nextCurve = closeCurve_ + .40f * (targetCurve - closeCurve_);
        for (std::size_t i = 0; i < mix.size(); ++i) {
            const float close = std::lerp(closeCurve_, nextCurve, static_cast<float>(i / 2) / blockFrames);
            const float sample = outputSample(mix[i], receiver[i], master, close);
            if (recording) (*recording)[i] = std::int32_t(std::lround(sample * 8388607.f)) * 256;
            else pcm[i] = static_cast<int16_t>(32767 * sample);
        }
        closeCurve_ = nextCurve;
    }

    void silence() {
        for (std::size_t i = 0; i < voices_.size(); ++i) {
            auto& voice = voices_[i];
            if (voice.left || voice.right) firingVoices_[i].reset(voice.identity ? voice.identity : static_cast<unsigned>(i));
            voice.left = voice.right = 0;
            voice.turbine = voice.pressure = voice.flutter = voice.relief = 0;
            voice.travelWritten = voice.travelNext = 0;
            voice.exhaustLow = 0;
            voice.rushLow = voice.rushHigh = voice.wakeLevel = 0;
        }
        for (auto& tyre : tyreVoices_) tyre = {};
        impact_ = 0;
        closeCurve_ = 0;
        ambientTrim_ = 1;
        shift_ = Shift::none;
        radio_.silence();
        broadcast_.reset();
        speechOffset_=0;
        roar_.silence();
        environment_.silence();
    }

private:
    std::shared_ptr<const tv::Speech> broadcast_;
    size_t speechOffset_=0;
    struct Travel {
        float travel = 0, travelTarget = 0, travelDrift = 0, travelCorrection = 0;
        float outgoingDelay = 0, outgoingDrift = 0;
        unsigned travelWritten = 0, travelNext = 0;
        unsigned travelFade = 0;
    };
    struct Tyres : Travel {
        TyreVoice voice;
        unsigned tail = 0;
        float left = 0, right = 0;
    };
    struct Voice : Travel {
        float phase = 0;
        float rpm = 0;
        float gas = 0;
        float left = 0;
        float right = 0;
        float cutAge = 0;
        float turbine = 0, pressure = 0, flutter = 0, turboPhase = 0, relief = 0;
        float muffled = 0, idleVariation = 0, wander = 0, missed = 0;
        float exhaustLow = 0, rushLow = 0, rushHigh = 0, wakeLevel = 0;
        unsigned identity = 0;
    };

    static float delaySample(Travel& voice, float signal, float distance, float drift, std::span<float> line) {
        if (distance <= 1) return signal;
        if (voice.travelWritten == 0) {
            voice.travel = distance;
            voice.travelFade = 0;
        }
        voice.travel = std::clamp(voice.travel + drift, 1.f, static_cast<float>(travelFrames - 2));
        line[voice.travelNext] = signal;
        const auto written = std::min(++voice.travelWritten, travelFrames);
        voice.travelWritten = written;
        constexpr auto mask = travelFrames - 1;
        const auto read = [&](float delay) {
            const auto behind = static_cast<unsigned>(delay);
            if (behind + 1 >= written) return 0.f;
            const auto a = (voice.travelNext - behind) & mask;
            const auto b = (a - 1) & mask;
            return std::lerp(line[a], line[b], delay - static_cast<float>(behind));
        };
        float wave = read(voice.travel);
        if (voice.travelFade) {
            voice.outgoingDelay = std::clamp(voice.outgoingDelay + voice.outgoingDrift, 1.f,
                                             static_cast<float>(travelFrames - 2));
            const float blend = 1 - static_cast<float>(voice.travelFade) / travelCrossfade;
            wave = std::lerp(read(voice.outgoingDelay), wave, blend);
            --voice.travelFade;
        }
        voice.travelNext = (voice.travelNext + 1) & mask;
        return wave;
    }

    static float delayDrift(const Voice& voice, float distance, float pitch) {
        if (distance <= 1 || voice.travelWritten == 0) return 0;
        const float rate = 1 - pitch;
        const float catchUp = distance - voice.travel;
        return std::clamp((rate + catchUp / blockFrames) * .5f, -.42f, .42f);
    }

    static void trackDirectDelay(Travel& voice, float distance, float drift) {
        if (!voice.travelWritten) {
            voice.travelDrift = drift;
            voice.travelCorrection = 0;
            voice.travelFade = 0;
        } else if (std::abs(distance - voice.travelTarget) > sampleRate * .040f) {
            // A camera cut needs a new read position rather than a pitch glide.
            voice.outgoingDelay = voice.travel;
            voice.outgoingDrift = voice.travelDrift + voice.travelCorrection;
            voice.travel = distance;
            voice.travelDrift = drift;
            voice.travelCorrection = 0;
            voice.travelFade = travelCrossfade;
        } else if (distance != voice.travelTarget) {
            // Follow velocity through repeated snapshots. Correct the range gently
            // when the next snapshot arrives.
            voice.travelCorrection = std::clamp((distance - voice.travel) / (sampleRate * .25f), -.012f, .012f);
        }
        voice.travelTarget = distance;
    }

    void renderTyres(std::size_t slot, const Motor& motor, Microphone mic, bool focused,
                     float gain, std::span<float> mix) {
        auto& path = tyreVoices_[slot];
        const bool cockpit = focused && mic == Microphone::cockpit;
        const bool stereo = cockpit || (focused && mic == Microphone::chase);
        std::array<float, blockFrames * 2> source{};
        const bool active = path.voice.render(motor.tyres, static_cast<unsigned>(slot), cockpit, stereo, source);
        if (!active && !path.tail) return;
        const bool direct = motor.directTravelTime >= 0;
        const float travel = stereo ? 0.f : finiteRange(direct ? motor.directTravelTime : motor.travelTime,
                                                        0, (travelFrames - 2.) / sampleRate) * sampleRate;
        const float pan = stereo ? 0.f : finiteRange(motor.pan, -1, 1);
        const float pitch = finiteRange(direct ? motor.directDoppler : motor.doppler, .70, 1.40);
        const float drift = travel > 1 ? 1 - pitch : 0;
        if (travel > 1) trackDirectDelay(path, travel, drift);
        else path.travelNext = path.travelWritten = 0;
        auto line = std::span(propagation_).subspan((maxMotors + slot) * travelFrames, travelFrames);
        // Match the original tyre output trim through the native mixer's .76 close gain.
        const float level = .60f * finiteRange(motor.tyreGain, 0, 2) * (cockpit ? 1.f : stereo ? .84f : .59f);
        const float left = level * std::sqrt(1 - pan), right = level * std::sqrt(1 + pan);
        if (!path.tail) { path.left = left; path.right = right; }
        for (unsigned i = 0; i < blockFrames; ++i) {
            path.travelDrift += .0023f * (drift - path.travelDrift);
            const float mono = delaySample(path, source[i * 2], travel, path.travelDrift + path.travelCorrection, line);
            const float fade = float(i + 1) / blockFrames;
            mix[2 * i] += gain * mono * std::lerp(path.left, left, fade);
            mix[2 * i + 1] += gain * (stereo ? source[2 * i + 1] : mono) * std::lerp(path.right, right, fade);
        }
        path.left = left;
        path.right = right;
        // Keep reading the last patch after grip has returned at the source.
        if (active) path.tail = blockFrames + static_cast<unsigned>(travel * 1.5f);
        else if (path.tail > blockFrames) path.tail -= blockFrames;
        else path.tail = path.travelWritten = path.travelNext = 0;
    }

    void atmospheric(Voice& voice, EngineStrokeVoice& firing, const EngineSound& profile, const Motor& motor,
                     Microphone microphone, bool focused, const AudioPreferences& preferences,
                     std::span<float> line, std::span<float> mix) {
        const auto rpm = finiteRange(motor.rpm, 0, EngineSound::lastRpm);
        const auto gain = finiteRange(motor.gain, 0, 1) * std::min(rpm / 950, 1.f);
        if (gain == 0 && voice.left + voice.right < .00002f) {
            if (voice.left || voice.right) firing.reset(voice.identity);
            voice.left = voice.right = 0;
            voice.travelWritten = voice.travelNext = 0;
            voice.exhaustLow = 0;
            voice.rushLow = voice.rushHigh = voice.wakeLevel = 0;
            return;
        }
        const bool cabin = focused && microphone == Microphone::cockpit;
        const bool chase = focused && microphone == Microphone::chase;
        const bool trackside = microphone == Microphone::trackside || microphone == Microphone::grandstand;
        const auto rear = finiteRange(motor.exhaustDirection, -1, 1);
        const bool hasDirectPath = motor.directTravelTime >= 0;
        const auto travel = finiteRange(hasDirectPath ? motor.directTravelTime : motor.travelTime,
                                        0, (travelFrames - 2.) / sampleRate) * sampleRate;
        const auto reportedPitch = hasDirectPath ? motor.directDoppler : motor.doppler;
        const auto pitch = std::isfinite(reportedPitch) ? finiteRange(reportedPitch, .70, 1.40) : 1.f;
        const float drift = travel > 1 ? 1 - pitch : 0.f;
        if (travel > 1) trackDirectDelay(voice, travel, drift);
        const auto occlusion = finiteRange(motor.occlusion, 0, 1);
        const auto pan = finiteRange(motor.pan, -1, 1);
        const float range = travel * (343.f / sampleRate);
        const float relativeRange = range / 16;
        const float proximity = trackside ? passProximity(motor) : 0;
        const float passLift = proximity * (.90f - .42f * proximity);
        const float trackLevel = std::lerp(.61f, .94f, 1 / (1 + relativeRange * relativeRange)) + passLift;
        const float level = gain * (cabin ? 1.04f : chase ? .92f : trackLevel);
        const float left = level * std::sqrt((1 - pan) * .5f), right = level * std::sqrt((1 + pan) * .5f);
        const float detail = 1 - static_cast<float>(motor.roarBlend);
        const float exhaust = detail * preferences.level(AudioLayer::exhaust)
            * (cabin ? .876f : chase ? .91f : trackside ? 1.78f + std::lerp(.80f, .28f, proximity) * rear : 1.15f);
        const float induction = detail * preferences.level(AudioLayer::intake)
            * (cabin ? .564f : chase ? .30f : trackside ? .51f - .22f * rear : .33f);
        const float mechanics = detail * preferences.level(AudioLayer::mechanics)
            * (cabin ? .528f : chase ? .38f : trackside ? .52f : .26f);
        // The rear pipes radiate their sharpest pressure fronts behind the car.
        // Through the cockpit bulkhead, intake and valve gear retain more bite.
        const float behind = chase ? 1.f : .5f * (rear + 1);
        const float exhaustSmoothing = cabin ? .18f : std::lerp(.27f, .58f, behind);
        const float exhaustShade = cabin ? .45f : std::lerp(.59f, .16f, behind);
        const float bank = cabin ? .73f : .80f;
        const float speed = finiteRange(std::abs(motor.speed) / 70, 0, 1.45);
        const float airGain = preferences.level(AudioLayer::wind) * proximity * speed * speed;
        const float windRush = .90f * airGain * std::lerp(.72f, 1.28f, behind);
        // Place the gust as the car draws level, then let the shared delay carry it to the mic.
        const float along = rear + finiteRange(motor.speed, -150, 150) * (travel * dt) / std::max(2.f, range);
        const float broadside = std::max(0.f, 1 - along * along);
        const float whoosh = 4.1f * airGain * broadside * broadside;
        const float wakeBand = std::lerp(1.11f, .64f, behind);
        const float wakeBody = std::lerp(.46f, 1.05f, behind);
        const float tyreRush = .48f * preferences.level(AudioLayer::tyres) * proximity * speed;
        firing.render(profile, motor, rpm, travel > 1 ? 1.f : pitch, !cabin, trackside && hasDirectPath);
        for (std::size_t i = 0; i < blockFrames; ++i) {
            voice.left += .0034f * (left - voice.left);
            voice.right += .0034f * (right - voice.right);
            const auto pressure = firing.at(i);
            const float pipe = std::lerp(pressure.right, pressure.left, bank);
            voice.exhaustLow += exhaustSmoothing * (pipe - voice.exhaustLow);
            float raw = exhaust * std::lerp(pipe, voice.exhaustLow, exhaustShade)
                + induction * pressure.intake + mechanics * pressure.metal;
            voice.wakeLevel += .004f * (whoosh - voice.wakeLevel);
            if (windRush > 0 || tyreRush > 0 || voice.wakeLevel > .0001f) {
                // Put the passing car's road and wake noise on its own path to the mic.
                const float air = noise();
                voice.rushLow += .027f * (air - voice.rushLow);
                voice.rushHigh += .23f * (air - voice.rushHigh);
                raw += (.56f * windRush + wakeBand * voice.wakeLevel) * (voice.rushHigh - voice.rushLow)
                    + (.85f * windRush + wakeBody * voice.wakeLevel) * voice.rushLow
                    + tyreRush * (.34f * air + .40f * voice.rushHigh);
            }
            voice.muffled += .075f * (raw - voice.muffled);
            voice.travelDrift += .0023f * (drift - voice.travelDrift);
            const float wave = delaySample(voice, std::lerp(raw, .69f * voice.muffled, occlusion),
                                           travel, voice.travelDrift + voice.travelCorrection, line);
            const float width = chase && travel <= 1 ? .16f * exhaust * (pressure.left - pressure.right) : 0.f;
            mix[2 * i] += (wave + width) * voice.left;
            mix[2 * i + 1] += (wave - width) * voice.right;
        }
    }

    void historical(Voice& voice, const Motor& motor, bool local, bool focused,
                    const AudioPreferences& preferences, std::span<float> line, std::span<float> mix) {
        const auto& profile = *motor.profile;
        constexpr auto phaseCount = EngineSound::phaseSamples;
        constexpr auto first = EngineSound::firstRpm;
        const float rpm = finiteRange(motor.rpm, 0, EngineSound::lastRpm);
        const float gas = finiteRange(motor.gas, 0, 1);
        const float pan = finiteRange(motor.pan, -1, 1);
        const float gain = finiteRange(motor.gain, 0, 1) * std::min(rpm / 950, 1.f);
        if (gain == 0 && voice.left + voice.right < .00002f) {
            voice.left = voice.right = 0;
            voice.rpm = rpm;
            voice.gas = gas;
            return;
        }
        if (voice.rpm == 0) voice.rpm = rpm;
        const float travel = finiteRange(motor.travelTime, 0, (travelFrames - 2.) / sampleRate) * sampleRate;
        const bool wide = focused && travel <= 1;
        const float level = gain * (local ? .75f : wide ? .88f : .48f);
        const float left = level * std::sqrt((1 - pan) * .5f);
        const float right = level * std::sqrt((1 + pan) * .5f);
        const float pitch = finiteRange(motor.doppler, .70, 1.40);
        const float drift = delayDrift(voice, travel, pitch);
        const float crankPitch = travel > 1 ? 1.f : pitch;
        const float obstruction = finiteRange(motor.occlusion, 0, 1);
        const float turboLoad = finiteRange(motor.boost, 0, 1);
        const float exhaustGain = preferences.level(AudioLayer::exhaust);
        const float intakeGain = preferences.level(AudioLayer::intake);
        const float headGain = preferences.level(AudioLayer::mechanics) * (local ? .59f : .15f);
        const float limiter = static_cast<float>(profile.geometry.redlineRpm) * .988f;
        const float idle = static_cast<float>(profile.geometry.idleRpm);
        constexpr float bankBias = .67f;
        const float damage = finiteRange(motor.damage, 0, 1);
        const float previousWander = voice.wander;
        voice.wander = .62f * voice.wander + .74f * (noise() + noise() + noise());
        const float flutter = (voice.wander - previousWander) / blockFrames;
        float wander = previousWander;
        float age = shiftAge_;
        for (std::size_t i = 0; i < mix.size(); i += 2) {
            float load = gas;
            if (focused && shift_ == Shift::up && age < .046f) load *= .08f;
            if (focused && shift_ == Shift::down && age < .060f) load = std::max(gas, .71f);
            age += dt;
            voice.left += .0034f * (left - voice.left);
            voice.right += .0034f * (right - voice.right);
            voice.rpm += .0022f * (rpm - voice.rpm);
            voice.gas += .0017f * (load - voice.gas);
            wander += flutter;
            const float jitterRpm = std::clamp(voice.rpm + wander * (16 + .055f * std::max(0.f, idle + 1400 - voice.rpm)),
                                             0.f, static_cast<float>(EngineSound::lastRpm));
            voice.phase += jitterRpm * crankPitch * (dt / 120);
            if (voice.phase >= 1) {
                voice.phase -= 1;
                voice.idleVariation = std::min(1.f, std::max(0.f, (idle + 1600 - voice.rpm) / 1600))
                    * (1 - voice.gas) * noise() * .22f;
            }
            const float row = (std::max(static_cast<float>(first), voice.rpm) - first) / EngineSound::stepRpm;
            const int band = std::min(static_cast<int>(row), EngineSound::rows - 2);
            const float phase = voice.phase * phaseCount;
            const int a = static_cast<int>(phase) % phaseCount, b = (a + 1) % phaseCount;
            const float fraction = phase - std::floor(phase);
            voice.cutAge += dt;
            if (voice.cutAge >= .069f) voice.cutAge -= .069f;
            const bool cutting = voice.rpm > limiter && voice.gas > .60f && voice.cutAge < .027f;
            const float exhaust = exhaustGain * (.53f + .60f * voice.gas) * (1 - .42f * turboLoad) * (1 - .36f * damage)
                * (cutting ? .12f : (1 + voice.idleVariation));
            const float induction = intakeGain * (local ? .10f + .81f * voice.gas * std::sqrt(voice.gas)
                : .13f * voice.gas);
            const auto sample = [&](const EnginePressure& p) {
                return exhaust * std::lerp(p.right, p.left, bankBias) + induction * p.intake + headGain * p.metal;
            };
            const auto& slow = profile.cycles[band];
            const auto& fast = profile.cycles[band + 1];
            const float waveTable = std::lerp(std::lerp(sample(slow[a]), sample(slow[b]), fraction),
                std::lerp(sample(fast[a]), sample(fast[b]), fraction), row - static_cast<float>(band));
            const float missing = motor.misfire ? profile.missedExhaust(motor.misfire, voice.phase, voice.rpm, bankBias) : 0;
            voice.missed += .82f * (missing - voice.missed);
            const float raw = waveTable - exhaust * voice.missed;
            voice.muffled += .075f * (raw - voice.muffled);
            const float wave = delaySample(voice, std::lerp(raw, .69f * voice.muffled, obstruction), travel, drift, line);
            float width = 0;
            if (wide) {
                const auto difference = [](const EnginePressure& p) { return p.left - p.right; };
                width = .16f * exhaust * std::lerp(
                    std::lerp(difference(slow[a]), difference(slow[b]), fraction),
                    std::lerp(difference(fast[a]), difference(fast[b]), fraction), row - static_cast<float>(band));
            }
            mix[i] += (wave + width) * voice.left;
            mix[i + 1] += (wave - width) * voice.right;
        }
    }

    void turbo(Voice& voice, const Motor& motor, bool local, const AudioPreferences& preferences,
               std::span<float> mix) {
        const float targetSpeed = finiteRange(motor.turbineRpm, 0, 220000);
        const float targetBoost = finiteRange(motor.boost, 0, 1);
        const float relief = finiteRange(motor.wastegate, 0, 1);
        const float compressor = finiteRange(motor.turboFlutter, 0, 1);
        const float pan = finiteRange(motor.pan, -1, 1);
        const float gain = finiteRange(motor.gain, 0, 1) * (local ? .76f : .48f);
        const float left = gain * std::sqrt((1 - pan) * .5f);
        const float right = gain * std::sqrt((1 + pan) * .5f);
        const float pitch = finiteRange(motor.doppler, .70, 1.40);
        const float spool = preferences.level(AudioLayer::spool);
        const float boost = preferences.level(AudioLayer::boost);
        const float gate = preferences.level(AudioLayer::wastegate);
        const float flutter = preferences.level(AudioLayer::flutter);
        if (targetBoost < voice.pressure - .23f) voice.flutter = std::max(voice.flutter, voice.pressure - targetBoost);
        float flow = 0;
        for (std::size_t i = 0; i < mix.size(); i += 2) {
            voice.turbine += .0018f * (targetSpeed - voice.turbine);
            voice.pressure += .0016f * (targetBoost - voice.pressure);
            voice.relief += .0016f * (relief - voice.relief);
            voice.flutter *= .9997f;
            voice.turboPhase += pitch * (175 + voice.turbine * .021f) * dt;
            if (voice.turboPhase >= 1) voice.turboPhase -= 1;
            const float white = noise();
            flow += .29f * (white - flow);
            const float phase = tau * voice.turboPhase;
            const float output = .13f * spool * (voice.turbine / 150000)
                * (std::sin(phase) + .34f * std::sin(2 * phase))
                + .15f * boost * voice.pressure * (white - flow)
                + .22f * gate * voice.relief * flow
                + .31f * flutter * std::max(voice.flutter, compressor) * flow * (1 + .79f * std::sin(8 * phase));
            mix[i] += output * left;
            mix[i + 1] += output * right;
        }
    }

    float noise() {
        random_ ^= random_ << 13;
        random_ ^= random_ >> 17;
        random_ ^= random_ << 5;
        return static_cast<float>(random_ >> 8) * (2.0f / 16777216) - 1;
    }

    float strikeSample(float white) {
        if (impact_ == 0) return 0;
        const float t = impactAge_;
        impactAge_ += dt;
        if (impactAge_ >= 0.43f) impact_ = 0;
        const float shape = std::min(t * 1100, 1.0f);
        const float body = std::exp(-17 * t) * (0.37f * std::sin(tau * (88 * t + 0.57f * (1 - std::exp(-71 * t))))
            + 0.18f * std::sin(tau * 164 * t) + 0.28f * bass_);
        const float shell = 0.17f * std::exp(-36 * t) * std::sin(tau * 368 * t);
        const float edge = 0.35f * std::exp(-126 * t) * (white + mid_);
        return impact_ * shape * (body + shell + edge);
    }

    float shiftSample(float white) {
        if (shift_ == Shift::none) return 0;
        const float t = shiftAge_;
        shiftAge_ += dt;
        if (shiftAge_ >= 0.13f) shift_ = Shift::none;
        const float gate = std::exp(-200 * t) * (0.066f * std::sin(tau * 472 * t)
            + 0.052f * std::sin(tau * 1781 * t) + 0.09f * white);
        const float mesh = t - (shift_ == Shift::down ? 0.056f : 0.045f);
        if (mesh <= 0 || shift_ == Shift::gate) return gate;
        return gate + std::exp(-65 * mesh) * (0.056f * std::sin(tau * 152 * mesh)
            + 0.046f * std::sin(tau * 505 * mesh) + 0.033f * mid_);
    }

    static float softKnee(float value, float knee, float ceiling) {
        const float excess = std::abs(value) - knee;
        if (excess <= 0) return value;
        return std::copysign(knee + excess / (1 + excess / (ceiling - knee)), value);
    }

    static float outputSample(float track, float receiver, float master, float close) {
        track *= master;
        const float background = track / (1 + std::abs(track));
        // Keep nearby exhaust pulses linear at normal levels. The distant bed
        // retains its gain curve as the detailed engines fall out of range.
        const float foreground = softKnee(.76f * track, .65f, .92f);
        return softKnee(std::lerp(background, foreground, close) + receiver * master, .85f, .98f);
    }

    const std::shared_ptr<const EngineSound> defaultEngine_;
    EngineRoar roar_;
    EnvironmentAudio environment_;
    RadioReceiver radio_;
    std::array<Voice, maxMotors> voices_{};
    std::vector<EngineStrokeVoice> firingVoices_;
    std::vector<Tyres> tyreVoices_;
    std::vector<float> propagation_;
    uint32_t random_ = 0x5ca19e27;
    float bass_ = 0, mid_ = 0;
    float closeCurve_ = 0, ambientTrim_ = 1;
    float impact_ = 0, impactAge_ = 0, shiftAge_ = 0;
    Shift shift_ = Shift::none;
};

class WaveOutput {
public:
    struct Buffer {
        std::array<int16_t, blockFrames * 2> pcm{};
        WAVEHDR header{};
        bool prepared = false;
        bool queued = false;
    };

    // WinMM can return several headers in a single wake. Keep 80 ms queued
    // to cover batched completions and scheduling stalls without coarsening
    // the 10 ms control and synthesis blocks.
    std::array<Buffer, 8> buffers;

    bool open(HANDLE wake) {
        WAVEFORMATEX format{};
        format.wFormatTag = WAVE_FORMAT_PCM;
        format.nChannels = 2;
        format.nSamplesPerSec = sampleRate;
        format.wBitsPerSample = 16;
        format.nBlockAlign = format.nChannels * format.wBitsPerSample / 8;
        format.nAvgBytesPerSec = format.nSamplesPerSec * format.nBlockAlign;
        if (waveOutOpen(&device_, WAVE_MAPPER, &format, reinterpret_cast<DWORD_PTR>(wake),
                        0, CALLBACK_EVENT) != MMSYSERR_NOERROR) {
            return false;
        }
        for (auto& buffer : buffers) {
            auto& header = buffer.header;
            header.lpData = reinterpret_cast<LPSTR>(buffer.pcm.data());
            header.dwBufferLength = static_cast<DWORD>(sizeof(buffer.pcm));
            buffer.prepared = waveOutPrepareHeader(device_, &header, sizeof(header)) == MMSYSERR_NOERROR;
            if (!buffer.prepared) return false;
        }
        return true;
    }

    bool write(Buffer& buffer) {
        buffer.queued = waveOutWrite(device_, &buffer.header, sizeof(buffer.header)) == MMSYSERR_NOERROR;
        return buffer.queued;
    }

    bool reset() {
        if (waveOutReset(device_) != MMSYSERR_NOERROR) return false;
        for (auto& buffer : buffers) buffer.queued = false;
        return true;
    }

    ~WaveOutput() {
        if (!device_) return;
        reset();
        for (auto& buffer : buffers) {
            if (buffer.prepared) waveOutUnprepareHeader(device_, &buffer.header, sizeof(buffer.header));
        }
        waveOutClose(device_);
    }

private:
    HWAVEOUT device_ = nullptr;
};

} // namespace

struct Audio::Impl {
    std::mutex lock;
    Frame latest;
    AudioPreferences preferences;
    AudioBlock lastPcm{};
    std::optional<int> gear;
    unsigned identity = 0;
    std::atomic<bool> available{true};
    std::unique_ptr<void, decltype(&CloseHandle)> wake{CreateEventW(nullptr, FALSE, FALSE, nullptr), CloseHandle};
    std::jthread worker;

    Impl() {
        if (wake) worker = std::jthread([this](std::stop_token stop) {
            try {
                run(stop);
            } catch (const std::exception&) {
                // A device or mixer startup failure leaves the simulation playable.
            }
            available.store(false, std::memory_order_relaxed);
        });
    }

    ~Impl() {
        if (!worker.joinable()) return;
        worker.request_stop();
        SetEvent(wake.get());
        worker.join();
    }

    void run(std::stop_token stop) {
        WaveOutput output;
        if (!output.open(wake.get())) return;
        Mixer synth;
        bool active = false;
        while (!stop.stop_requested()) {
            bool paused;
            {
                const std::scoped_lock guard(lock);
                paused = latest.paused || preferences.muted;
            }
            if (paused && active) {
                if (!output.reset()) return;
                synth.silence();
                {
                    const std::scoped_lock guard(lock);
                    lastPcm.fill(0);
                }
                active = false;
            }
            if (!paused) {
                for (auto& buffer : output.buffers) {
                    if (buffer.queued && (buffer.header.dwFlags & WHDR_DONE) == 0) continue;
                    Frame frame;
                    AudioPreferences mix;
                    {
                        const std::scoped_lock guard(lock);
                        frame = latest;
                        mix = preferences;
                        latest.impact = 0;
                        latest.shift = Shift::none;
                        latest.flush = false;
                        latest.ambience.suspension = 0;
                        latest.ambience.splash = latest.ambience.breakdown = 0;
                        latest.ambience.blowout = latest.ambience.debris = 0;
                    }
                    if (frame.paused || mix.muted) break;
                    synth.render(frame, buffer.pcm, mix);
                    if (!output.write(buffer)) return;
                    {
                        const std::scoped_lock guard(lock);
                        lastPcm = buffer.pcm;
                    }
                    active = true;
                }
            }
            if (WaitForSingleObject(wake.get(), INFINITE) != WAIT_OBJECT_0) return;
        }
    }
};

Audio::Audio() noexcept {
    try {
        impl_ = std::make_unique<Impl>();
    } catch (const std::exception&) {
        // Audio device and worker startup failures leave the game playable.
    }
}

Audio::~Audio() = default;

void Audio::update(const std::vector<Motor>& motors, double skid, double impact, bool paused) {
    Frame frame;
    frame.paused = paused;
    frame.count = std::min(motors.size(), frame.motors.size());
    std::copy_n(motors.begin(), frame.count, frame.motors.begin());
    frame.skid = skid;
    frame.impact = impact;
    update(std::move(frame));
}

void Audio::update(AudioFrame frame) {
    if (!impl_ || !impl_->wake || !impl_->available.load(std::memory_order_relaxed)) return;
    bool signal;
    {
        const std::scoped_lock guard(impl_->lock);
        auto& latest = impl_->latest;
        signal = latest.paused != frame.paused;
        if (frame.paused) {
            latest = Frame{};
            impl_->gear.reset();
        } else {
            frame.count = std::min(frame.count, frame.motors.size());
            const bool discontinuity = frame.flush;
            frame.flush = frame.flush || latest.flush;
            frame.impact = finiteRange(frame.impact, 0, 35);
            if (discontinuity) {
                impl_->gear.reset();
            } else {
                frame.impact = std::max(latest.impact, frame.impact);
                if (latest.ambience.suspension > frame.ambience.suspension
                    && latest.motors[0].identity == frame.motors[0].identity) {
                    frame.ambience.suspension = latest.ambience.suspension;
                    frame.ambience.suspensionPan = latest.ambience.suspensionPan;
                }
                frame.ambience.splash = std::max(latest.ambience.splash, frame.ambience.splash);
                frame.ambience.breakdown = std::max(latest.ambience.breakdown, frame.ambience.breakdown);
                frame.ambience.blowout = std::max(latest.ambience.blowout, frame.ambience.blowout);
                frame.ambience.debris = std::max(latest.ambience.debris, frame.ambience.debris);
                if (frame.shift == Shift::none) frame.shift = latest.shift;
            }
            if (frame.count == 0) {
                impl_->gear.reset();
            } else {
                const int gear = frame.motors[0].gear;
                if (impl_->gear && *impl_->gear != gear && impl_->identity == frame.motors[0].identity
                    && frame.shift == Shift::none) {
                    frame.shift = Shift::gate;
                    if (*impl_->gear > 0 && gear > 0) frame.shift = gear > *impl_->gear ? Shift::up : Shift::down;
                }
                impl_->gear = gear;
                impl_->identity = frame.motors[0].identity;
            }
            latest = std::move(frame);
        }
    }
    if (signal) SetEvent(impl_->wake.get());
}

void Audio::setPreferences(const AudioPreferences& preferences) {
    preferences_ = preferences;
    if (!impl_ || !impl_->wake) return;
    {
        const std::scoped_lock guard(impl_->lock);
        impl_->preferences = preferences;
        if (preferences.muted) {
            impl_->latest.impact = 0;
            impl_->latest.shift = Shift::none;
            impl_->latest.radio.reset();
            impl_->gear.reset();
        }
    }
    SetEvent(impl_->wake.get());
}

bool Audio::loadRadio(const std::filesystem::path& path) {
    try {
        radioBank_ = RadioBank::load(path);
        return true;
    } catch (const std::exception&) {
        return false;
    }
}

AudioBlock Audio::lastBlock() const {
    if (impl_ && impl_->available.load(std::memory_order_relaxed)) {
        const std::scoped_lock guard(impl_->lock);
        if (!impl_->latest.paused && !impl_->preferences.muted) return impl_->lastPcm;
    }
    return {};
}

struct AudioRenderer::Impl {
    Mixer mixer;
};

AudioRenderer::AudioRenderer() : impl_(std::make_unique<Impl>()) {}
AudioRenderer::~AudioRenderer() = default;

AudioBlock AudioRenderer::render(const AudioFrame& frame, const AudioPreferences& preferences) {
    AudioBlock block;
    impl_->mixer.render(frame, block, preferences);
    return block;
}

RecordingBlock AudioRenderer::record(const AudioFrame& frame, const AudioPreferences& preferences) {
    RecordingBlock block;
    AudioBlock scratch;
    impl_->mixer.render(frame, scratch, preferences, &block);
    return block;
}

void AudioRenderer::silence() {
    impl_->mixer.silence();
}

} // namespace df
