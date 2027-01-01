#include "audio_engine.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <mutex>
#include <numbers>
#include <stdexcept>

namespace df {
namespace {

constexpr float tau = 2 * std::numbers::pi_v<float>;
constexpr float hotGas = 545;
constexpr int pulseFrames = EngineSound::pulseFrames;
using Pulse = std::array<float, pulseFrames>;
struct Mode { float frequency, gain, decay; };
constexpr float fill[] = {1.11f, .96f, 1.06f, .94f, .88f, 1.03f, 1.05f, 1.10f,
                          .94f, 1.04f, .98f, .87f, .98f, .89f, 1.03f, 1.11f};
constexpr float lash[] = {.91f, .82f, 1.46f, .67f, 1.19f, .73f, .68f, 1.09f,
                          .96f, 1.32f, .77f, 1.25f, 1.08f, .74f, 1.17f, .86f};

float randomUnit(std::uint32_t& seed) {
    seed ^= seed << 13;
    seed ^= seed >> 17;
    seed ^= seed << 5;
    return static_cast<float>(seed >> 8) / 16777216.f;
}

Pulse pipe(float volume, float length, float speed, float loss, float attack, float body,
           float scale, std::span<const Mode> modes) {
    attack *= volume;
    body *= volume;
    Pulse output{}, tail{};
    float sum = 0, tailSum = 0;
    for (int i = 0; i < pulseFrames; ++i) {
        const float age = static_cast<float>(i) / audioSampleRate;
        float reflection = 1;
        for (int bounce = 0; bounce < 6; ++bounce) {
            const auto order = static_cast<float>(bounce);
            const float travel = age - order * 2 * length / speed;
            if (travel < 0) break;
            const float opening = attack * (1 + .43f * order);
            const float pressure = std::exp(-travel / body);
            output[i] += reflection * (pressure - std::exp(-travel / opening)
                - (body - opening) / (.0015f - body) * (std::exp(-travel / .0015f) - pressure));
            reflection *= loss;
        }
        for (const auto& mode : modes) {
            output[i] += mode.gain * std::sin(tau * mode.frequency * scale * age)
                * std::exp(-age / mode.decay);
        }
        const float fade = std::clamp((.022f - age) / .002f, 0.f, 1.f);
        tail[i] = age * std::exp(-age / .001f) * fade;
        output[i] *= fade;
        sum += output[i];
        tailSum += tail[i];
    }
    const float radiation = sum / tailSum;
    const float displacement = std::pow(volume, 1.2f);
    for (int i = 0; i < pulseFrames; ++i) {
        output[i] = (output[i] - radiation * tail[i]) * displacement;
    }
    return output;
}

Pulse exhaustResponse(const EngineGeometry& g, int b, float volume, bool exterior) {
    const float bank = static_cast<float>(b);
    double primary = 0;
    int count = 0;
    for (int i = 0; i < g.cylinders; ++i) {
        if (g.banks[i] == b) {
            primary += g.headers[i];
            ++count;
        }
    }
    const float collector = static_cast<float>(g.collectors[b]);
    const float reference = b % 2 ? .752f + 4.49f / 6 : .705f + 4.16f / 6;
    const float scale = reference / (static_cast<float>(primary / count) + collector);
    const Mode modes[] = {{151 + 8 * bank, .26f, .0049f}, {238 + 13 * bank, .36f, .0031f},
        {683 + 29 * bank, .31f, .0019f}, {1530 - 42 * bank, .16f, .0014f}, {3120, .085f, .0007f}};
    const Mode modes1989[] = {{122 + 9 * bank, exterior ? .71f : .57f, .0052f},
        {203 + 13 * bank, .47f, .0035f}, {345 + 18 * bank, .38f, .0025f}, {683 + 29 * bank, .24f, .0016f},
        {1530 - 42 * bank, .11f, .0012f}, {3120, .085f, .0007f},
        {1760 - 55 * bank, exterior ? .12f : 0.f, .0010f}, {2840 + 85 * bank, exterior ? .11f : 0.f, .00074f}};
    return pipe(volume, collector, hotGas, -.54f, exterior ? .0000312f : .000048f, .00031f, scale,
                g.voice1989 ? std::span<const Mode>(modes1989) : std::span<const Mode>(modes));
}

Pulse intakeResponse(const EngineGeometry& g, float volume) {
    constexpr Mode runners[] = {{395, .55f, .0028f}, {1280, .37f, .0014f}, {2420, .12f, .0008f}};
    constexpr Mode trumpets[] = {{224, .49f, .0035f}, {395, .57f, .0026f},
                                 {1280, .25f, .0013f}, {2420, .14f, .0008f}};
    const auto runner = static_cast<float>(g.intake);
    return pipe(volume, runner, 345, -.69f, .00011f, .00043f, .194f / runner,
                g.voice1989 ? std::span<const Mode>(trumpets) : std::span<const Mode>(runners));
}

Pulse valveResponse(float volume) {
    Pulse valves{};
    for (int i = 0; i < EngineSound::valveFrames; ++i) {
        const float t = static_cast<float>(i) / audioSampleRate;
        valves[i] = .21f * std::sin(tau * 1620 * t / volume) * std::exp(-1020 * t)
                  + .34f * std::sin(tau * 3460 * t / volume) * std::exp(-1540 * t)
                  + .19f * std::sin(tau * 5120 * t / volume) * std::exp(-2010 * t);
    }
    return valves;
}

Pulse pressureFront(const Pulse& response) {
    constexpr float spacing = .000165f * audioSampleRate;
    const auto delayed = [&](float time) {
        if (time < 0) return 0.f;
        const auto i = static_cast<int>(time);
        return std::lerp(response[i], response[i + 1], time - static_cast<float>(i));
    };
    Pulse edge;
    for (int i = 0; i < pulseFrames; ++i) {
        const auto time = static_cast<float>(i);
        edge[i] = response[i] - 2 * delayed(time - spacing) + delayed(time - 2 * spacing);
    }
    return edge;
}

template<std::size_t Frames>
std::array<float, Frames> radiatedPulse(float width) {
    std::array<float, Frames> front{}, back{};
    float positive = 0, negative = 0;
    for (std::size_t i = 0; i < Frames; ++i) {
        const float time = (static_cast<float>(i) - static_cast<float>(Frames / 2)) / audioSampleRate;
        const float edge = time / width, body = time / .00098f;
        front[i] = std::exp(-.5f * edge * edge);
        back[i] = std::exp(-.5f * body * body);
        positive += front[i];
        negative += back[i];
    }
    float energy = 0;
    for (std::size_t i = 0; i < Frames; ++i) {
        front[i] -= back[i] * (positive / negative);
        energy += front[i] * front[i];
    }
    const float normalise = std::sqrt(audioSampleRate / (850 * energy));
    for (auto& sample : front) sample *= normalise;
    return front;
}

Pulse openExhaust(const Pulse& outlet, float primary, float collector) {
    constexpr int frontFrames = audioSampleRate * 8 / 1000 + 1;
    static const auto front = radiatedPulse<frontFrames>(.00019f);
    const auto at = [&](float time) {
        if (time < 0 || time >= frontFrames - 1) return 0.f;
        const int index = static_cast<int>(time);
        return std::lerp(front[index], front[index + 1], time - static_cast<float>(index));
    };
    const float collectorReturn = 2 * collector * audioSampleRate / hotGas;
    const float primaryReturn = 2 * primary * audioSampleRate / hotGas;
    Pulse wave{};
    float oldEnergy = 0, newEnergy = 0;
    for (int i = 0; i < pulseFrames; ++i) {
        const float time = static_cast<float>(i);
        const float body = i >= frontFrames / 2 ? outlet[i - frontFrames / 2] : 0.f;
        // Use the same outgoing pressure and pipe returns as the distant field.
        const float pressure = at(time) - .48f * at(time - collectorReturn)
            + .48f * at(time - collectorReturn - primaryReturn);
        const float fade = std::min(1.f, static_cast<float>(pulseFrames - i - 1) / (audioSampleRate * .002f));
        wave[i] = fade * (.50f * body + .57f * pressure);
        newEnergy += wave[i] * wave[i];
        oldEnergy += outlet[i] * outlet[i];
    }
    const float level = std::sqrt(oldEnergy / newEnergy);
    for (auto& sample : wave) sample *= level;
    return wave;
}

void ring(std::span<float> pressure, float time, std::span<const float> impulse, float level) {
    const float onset = std::max(0.f, time);
    const auto start = static_cast<std::size_t>(onset);
    const float fraction = onset - static_cast<float>(start);
    const float first = level * (1 - fraction), second = level * fraction;
    auto* out = pressure.data() + start;
    out[0] += first * impulse[0];
    for (std::size_t i = 1; i < impulse.size(); ++i) {
        out[i] += first * impulse[i] + second * impulse[i - 1];
    }
    out[impulse.size()] += second * impulse.back();
}

void place(EngineSound::Cycle& cycle, float period, float time, const Pulse& wave, float level,
           float EnginePressure::*channel) {
    constexpr int phases = EngineSound::phaseSamples;
    const float start = time * phases / period;
    const float advance = period * audioSampleRate / phases;
    const int stop = static_cast<int>(start + (pulseFrames - 1) / advance);
    for (int point = static_cast<int>(std::ceil(start)); point < stop; ++point) {
        const float t = (static_cast<float>(point) - start) * advance;
        const int i = static_cast<int>(t);
        const float sample = std::lerp(wave[i], wave[i + 1], t - static_cast<float>(i));
        cycle[point % phases].*channel += level * sample;
    }
}

void validate(const EngineGeometry& g) {
    const auto bounded = [](double value, double lo, double hi) {
        return std::isfinite(value) && value >= lo && value <= hi;
    };
    if (g.cylinders < 1 || g.cylinders > 16 || (g.bankCount != 1 && g.bankCount != 2 && g.bankCount != 4)
        || g.idleRpm < 600 || g.redlineRpm <= g.idleRpm || g.redlineRpm > EngineSound::lastRpm
        || !bounded(g.litres, .5, 8) || !bounded(g.intake, .05, 1.5)
        || g.timingTeeth < 1 || g.timingTeeth > 60 || g.firingAngles[0] != 0
        || !std::ranges::all_of(g.harmonics, [&](double h) { return bounded(h, 0, 4); })) {
        throw std::invalid_argument("Invalid engine audio geometry");
    }
    unsigned cylinders = 0, banks = 0;
    for (int i = 0; i < g.cylinders; ++i) {
        const int order = g.firingOrder[i] - 1;
        const int bank = g.banks[i];
        if (order < 0 || order >= g.cylinders || (cylinders & (1u << order)) || bank < 0
            || bank >= g.bankCount || !bounded(g.firingAngles[i], 0, 719.999)
            || (i != 0 && g.firingAngles[i] <= g.firingAngles[i - 1])
            || !bounded(g.headers[i], .05, 4) || !bounded(g.collectors[bank], .05, 3)) {
            throw std::invalid_argument("Invalid firing order or exhaust path");
        }
        cylinders |= 1u << order;
        banks |= 1u << bank;
    }
    if (banks != (1u << g.bankCount) - 1) throw std::invalid_argument("Empty exhaust bank");
}

} // namespace

struct EngineStrokes {
    struct Outlet { Pulse wave{}, edge{}; };
    std::array<Outlet, 4> cabin{}, exterior{}, trackside{};
    Pulse induction, valve;
    std::array<float, EngineSound::phaseSamples> crank{}, timing{};
    std::array<float, 16> arrival{}, scavenging{};

