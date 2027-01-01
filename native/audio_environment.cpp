#include "audio_environment.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>

namespace df {
namespace {

constexpr float tau = 2 * std::numbers::pi_v<float>;
constexpr float dt = 1.f / audioSampleRate;

float limit(double v, double min = 0, double max = 1) {
    return std::isfinite(v) ? static_cast<float>(std::clamp(v, min, max)) : 0.f;
}

float panLeft(float pan) { return 1 - .78f * pan; }
float panRight(float pan) { return 1 + .78f * pan; }

float spin(float& phase, float frequency) {
    phase += frequency * dt;
    if (phase >= 1) phase -= 1;
    return tau * phase;
}

} // namespace

float EnvironmentAudio::noise() {
    seed_ ^= seed_ << 13;
    seed_ ^= seed_ >> 17;
    seed_ ^= seed_ << 5;
    return static_cast<float>(seed_ >> 8) * (2.f / 16777216) - 1;
}

float EnvironmentAudio::chance() {
    return (noise() + 1) * .5f;
}

void EnvironmentAudio::Reflection::clear() {
    bright.fill(0);
    dark.fill(0);
    dry.fill(0);
    previous.fill({});
    next = dryNext = 0;
    shallow = deep = 0;
}

void EnvironmentAudio::Reflection::render(const AudioFrame& frame, const AudioPreferences& mix,
                                          std::span<float> output) {
    const auto& room = frame.ambience.room;
    const float direct = mix.level(AudioLayer::direct);
    const float strength = frame.microphone == Microphone::cockpit ? .46f
        : frame.microphone == Microphone::trackside ? 1.f : .82f;
    constexpr float soundSpeed = 343;
    std::array<Tap, 19> taps;
    std::array<std::size_t, 19> active{};
    std::size_t count = 0;
    const auto add = [&](int index, float seconds, float gain, float pan, AudioLayer layer) {
        if (gain == 0 && previous[index].left == 0 && previous[index].right == 0) return;
        gain *= strength * mix.level(layer);
        const auto delay = static_cast<std::size_t>(std::clamp(std::lround(seconds * audioSampleRate), 1l, 26382l));
        taps[index] = {delay, gain * (1 - .64f * pan), gain * (1 + .64f * pan)};
        if (gain || previous[index].left || previous[index].right) active[count++] = static_cast<std::size_t>(index);
    };
    float first = .50f;
    const SoundSurface surfaces[]{room.left, room.right, room.stand, room.building, room.roof, room.hill};
    for (int i = 0; i < 6; ++i) {
        const auto& surface = surfaces[i];
        const float delay = 2 * limit(surface.distance, 0, 300) / soundSpeed;
        const float gain = limit(surface.gain);
        if (gain) first = std::min(first, delay);
        const auto layer = i < 2 ? AudioLayer::walls : i < 5 ? AudioLayer::structures : AudioLayer::echoes;
        add(i, delay, gain, limit(surface.pan, -1, 1), layer);
    }
    const float pair = std::sqrt(limit(room.left.gain) * limit(room.right.gain));
    const float roof = limit(room.roof.gain);
    const float span = (pair > 0 ? limit(room.left.distance, 0, 300) + limit(room.right.distance, 0, 300)
                        : 2 * limit(room.roof.distance, 0, 300)) / soundSpeed;
    constexpr float pan[]{.62f, -.74f, .47f, -.38f};
    float gain = (pair + roof) * .31f;
    for (int i = 0; i < 4; ++i) {
        const float delay = static_cast<float>(2 + i) * span;
        add(6 + i, delay, delay < .54f ? gain : 0, pan[i], AudioLayer::echoes);
        gain *= .69f;
    }
    const float scatter = std::min(1.f, pair + roof + limit(room.stand.gain)
                                   + limit(room.building.gain) + limit(room.hill.gain));
    constexpr float offsets[]{.081f, .107f, .139f, .176f, .209f, .257f, .316f, .387f, .464f};
    gain = .14f * scatter;
    for (int i = 0; i < 9; ++i) {
        add(10 + i, first + offsets[i] * (1 - first / .52f), gain, i % 2 ? -.82f : .82f, AudioLayer::echoes);
        gain *= .68f + .22f * scatter;
    }
    constexpr auto mask = 32767u;
    const float denominator = std::max(1.f, static_cast<float>(output.size() / 2 - 1));
    for (std::size_t i = 0; i < output.size(); i += 2) {
        const float dryL = output[i], dryR = output[i + 1];
        const float mono = .5f * (dryL + dryR);
        shallow += mono - dry[(dryNext + dry.size() - 5) % dry.size()];
        deep += mono - dry[dryNext];
        dry[dryNext] = mono;
        dryNext = (dryNext + 1) % dry.size();
        bright[next] = shallow * .20f;
        dark[next] = deep / 17;
        output[i] = dryL * direct;
        output[i + 1] = dryR * direct;
        const float f = static_cast<float>(i / 2) / denominator;
        for (std::size_t k = 0; k < count; ++k) {
            const std::size_t index = active[k];
            const auto& line = index >= 5 ? dark : bright;
            const auto& now = taps[index];
            const auto& before = previous[index];
            const float nextValue = line[(next - now.delay) & mask];
            const float lastValue = line[(next - before.delay) & mask];
            output[i] += std::lerp(lastValue * before.left, nextValue * now.left, f);
            output[i + 1] += std::lerp(lastValue * before.right, nextValue * now.right, f);
        }
        next = (next + 1) & mask;
    }
    previous = taps;
    if (count == 0 && shallow * shallow + deep * deep < 1e-10f) shallow = deep = 0;
}

void EnvironmentAudio::Crowd::sample(EnvironmentAudio& rng, float activity, float cheer, float pan,
                                     float clapGain, float cheerGain, float& left, float& right) {
    envelope += (cheer > envelope ? .00015f : .000012f) * (cheer - envelope);
    wait -= dt;
    if (wait <= 0 && activity + envelope > .005f) {
        auto voice = std::ranges::find_if(voices, [](const Voice& v) { return v.remaining <= 0; });
        if (voice != voices.end()) {
            voice->clap = rng.chance() < .50f + .27f * envelope;
            voice->length = voice->clap ? .022f + .037f * rng.chance() : .32f + .7f * rng.chance();
            voice->remaining = voice->length;
            voice->phase = 0;
            voice->frequency = voice->clap ? 780 + 2100 * rng.chance()
                : rng.chance() < .10f ? 1230 + 780 * rng.chance() : 142 + 280 * rng.chance();
            voice->pan = std::clamp(pan + .58f * rng.noise(), -1.f, 1.f);
        }
        wait = (.016f + .072f * rng.chance()) / (.20f + activity + 2.1f * envelope);
    }
    for (auto& voice : voices) {
        if (voice.remaining <= 0) continue;
        const float t = voice.length - voice.remaining;
        const float drift = voice.clap ? 0.f : .11f * std::sin(21 * t);
        const float phase = spin(voice.phase, voice.frequency * (1 + drift));
        const float amplitude = voice.clap
            ? clapGain * (.19f + .56f * envelope) * std::exp(-124 * t) * (.19f * std::sin(phase) + .34f * rng.noise())
            : cheerGain * (.05f + .21f * envelope) * std::sin(std::numbers::pi_v<float> * t / voice.length)
              * (.62f * std::sin(phase) + .22f * std::sin(2 * phase) + .16f * std::sin(3 * phase));
        const float value = amplitude * (.44f * activity + envelope);
        left += value * panLeft(voice.pan);
        right += value * panRight(voice.pan);
        voice.remaining -= dt;
    }
}

void EnvironmentAudio::silence() {
    acoustic_.clear();
    terrace_ = Crowd{};
    rain_ = spray_ = dropL_ = dropR_ = splash_ = bump_ = break_ = blowout_ = debris_ = 0;
    low_ = mid_ = high_ = side_ = rotorWind_ = rotorVolume_ = 0;
    pumpSpeed_ = accessoryGain_ = 0;
}

void EnvironmentAudio::render(const AudioFrame& frame, const AudioPreferences& mix, std::span<float> output) {
    const auto& a = frame.ambience;
    acoustic_.render(frame, mix, output);
    const auto level = [&](AudioLayer layer) { return mix.level(layer); };
    const float speed = limit(a.speed, 0, 150);
    const float motion = std::min(1.6f, speed / 64);
    const float close = limit(a.proximity);
    const float crosswind = limit(a.crosswind, -1, 1);
    const float wake = limit(a.wake);
    const float aero = limit(a.aero);
    const float brake = limit(a.brake);
    const float suspension = limit(a.suspension);
    const float offRoad = limit(a.offRoad);
    const float gears = limit(a.gearbox), clutch = limit(a.clutch);
    const float differential = limit(a.differential);
    const float scrape = limit(a.scrape), damage = limit(a.damage);
    const float rain = limit(a.rain), water = limit(a.water), spray = limit(a.spray);
    const float lane = limit(a.lane), gun = limit(a.wheelGun), service = limit(a.service), garage = limit(a.garage);
    const float crowd = limit(a.crowd), cheer = limit(a.cheers), crowdPan = limit(a.crowdPan, -1, 1);
    const float trackside = limit(a.trackside), rotor = limit(a.rotor), rotorPan = limit(a.rotorPan, -1, 1);
    const float electrics = limit(a.electrics), starter = limit(a.starter), firing = limit(a.firing), rundown = limit(a.rundown);
    const float fuelPump = limit(a.fuelPump), cavitation = limit(a.fuelCavitation);
    const float alternator = limit(a.alternatorRpm, 0, 22000), alternatorLoad = limit(a.alternatorLoad);
    const float belt = limit(a.beltSlip), hydraulics = limit(a.hydraulicFlow);
    const float rack = limit(a.rackSpeed), rackWear = limit(a.rackWear);
    const float internals = limit(a.internals), leaks = limit(a.leaks), running = limit(a.runningGear);
    const float airLoss = limit(a.airLoss), carcass = limit(a.carcass), rim = limit(a.rim);
    const float impactPan = limit(a.impactPan, -1, 1);
    const float tyrePan = limit(a.tyrePan, -1, 1), waterPan = limit(a.waterPan, -1, 1);
    const float suspensionPan = limit(a.suspensionPan, -1, 1);
    splash_ = std::max(splash_, limit(a.splash));
    debris_ = std::max(debris_, limit(a.debris));
    break_ = std::max(break_, limit(a.breakdown));
    blowout_ = std::max(blowout_, limit(a.blowout));
    const bool cabin = frame.microphone == Microphone::cockpit;
    const float windGain = close * level(AudioLayer::wind) * .36f * motion * motion * (cabin ? .69f : 1.f);
    const float aeroGain = close * level(AudioLayer::aero) * motion * .13f * aero;
    const float buffetGain = close * level(AudioLayer::buffeting) * motion * .30f * wake;
    const float sealGain = close * level(AudioLayer::cockpit) * (cabin ? .093f : .014f) * motion;
    const float tyreGain = close * level(AudioLayer::tyres) * motion * (.065f + .27f * offRoad);
    const float brakeGain = close * level(AudioLayer::brakes) * (.27f * brake * motion);
    const float bumpGain = close * level(AudioLayer::suspension);
    const float clutchGain = close * level(AudioLayer::clutch) * clutch;
    const float gearboxGain = close * level(AudioLayer::gearbox) * gears;
    const float diffGain = close * level(AudioLayer::differential) * differential;
    const float scrapeGain = close * level(AudioLayer::scrape) * scrape;
    const float debrisGain = level(AudioLayer::debris);
    const float crumpleGain = level(AudioLayer::crumple) * damage;
    const float rainGain = level(AudioLayer::rain), glassGain = level(AudioLayer::visor) * (cabin ? 1.f : .28f);
    const float sprayGain = level(AudioLayer::spray), splashGain = level(AudioLayer::splash);
    const float pitLane = level(AudioLayer::lane) * lane, wheelGun = level(AudioLayer::wheels) * gun;
    const float pitWork = level(AudioLayer::service) * service, workshop = level(AudioLayer::garage) * garage;
    const float background = level(AudioLayer::crowd) * crowd;
    const float cheerGain = level(AudioLayer::cheers), clapGain = level(AudioLayer::claps);
    const float perimeter = level(AudioLayer::trackside) * trackside;
    const float rotorGain = level(AudioLayer::rotor) * rotor;
    const float powerGain = level(AudioLayer::electrics) * electrics, starterGain = level(AudioLayer::starter) * starter;
    const float coughGain = level(AudioLayer::firing) * firing, coastGain = level(AudioLayer::rundown) * rundown;
    const float bearingGain = level(AudioLayer::internals) * internals, leakGain = level(AudioLayer::leaks) * leaks;
    const float runningGain = level(AudioLayer::runningGear) * running, breakGain = level(AudioLayer::breakdown);
    const float airGain = level(AudioLayer::airLoss) * airLoss, carcassGain = level(AudioLayer::carcass) * carcass;
    const float rimGain = level(AudioLayer::rim) * rim, blowoutGain = level(AudioLayer::blowout);
    const float accessory = close * level(AudioLayer::mechanics) * (cabin ? 1.f : .26f);
    if (motion + gears + clutch + differential + scrape + suspension + rain + rain_ + spray + spray_ + splash_
        + debris_ + break_ + blowout_ + bump_ + lane + gun + service + garage + crowd + cheer + trackside
        + rotor + rotorVolume_ + electrics + starter + firing + rundown + internals + leaks + running + airLoss + carcass
        + rim + terrace_.envelope + fuelPump + alternator + hydraulics + rack < .00001f) return;
    // Keep the tails and rotor running through rendering blocks while every
    // source eases between intermittent game snapshots.
    for (std::size_t i = 0; i < output.size(); i += 2) {
        const float white = noise(), other = noise();
        low_ += .016f * (white - low_);
        mid_ += .092f * (white - mid_);
        high_ += .36f * (white - high_);
        side_ += .30f * (other - side_);
        const float phase = spin(phase_, 10 + .5f * speed);
        const float chassis = std::sin(phase);
        const float gust = windGain * (mid_ - low_ + .21f * low_);
        const float leftWind = gust * panLeft(.64f * crosswind) + windGain * .26f * side_;
        const float rightWind = gust * panRight(.64f * crosswind) - windGain * .26f * side_;
        const float buffeting = buffetGain * low_ * (1 + .72f * chassis) + sealGain * (mid_ - high_);
        const float road = tyreGain * (mid_ + .24f * white + .22f * offRoad * chassis);
        const float discs = brakeGain * ((high_ - mid_) + .12f * std::sin(27 * phase) * (1 + .3f * white));
        if (suspension > 0 && chance() < suspension * .010f) bump_ = suspension * (1.1f - .5f * chance());
        bump_ *= .997f;
        const float dampers = bumpGain * bump_ * (.59f * low_ + .14f * chassis + .18f * white);
        const float drivetrain = .11f * clutchGain * (mid_ + .34f * chassis)
            + .10f * diffGain * (std::sin(5 * phase) + low_)
            + .07f * gearboxGain * (std::sin(23 * phase) + .32f * std::sin(46 * phase) + .11f * mid_);
        debris_ *= .99952f;
        const float scrapeNoise = scrapeGain * (.23f * (white - mid_) + .26f * low_ + .10f * std::sin(19 * phase));
        const float breaking = debris_ * (debrisGain * .30f * high_ * std::abs(other)
            + crumpleGain * (.34f * low_ + .12f * chassis));
        rain_ += .0009f * (rain - rain_);
        spray_ += .0008f * (spray - spray_);
        if (rain_ > 0 && chance() < rain_ * .006f) {
            float& side = other > 0 ? dropL_ : dropR_;
            side = .45f + .50f * chance();
        }
        dropL_ *= .982f;
        dropR_ *= .979f;
        splash_ *= .99963f;
        const float patter = rainGain * rain_ * (.13f * white + .26f * high_);
        const float wetRoad = .36f * sprayGain * spray_ * motion * (mid_ + .43f * white)
            + splashGain * splash_ * (.43f * low_ + .15f * mid_) * (1 + .18f * water);
        gunPhase_ += (28 + 16 * gun) * dt;
        if (gunPhase_ >= 1) gunPhase_ -= 1;
        const float ratchet = gunPhase_ < .54f ? (1 - gunPhase_ / .54f) : 0;
        const float wheel = spin(wheelPhase_, 3 + .72f * speed);
        const float pit = .26f * pitLane * mid_ + .31f * wheelGun * ratchet * (white + .36f * std::sin(61 * phase))
            + .20f * pitWork * (low_ + .43f * side_) + .13f * workshop * (low_ + .45f * std::sin(16 * phase));
        const float distant = .28f * background * (mid_ - low_ + .18f * side_);
        const float sideNoise = .20f * perimeter * (low_ + .32f * side_);
        float crowdL = distant * panLeft(crowdPan) + sideNoise;
        float crowdR = distant * panRight(crowdPan) - sideNoise;
        if (crowd > 0 || terrace_.envelope > .0001f || cheer > 0) {
            terrace_.sample(*this, crowd, cheer, crowdPan, clapGain, cheerGain, crowdL, crowdR);
        }
        float chopper = 0;
        if (rotorGain > 0 || rotorVolume_ > 0) {
            const float shaft = spin(rotor_, 390.f / 60);
            const float blades = shaft * 3;
            const float tail = spin(tailRotor_, 2 * 2010.f / 60);
            const float rotorPulse = std::exp(13 * (std::cos(blades) - 1));
            const float rotorLoad = 1 + .28f * std::cos(shaft);
            rotorWind_ += .009f * (white - rotorWind_);
            constexpr float rotorRamp = dt / .030f;
            rotorVolume_ += std::clamp(rotorGain - rotorVolume_, -rotorRamp, rotorRamp);
            chopper = rotorVolume_ * (rotorLoad * std::sin(blades) * rotorPulse
                * (1.40f + 2.80f * std::pow(rotorPulse, 8.f)) + .062f * std::sin(tail)
                + .51f * rotorWind_ * (1 + .72f * rotorPulse));
            const float sky = 1 - .72f * std::min(1.f, rotorVolume_);
            output[i] *= sky;
            output[i + 1] *= sky;
        }
        const float power = .08f * powerGain * (std::sin(23 * phase) + .24f * std::sin(41 * phase))
            + .11f * starterGain * (std::sin(19 * phase) + .48f * low_) * (1 + .31f * chassis)
            + .23f * coughGain * mid_ * (1 + chassis) + .12f * coastGain * (std::sin(7 * phase) + low_);
        float ancillaries = 0;
        if (accessory > 0) {
            accessoryGain_ += .003f * (fuelPump - accessoryGain_);
            if (fuelPump > 0 || accessoryGain_ > .0001f) {
                const float target = fuelPump > 0 ? (a.backupFuelPump ? 320.f : 265.f) - 38 * fuelPump + 14 * cavitation : 0.f;
                pumpSpeed_ += .003f * (target - pumpSpeed_);
                const float pump = spin(pumpPhase_, pumpSpeed_);
                ancillaries += (.012f + .033f * accessoryGain_) * std::min(1.f, 10 * accessoryGain_)
                    * (.62f * std::sin(pump) + std::sin(5 * pump + .31f * std::sin(pump)));
                ancillaries += cavitation * (.22f * (white - high_) * std::pow(.5f + .5f * std::sin(2 * pump + .8f), 3.f)
                    + .027f * std::sin(3 * pump));
            }
            if (alternator > 0) {
                const float pulley = spin(alternatorPhase_, alternator * (1 - belt) / 60);
                const float machine = 8 * pulley + .23f * std::sin(pulley);
                ancillaries += std::min(1.f, alternator / 4400)
                    * (.013f + .062f * alternatorLoad) * (std::sin(machine) + .24f * std::sin(2 * machine + .18f));
                if (belt > 0) {
                    const float rubber = spin(beltPhase_, 770 + .037f * alternator - 160 * belt);
                    ancillaries += .20f * std::pow(belt, 1.28f) * (.73f + .27f * std::sin(pulley + .6f))
                        * (std::sin(rubber + .58f * std::sin(pulley)) + .25f * std::sin(2 * rubber + .44f));
                }
            }
            if (hydraulics > 0) {
                const float fluid = spin(hydraulicPhase_, 210 + 735 * hydraulics);
                ancillaries += .105f * hydraulics * (std::sin(fluid) + .61f * high_ + .24f * std::sin(2 * fluid));
            }
            if (rack > 0) {
                const float teeth = spin(rackPhase_, 28 + 295 * rack);
                ancillaries += rack * ((.016f + .066f * rackWear) * std::sin(teeth) + .052f * (mid_ - low_));
            }
        }
        break_ *= .99967f;
        blowout_ *= .99960f;
        const float failed = .14f * bearingGain * (std::sin(13 * phase) + .35f * high_)
            + .36f * leakGain * high_ + .16f * runningGain * chassis * mid_
            + .45f * breakGain * break_ * (white * .34f + low_ + .13f * chassis);
        const float deflation = .45f * airGain * (high_ - low_) + .23f * carcassGain * (mid_ + .58f * low_)
            * std::pow(.5f + .5f * std::cos(wheel), 3.f) + .18f * rimGain * (std::sin(17 * wheel) + white * .55f)
            + .58f * blowoutGain * blowout_ * (mid_ + .54f * white + .63f * low_);
        const float center = buffeting + road + drivetrain + pit + power + failed + accessory * ancillaries;
        const float jet = aeroGain * (mid_ - side_ + .12f * std::sin(31 * phase));
        const float glass = glassGain * .33f * high_;
        const float wetStereo = (.19f * rainGain * rain_ + .23f * sprayGain * spray_) * side_;
        output[i] += center + leftWind + jet + (scrapeNoise + breaking) * panLeft(impactPan)
            + patter + wetRoad * panLeft(waterPan) + glass * dropL_ + wetStereo
            + crowdL + chopper * panLeft(rotorPan) + deflation * panLeft(tyrePan)
            + (discs + dampers) * panLeft(suspensionPan);
        output[i + 1] += center + rightWind - jet + (scrapeNoise + breaking) * panRight(impactPan)
            + patter + wetRoad * panRight(waterPan) + glass * dropR_ - wetStereo
            + crowdR + chopper * panRight(rotorPan) + deflation * panRight(tyrePan)
            + (discs + dampers) * panRight(suspensionPan);
    }
}

} // namespace df