    EngineStrokes(const EngineGeometry& g, float volume)
        : induction(intakeResponse(g, volume)), valve(valveResponse(volume)) {
        for (int bank = 0; bank < g.bankCount; ++bank) {
            for (bool open : {false, true}) {
                auto& outlet = open ? exterior[bank] : cabin[bank];
                outlet.wave = exhaustResponse(g, bank, volume, open);
                outlet.edge = pressureFront(outlet.wave);
            }
            float primary = 0;
            int count = 0;
            for (int cylinder = 0; cylinder < g.cylinders; ++cylinder) {
                if (g.banks[cylinder] == bank) {
                    primary += static_cast<float>(g.headers[cylinder]);
                    ++count;
                }
            }
            auto& open = trackside[bank];
            open.wave = openExhaust(exterior[bank].wave, primary / static_cast<float>(count),
                                   static_cast<float>(g.collectors[bank]));
            open.edge = pressureFront(open.wave);
        }
        for (int i = 0; i < g.cylinders; ++i) {
            arrival[i] = static_cast<float>(g.headers[i] * audioSampleRate / hotGas);
            scavenging[i] = std::sin(tau * static_cast<float>(g.firingAngles[i] / 720) + .45f);
        }
        const float primary = static_cast<float>(g.harmonics[0]) * (g.cylinders == 10 ? 1.95f : 1.26f);
        const float secondary = static_cast<float>(g.harmonics[1]) * 1.18f;
        const float tertiary = static_cast<float>(g.harmonics[2]);
        for (int i = 0; i < EngineSound::phaseSamples; ++i) {
            const float angle = 2 * tau * static_cast<float>(i) / EngineSound::phaseSamples;
            crank[i] = primary * std::sin(angle) + secondary * std::sin(2 * angle + .8f)
                     + tertiary * std::sin(3 * angle + 1.5f);
            timing[i] = std::sin(static_cast<float>(g.timingTeeth) * angle + .53f * std::sin(angle * .5f));
        }
    }
};

EngineSound::EngineSound(const EngineGeometry& g) : geometry(g) {
    validate(g);
    const float volume = std::cbrt(static_cast<float>(g.litres * 4 / g.cylinders));
    for (int slot = 0; slot < g.cylinders; ++slot) {
        firingPhase[g.firingOrder[slot] - 1] = static_cast<float>(g.firingAngles[slot]) / 720;
    }
    if (g.voice1989) {
        strokes = std::make_unique<const EngineStrokes>(g, volume);
        return;
    }
    for (int b = 0; b < g.bankCount; ++b) exhaust[b] = exhaustResponse(g, b, volume, false);
    const auto induction = intakeResponse(g, volume);
    const auto valves = valveResponse(volume);
    cycles.resize(rows);
    std::array<float, phaseSamples> crankcase;
    for (int phase = 0; phase < phaseSamples; ++phase) {
        const float angle = 2 * tau * static_cast<float>(phase) / phaseSamples;
        crankcase[phase] = static_cast<float>(g.harmonics[0]) * std::sin(angle)
            + static_cast<float>(g.harmonics[1]) * std::sin(2 * angle + .8f)
            + static_cast<float>(g.harmonics[2]) * std::sin(3 * angle + 1.5f)
            + .08f * std::sin(static_cast<float>(g.timingTeeth) * angle);
    }
    for (int row = 0; row < rows; ++row) {
        const auto rpm = static_cast<float>(firstRpm + row * stepRpm);
        const float period = 120 / rpm;
        auto& cycle = cycles[row];
        for (int slot = 0; slot < g.cylinders; ++slot) {
            const int cylinder = g.firingOrder[slot] - 1;
            const int bank = g.banks[cylinder];
            const float firing = static_cast<float>(g.firingAngles[slot]) * period / 720;
            const float arrival = firing + static_cast<float>(g.headers[cylinder]) / hotGas;
            if (g.bankCount == 1) {
                place(cycle, period, arrival, exhaust[bank], fill[cylinder] * .68f, &EnginePressure::left);
            } else {
                place(cycle, period, arrival, exhaust[bank], fill[cylinder],
                      bank % 2 ? &EnginePressure::right : &EnginePressure::left);
            }
            place(cycle, period, firing + .0006f, induction, fill[cylinder], &EnginePressure::intake);
            const auto seat = .40f + .65f * rpm / static_cast<float>(g.redlineRpm);
            const int inlet = (slot + g.cylinders - g.cylinders / 2) % g.cylinders;
            const int outlet = (slot + 2) % g.cylinders;
            place(cycle, period, firing + .18f * 10 / rpm, valves, lash[inlet] * seat, &EnginePressure::metal);
            place(cycle, period, firing + .71f * 10 / rpm, valves, lash[outlet] * seat * .63f, &EnginePressure::metal);
        }
        for (int phase = 0; phase < phaseSamples; ++phase) {
            if (g.bankCount == 1) cycle[phase].right = cycle[phase].left;
            cycle[phase].metal += .27f * crankcase[phase];
        }
    }
}

EngineSound::~EngineSound() = default;

bool EngineSound::matches(const EngineGeometry& g) const {
    const auto& source = geometry;
    return source.family == g.family && source.litres == g.litres && source.idleRpm == g.idleRpm
        && source.redlineRpm == g.redlineRpm && source.cylinders == g.cylinders && source.bankCount == g.bankCount
        && source.firingOrder == g.firingOrder && source.firingAngles == g.firingAngles && source.banks == g.banks
        && source.headers == g.headers && source.collectors == g.collectors && source.intake == g.intake
        && source.harmonics == g.harmonics && source.timingTeeth == g.timingTeeth && source.voice1989 == g.voice1989;
}

float EngineSound::missedExhaust(std::uint32_t cylinders, float phase, float rpm, float bankBias) const {
    cylinders &= (1u << geometry.cylinders) - 1;
    const float period = 120 / std::max(static_cast<float>(firstRpm), rpm);
    const float samples = period * audioSampleRate;
    float missing = 0;
    while (cylinders) {
        const int cylinder = std::countr_zero(cylinders);
        cylinders &= cylinders - 1;
        const int bank = geometry.banks[cylinder];
        const float weight = geometry.bankCount == 1 ? .68f : bank % 2 ? 1 - bankBias : bankBias;
        const float firing = firingPhase[cylinder] + static_cast<float>(geometry.headers[cylinder]) / (period * hotGas);
        float turns = phase - firing;
        turns -= std::floor(turns);
        for (float age = turns * samples; age < pulseFrames - 1; age += samples) {
            const int i = static_cast<int>(age);
            missing += weight * fill[cylinder] * std::lerp(exhaust[bank][i], exhaust[bank][i + 1],
                                                           age - static_cast<float>(i));
        }
    }
    return missing;
}

void EngineStrokeVoice::reset(unsigned identity) {
    *this = EngineStrokeVoice{};
    random_ = (0x895ab317u ^ (0x9e3779b9u * identity)) | 1u;
    phase_ = .5f + .5f * noise();
}

float EngineStrokeVoice::noise() {
    return randomUnit(random_);
}

void EngineStrokeVoice::render(const EngineSound& sound, const Motor& motor, float rpm, float pitch,
                               bool exterior, bool trackside) {
    const auto& g = sound.geometry;
    const auto& strokes = *sound.strokes;
    const auto& pipes = trackside ? strokes.trackside : exterior ? strokes.exterior : strokes.cabin;
    const auto bounded = [](double value, double maximum) {
        return std::isfinite(value) ? static_cast<float>(std::clamp(value, 0., maximum)) : 0.f;
    };
    const float gas = bounded(motor.gas, 1);
    const float damage = bounded(motor.damage, 1);
    const float idle = static_cast<float>(g.idleRpm), limit = static_cast<float>(g.redlineRpm);
    const float remaining = bounded(motor.shiftRemaining, 1);
    constexpr float dt = 1.f / audioSampleRate;
    for (auto& channel : pressure_) {
        std::move(channel.begin() + audioBlockFrames, channel.end(), channel.begin());
        std::fill_n(channel.end() - audioBlockFrames, audioBlockFrames, 0.f);
    }
    if (!started_ || rpm_ == 0) rpm_ = rpm;
    if (!started_) {
        airbox_ = load_ = gas;
        shift_ = remaining;
    } else if (gear_ != motor.gear) {
        blip_ = gear_ > motor.gear && motor.gear > 0 && std::max(rpm, rpm_) > .285f * limit;
        shift_ = remaining > 0 ? remaining : (blip_ ? .060f : .046f);
        if (rpm > 0 && gear_ > 0 && motor.gear > gear_ && rpm_ > .65f * limit && load_ > .42f) {
            constexpr float peaks[] = {.004f, .0044f, .0047f, .006f, .0098f, .013f};
            constexpr float levels[] = {2.f, 1.5f, .58f, 1.45f, .67f, .32f};
            for (std::size_t i = 0; i < std::size(peaks); ++i) {
                ring(pressure_[0], peaks[i] * audioSampleRate, pipes[0].wave, levels[i]);
            }
        }
    }
    started_ = rpm > 0;
    gear_ = motor.gear;
    if (gas > .55f) {
        hot_ = true;
        overrun_ = 0;
    } else if (gas < .15f && hot_) {
        if (rpm > .505f * limit && shift_ == 0) overrun_ = .38f;
        hot_ = false;
    }

    const float previousWander = wander_;
    wander_ = .62f * wander_ + .74f * (2 * (noise() + noise() + noise()) - 3);
    const auto phaseOf = [&](int slot) {
        return slot == g.cylinders ? 1.f : sound.firingPhase[g.firingOrder[slot] - 1];
    };
    int slot = 1;
    while (phaseOf(slot) <= phase_ && slot < g.cylinders) ++slot;
    float next = phaseOf(slot);
    const auto fire = [&](float time, float speed, int stroke) {
        const int cylinder = g.firingOrder[stroke] - 1;
        const int bank = g.banks[cylinder], side = bank % 2;
        const float jitter = noise(), charge = noise(), cut = noise(), pop = noise();
        const float closed = 1 - load_, variation = closed * closed, drive = load_ * load_;
        const float uneven = std::clamp((idle + 1600 - speed) / 1600, 0.f, 1.f) * variation;
        float intensity = fill[cylinder] * (1 + (charge - .5f) * (.25f + .87f * variation));
        intensity *= (1 + load_ * (.28f * (charge - .5f) + 1.48f * (fill[cylinder] - 1)))
                   * (1 + uneven * (.35f - (cut < .26f ? 1.1f : 0.f)));
        const float opening = std::max(0.f, load_ - airbox_);
        const float scavenging = strokes.scavenging[stroke];
        if (!(motor.misfire & (1u << cylinder))) {
            const bool cutting = speed > limit * .988f && load_ > .6f && limiterAge_ < .027f;
            const bool weak = cutting || cut < std::max(0.f, damage - .2f) * .52f;
            float level = (.53f + .60f * load_) * intensity * (weak ? .07f : 1.f);
            if (overrun_ > 0 && pop < .022f) level += 1 + 1.6f * charge;
            level *= (1 + .25f * opening) * (1 + drive * (.30f * scavenging - .21f));
            if (g.bankCount == 1) level *= .68f;
            const float arrival = time + strokes.arrival[cylinder] + (jitter - .5f) * audioSampleRate
                * (.000088f + .00027f * variation + .000082f * load_);
            ring(pressure_[side], arrival, pipes[bank].wave, level);
            if (drive > .001f) {
                const float edge = level * drive * (.41f + .42f * pop) * (1 + .55f * opening)
                    * (trackside ? .68f : 1.f);
                ring(pressure_[side], arrival, pipes[bank].edge, edge);
            }
        }
        const float intake = (.10f + .81f * load_ * std::sqrt(load_)) * intensity
            * (1.13f - .26f * static_cast<float>(bank)) * (1 + .70f * opening)
            * (1 + drive * (.25f * scavenging - .08f));
        ring(pressure_[2], time + .0006f * audioSampleRate, strokes.induction, intake);
        const float seat = (.40f + .65f * speed / limit) * (.68f + .64f * jitter);
        const float interval = 10 * audioSampleRate / (std::max(600.f, speed) * pitch);
        const auto valves = std::span(strokes.valve).first(EngineSound::valveFrames);
        const int inlet = g.firingOrder[(stroke + g.cylinders - g.cylinders / 2) % g.cylinders] - 1;
        const int outlet = g.firingOrder[(stroke + 2) % g.cylinders] - 1;
        ring(pressure_[3], time + .18f * interval, valves, lash[inlet] * seat);
        ring(pressure_[3], time + .71f * interval, valves, lash[outlet] * seat * .63f);
    };

    constexpr int phaseSamples = EngineSound::phaseSamples;
    // Randomly placed, energy-scaled impulses excite the pipes with the
    // same average noise power as a continuous turbulent flow.
    constexpr int flowInterval = 96;
    const float flowScale = std::sqrt(3.f * flowInterval * 44100 / audioSampleRate);
    const float firingFraction = 1.f - static_cast<float>(std::popcount(motor.misfire & ((1u << g.cylinders) - 1)))
        / static_cast<float>(g.cylinders);
    for (int i = 0; i < audioBlockFrames; ++i) {
        const float blend = static_cast<float>(i + 1) / audioBlockFrames;
        const float target = shift_ > 0 ? (blip_ ? .82f : .04f * gas) : gas;
        load_ += .001487f * (target - load_); // 14 ms butterfly response
        airbox_ += .000245f * (load_ - airbox_); // 85 ms plenum response
        shift_ = std::max(0.f, shift_ - dt);
        overrun_ = std::max(0.f, overrun_ - dt);
        limiterAge_ += dt;
        if (limiterAge_ >= .069f) limiterAge_ -= .069f;
        const float rev = std::lerp(rpm_, rpm, blend);
        const float wobble = std::lerp(previousWander, wander_, blend) * (16 + .055f * std::max(0.f, idle + 1400 - rev));
        const float speed = std::clamp(rev + wobble, 0.f, static_cast<float>(EngineSound::lastRpm));
        if (rpm > 0 && i % flowInterval == 0) {
            const auto time = static_cast<float>(i);
            const float flow = flowScale * (.008f + .024f * load_ + .016f * load_ * speed / limit);
            for (int bank = 0; bank < g.bankCount && firingFraction > 0; ++bank) {
                const float amount = flow * firingFraction * (g.bankCount == 1 ? .68f : 1.f) * (2 * noise() - 1);
                ring(pressure_[bank % 2], time + flowInterval * noise(), pipes[bank].wave, amount);
            }
            const float amount = flow * (2 * noise() - 1);
            ring(pressure_[2], time + flowInterval * noise(), strokes.induction, amount);
        }
        const float advance = speed * pitch * (dt / 120);
        phase_ += advance;
        while (advance > 0 && phase_ >= next) {
            const float time = static_cast<float>(i) - (phase_ - next) / advance;
            if (slot == g.cylinders) {
                phase_ -= 1;
                slot = 0;
            }
            if (rpm > 0) fire(time, speed, slot);
            next = phaseOf(++slot);
        }
        const float phase = phase_ * phaseSamples;
        const auto a = static_cast<int>(phase) % phaseSamples, b = (a + 1) % phaseSamples;
        const float fraction = phase - std::floor(phase);
        pressure_[3][i] = pressure_[3][i] * (exterior ? .90f : .58f)
            + (.32f + .39f * load_) * std::lerp(strokes.crank[a], strokes.crank[b], fraction)
            + (.020f + .027f * speed / limit) * std::lerp(strokes.timing[a], strokes.timing[b], fraction);
    }
    rpm_ = rpm;
    if (g.bankCount == 1) std::copy_n(pressure_[0].begin(), audioBlockFrames, pressure_[1].begin());
}

EnginePressure EngineStrokeVoice::at(std::size_t frame) const {
    return {pressure_[0][frame], pressure_[1][frame], pressure_[2][frame], pressure_[3][frame]};
}

EngineRoar::EngineRoar() : near_(radiatedPulse<pulseFrames>(.00011f)), far_(radiatedPulse<pulseFrames>(.00038f)) {
    silence();
}

void EngineRoar::silence() {
    random_ = 1989;
    for (auto& voice : voices_) {
        voice = {};
        voice.phase = randomUnit(random_);
    }
    for (auto& ear : pressure_) ear.fill(0);
}

void EngineRoar::emit(float at, float left, float right, float shade) {
    const int start = static_cast<int>(at);
    const float second = at - static_cast<float>(start), first = 1 - second;
    auto* l = pressure_[0].data() + start;
    auto* r = pressure_[1].data() + start;
    const float onset = first * std::lerp(near_.front(), far_.front(), shade);
    l[0] += onset * left;
    r[0] += onset * right;
    for (int i = 1; i < pulseFrames; ++i) {
        const float bright = near_[i] * first + near_[i - 1] * second;
        const float dark = far_[i] * first + far_[i - 1] * second;
        const float wave = std::lerp(bright, dark, shade);
        l[i] += wave * left;
        r[i] += wave * right;
    }
    const float tail = second * std::lerp(near_.back(), far_.back(), shade);
    l[pulseFrames] += tail * left;
    r[pulseFrames] += tail * right;
}

void EngineRoar::renderVoice(Voice& voice, const Motor* motor, float diffuseGain, float passingGain) {
    float rate = voice.rate, pitch = voice.pitch, shade = voice.shade, left = 0, right = 0;
    if (motor) {
        voice.profile = motor->profile;
        pitch = std::isfinite(motor->doppler) ? static_cast<float>(std::clamp(motor->doppler, .68, 1.45)) : 1.f;
        const float gain = diffuseGain + passingGain;
        if (passingGain > 0 && motor->directTravelTime >= 0 && std::isfinite(motor->directDoppler)) {
            const auto directPitch = static_cast<float>(std::clamp(motor->directDoppler, .68, 1.45));
            pitch = std::lerp(pitch, directPitch, passingGain / gain);
        }
        rate = static_cast<float>(std::min(motor->rpm, double(EngineSound::lastRpm))) * pitch / 120;
        shade = std::isfinite(motor->travelTime)
            ? static_cast<float>(std::clamp(motor->travelTime * 343 / 760, 0., 1.)) : 0.f;
        const float pan = std::isfinite(motor->pan) ? static_cast<float>(std::clamp(motor->pan, -1., 1.)) * .80f : 0.f;
        left = gain * std::sqrt(1 - pan);
        right = gain * std::sqrt(1 + pan);
    }
    if (!voice.profile) return;
    if (voice.rate == 0) {
        voice.rate = rate;
        voice.pitch = pitch;
        voice.shade = shade;
    }

    const auto& sound = *voice.profile;
    const auto& g = sound.geometry;
    constexpr float seconds = static_cast<float>(audioBlockFrames) / audioSampleRate;
    constexpr float bounce = .48f;
    const float normalise = 1 / std::sqrt(1 + 2 * bounce * bounce);
    const float end = voice.phase + seconds * (voice.rate + rate) * .5f;
    for (int turn = 0; turn <= static_cast<int>(end); ++turn) {
        for (int slot = 0; slot < g.cylinders; ++slot) {
            const int cylinder = g.firingOrder[slot] - 1;
            const float phase = static_cast<float>(turn) + sound.firingPhase[cylinder];
            if (phase <= voice.phase || phase > end || (motor && (motor->misfire & (1u << cylinder)))) continue;
            // Locate the firing within the block using the changing Doppler-shifted revs.
            const float cycles = (phase - voice.phase) / seconds;
            const float fraction = std::clamp(2 * cycles
                / (voice.rate + std::sqrt(std::max(0.f, voice.rate * voice.rate + 2 * (rate - voice.rate) * cycles))), 0.f, 1.f);
            const float scale = audioSampleRate / (hotGas * std::lerp(voice.pitch, pitch, fraction));
            const int bank = g.banks[cylinder];
            const float primary = static_cast<float>(g.headers[cylinder]) * scale;
            const float collector = static_cast<float>(g.collectors[bank]) * scale;
            const float arrival = fraction * audioBlockFrames + primary;
            const float charge = (fill[cylinder] * (bank % 2 ? .51f : 1.f) + randomUnit(random_) - .50f) * normalise;
            const float l = charge * std::lerp(voice.left, left, fraction);
            const float r = charge * std::lerp(voice.right, right, fraction);
            const float depth = std::lerp(voice.shade, shade, fraction);
            emit(arrival, l, r, depth);
            emit(arrival + 2 * collector, -bounce * l, -bounce * r, depth);
            emit(arrival + 2 * (collector + primary), bounce * l, bounce * r, depth);
        }
    }
    voice.phase = end - std::floor(end);
    voice.rate = motor ? rate : 0;
    voice.pitch = pitch;
    voice.shade = shade;
    voice.left = left;
    voice.right = right;
    if (!motor) voice.profile.reset();
}

void EngineRoar::render(const AudioFrame& frame, const std::array<float, audioMaxMotors>& passingGains,
                        float level, float bedGain, std::span<float> mix) {
    struct Source {
        const Motor* motor = nullptr;
        float diffuse = 0, passing = 0;
    };
    std::array<Source, audioMaxMotors> field{};
    float power = 0;
    for (std::size_t i = 0; i < std::min(frame.count, frame.motors.size()); ++i) {
        const auto& motor = frame.motors[i];
        if (!motor.profile || !std::isfinite(motor.rpm) || motor.rpm <= 0) continue;
        const auto slot = frame.stableIdentities && motor.identity > 0 && motor.identity <= audioMaxMotors
            ? motor.identity - 1 : i;
        const float diffuse = std::isfinite(motor.ambientGain)
            ? static_cast<float>(std::clamp(motor.ambientGain, 0., 1.)) : 0.f;
        if (diffuse == 0 && passingGains[slot] == 0) continue;

        // Use the present distance for loudness across both paths. The close lift
        // is bounded when the car passes right beside the microphone.
        const double range = std::isfinite(motor.travelTime) ? 343 * std::max(0., motor.travelTime) : 0.;
        const double nearRange = range / 9.;
        const double closeLift = 1 + 1.6 / (1 + nearRange * nearRange);
        const auto rangeGain = static_cast<float>(closeLift / std::hypot(1., range / 185.));
        field[slot] = {&motor, diffuse * rangeGain, passingGains[slot] * rangeGain};
        power += field[slot].diffuse * field[slot].diffuse;
    }
    // Limit the field's expected power without flattening individual pressure pulses.
    const float density = power / (1.10f * 1.10f);
    const float trim = bedGain * .675f / std::sqrt(std::sqrt(1 + density * density));
    for (std::size_t i = 0; i < voices_.size(); ++i) {
        const auto& source = field[i];
        renderVoice(voices_[i], source.motor, trim * source.diffuse, source.passing);
    }
    for (std::size_t ear = 0; ear < pressure_.size(); ++ear) {
        auto& wave = pressure_[ear];
        for (int i = 0; i < audioBlockFrames; ++i) mix[i * 2 + ear] += level * wave[i];
        std::move(wave.begin() + audioBlockFrames, wave.end(), wave.begin());
        std::fill_n(wave.end() - audioBlockFrames, audioBlockFrames, 0.f);
    }
}

std::shared_ptr<const EngineSound> makeEngineSound(const EngineGeometry& geometry) {
    static std::mutex mutex;
    static std::vector<std::weak_ptr<const EngineSound>> cache;
    const std::scoped_lock lock(mutex);
    std::erase_if(cache, [](const auto& profile) { return profile.expired(); });
    for (const auto& profile : cache) {
        if (auto sound = profile.lock(); sound && sound->matches(geometry)) return sound;
    }
    const auto sound = std::make_shared<const EngineSound>(geometry);
    cache.emplace_back(sound);
    return sound;
}

} // namespace df
