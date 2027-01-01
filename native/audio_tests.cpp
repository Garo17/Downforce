// Compile with /DDF_AUDIO_TEST and link the audio support sources in release.cpp.
// These checks use the game mixer without opening the Windows audio device.
#ifdef DF_AUDIO_TEST
#include "audio.cpp"
#include "sound_lab.hpp"

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <string>

namespace {

using Block = std::array<int16_t, df::blockFrames * 2>;

void check(bool condition, const char* description) {
    if (!condition) {
        std::fprintf(stderr, "FAIL %s\n", description);
        std::exit(EXIT_FAILURE);
    }
}

double rms(const Block& block, size_t channel) {
    double sum = 0;
    for (size_t i = channel; i < block.size(); i += 2) {
        sum += static_cast<double>(block[i]) * block[i];
    }
    return std::sqrt(sum / df::blockFrames);
}

double tone(double rpm, double frequency) {
    df::Mixer synth;
    df::Frame frame;
    frame.paused = false;
    frame.count = 1;
    frame.motors[0] = {rpm, 45, 0.75, 0, 1, 3};
    Block block;
    double inPhase = 0, quadrature = 0;
    for (int chunk = 0; chunk < 25; ++chunk) {
        synth.render(frame, block);
        if (chunk < 5) continue;
        for (int i = 0; i < df::blockFrames; ++i) {
            const double phase = df::tau * frequency * (chunk * df::blockFrames + i) / df::sampleRate;
            inPhase += block[2 * i] * std::cos(phase);
            quadrature += block[2 * i] * std::sin(phase);
        }
    }
    return std::hypot(inPhase, quadrature) / (10 * df::blockFrames);
}

void testEngines() {
    // The four-stroke V10 produces ten firings per two crank revolutions.
    const double low = tone(4800, 400);
    const double high = tone(9600, 800);
    check(low > 250 && high > 250, "the DF-89 firing note tracks rpm");
    check(low > 5 * tone(4800, 420) && high > 5 * tone(9600, 820), "engine pitch is stable");

    df::Mixer synth;
    df::Frame frame;
    frame.paused = false;
    frame.count = 2;
    frame.motors[1] = {7200, 45, 0.75, 1, 1, 3};
    Block block;
    for (int i = 0; i < 10; ++i) synth.render(frame, block);
    check(rms(block, 1) > 250 && rms(block, 0) == 0, "a right-panned rival stays on the right");
    frame.motors[1].pan = -1;
    for (int i = 0; i < 10; ++i) synth.render(frame, block);
    check(rms(block, 0) > 250 && rms(block, 1) == 0, "rival pan follows the latest snapshot");

    frame.count = 1;
    frame.motors[0] = {2500, 0, 0, 0, 1, 0};
    for (int i = 0; i < 10; ++i) synth.render(frame, block);
    check(rms(block, 0) > 250 && rms(block, 0) == rms(block, 1), "cockpit idle is centered");

    frame.paused = true;
    synth.render(frame, block);
    check(rms(block, 0) == 0 && rms(block, 1) == 0, "pause silences active voices");
    frame.paused = false;
    frame.motors[0].rpm = std::numeric_limits<double>::quiet_NaN();
    synth.render(frame, block);
    check(rms(block, 0) == 0 && rms(block, 1) == 0, "invalid engine inputs are silent");
}

void tyreContacts() {
    using df::tyreSound;
    const auto rolling = tyreSound(0, {32, 1500, .52, 0, 0}, true);
    const auto scrub = tyreSound(0, {32, 1500, .8, 0, 0}, true);
    const auto combined = tyreSound(0, {32, 1500, .4, .4, 0}, true);
    const auto onset = tyreSound(0, {32, 1500, -.95, 0, 0}, true);
    check(rolling.scrub == 0 && std::abs(scrub.scrub - .49) < .001 && scrub.squeal == 0
          && combined.scrub > 0 && std::abs(onset.squeal - .2035) < .001,
          "combined scrub and lateral squeal precede full saturation");
    const auto locked = tyreSound(0, {32, 1500, 0, -1.3, .6}, true);
    const auto reverse = tyreSound(0, {-32, 1500, 0, 1.3, .6}, true);
    const auto spin = tyreSound(2, {0, 1500, 0, 1.5, 0}, true);
    check(locked.squeal == 1 && locked.hubHz == 0 && reverse.squeal == 1
          && tyreSound(0, {32, 1500, 0, -1.3, 0}, true).squeal == 0,
          "a braked lock stops rotation in either direction");
    check(spin.squeal == 1 && spin.hubHz > 0 && tyreSound(0, {0, 1500, 0, 1.5, 0}, true).squeal == 0
          && tyreSound(0, {0, 1500, 1.5, 0, 0}, true).squeal == 0,
          "only driven wheelspin produces a squeal at standstill");
    const auto exterior = tyreSound(0, {32, 1500, 1.5, 0, 0}, false);
    check(exterior.treadHz > tyreSound(0, {32, 1500, 1.5, 0, 0}, true).treadHz
          && exterior.squeal == 1 && tyreSound(0, {32, 375, 1.5, 0, 0}, false).squeal == .5f
          && tyreSound(0, {32, 0, 1.5, 0, 0}, false).squeal == 0,
          "tread pitch follows the microphone and friction follows tyre load");
}

void testEffects() {
    df::Mixer synth;
    df::Frame frame;
    frame.paused = false;
    Block block;

    frame.skid = 0.9;
    frame.motors[0].speed = 60;
    for (int i = 0; i < 6; ++i) synth.render(frame, block);
    check(rms(block, 0) > 500, "tyre scrub is audible");
    frame.skid = 0;
    for (int i = 0; i < 15; ++i) synth.render(frame, block);
    check(rms(block, 0) == 0, "tyre scrub fades after traction returns");

    frame.impact = 26;
    synth.render(frame, block);
    check(rms(block, 0) > 1800, "wall impact rings");
    frame.impact = 0;
    synth.render(frame, block);
    check(rms(block, 0) > 800, "impact continues between snapshots");
    for (int i = 0; i < 50; ++i) synth.render(frame, block);
    check(rms(block, 0) == 0, "impact decays to silence");

    frame.shift = df::Shift::up;
    synth.render(frame, block);
    check(rms(block, 0) > 550, "gear lever rings on shift");
    frame.shift = df::Shift::none;
    for (int i = 0; i < 5; ++i) synth.render(frame, block);
    check(rms(block, 0) > 500, "gear mesh follows the lever strike");
    frame.paused = true;
    synth.render(frame, block);
    frame.paused = false;
    synth.render(frame, block);
    check(rms(block, 0) == 0, "resume clears pending mechanical sounds");
}

void timeGrid() {
    df::Mixer synth;
    df::Frame frame;
    frame.paused = false;
    frame.count = frame.motors.size();
    for (size_t i = 0; i < frame.count; ++i) {
        const auto id = static_cast<double>(i);
        frame.motors[i] = {6500 + 230 * id, 70, 0.93, id / 12.5 - 1, 0.6, 4};
    }
    Block block;
    const auto start = std::chrono::steady_clock::now();
    for (int i = 0; i < 100; ++i) synth.render(frame, block);
    const auto milliseconds = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start);
    std::printf("Mixed one second of 26-car audio in %.1f ms\n", milliseconds.count());
    check(rms(block, 0) > 300 && rms(block, 1) > 300, "a full grid reaches both channels");
    df::AudioRenderer output;
    auto master=output.record(frame);
    check(std::ranges::all_of(master,[](auto word){return !(word&255);}) &&
          std::ranges::any_of(master,[](auto word){return word&0xff00;}),"24-bit precision for movie capture");
    frame.paused=true;
    auto silent=output.record(frame);
    check(std::ranges::all_of(silent,[](auto word){return word==0;}),"no sound on a paused recording");
}

struct Metrics {
    double line, half, off, rms;
};

Metrics measure(df::AudioFrame frame, const df::AudioPreferences& mix, double expected) {
    df::AudioRenderer synth;
    constexpr int blocks = 100;
    const double frequencies[]{expected, expected * .5, expected + 20};
    std::array<double, 3> sine{}, cosine{};
    double energy = 0;
    for (int chunk = -15; chunk < blocks; ++chunk) {
        const auto pcm = synth.render(frame, mix);
        if (chunk < 0) continue;
        for (int i = 0; i < df::audioBlockFrames; ++i) {
            const double sample = .5 * (pcm[2 * i] + pcm[2 * i + 1]);
            const double t = static_cast<double>(chunk * df::audioBlockFrames + i) / df::audioSampleRate;
            for (std::size_t j = 0; j < sine.size(); ++j) {
                const double phase = 2 * std::numbers::pi * frequencies[j] * t;
                sine[j] += sample * std::sin(phase);
                cosine[j] += sample * std::cos(phase);
            }
            energy += sample * sample;
        }
    }
    const auto amplitude = [&](std::size_t i) {
        return 2 * std::hypot(sine[i], cosine[i]) / df::audioSampleRate;
    };
    return {amplitude(0), amplitude(1), amplitude(2), std::sqrt(energy / df::audioSampleRate)};
}

void historicalEngines() {
    df::AudioFrame frame;
    frame.paused = false;
    frame.count = 1;
    auto& motor = frame.motors[0];
    motor = {6000, 48, .75, 0, 1, 3};
    df::AudioPreferences mix;
    std::array<Metrics, 8> results;
    for (std::size_t i = 0; i < results.size(); ++i) {
        const auto family = df::engineGeometry(static_cast<df::EngineFamily>(i));
        motor.profile = df::makeEngineSound(family);
        check(motor.profile == df::makeEngineSound(family), "the same geometry shares its impulse table");
        const double frequency = motor.rpm * family.cylinders / 120.;
        results[i] = measure(frame, mix, frequency);
        const auto [fundamental, half, off, signal] = results[i];
        std::printf("%.*s %.0f Hz: line %.2f, line/off %.2f, half %.4f, RMS %.2f\n",
                    static_cast<int>(family.code.size()), family.code.data(), frequency, fundamental,
                    fundamental / std::max(.001, off), half / fundamental, signal);
        check(fundamental > 180 && signal > 1000, "historical engine is audible at the correct firing frequency");
        check(fundamental > 10 * off, "the firing order is clearer than an adjacent non-harmonic frequency");
    }
    check(results[2].half / results[2].line > 1.3 * results[1].half / results[1].line,
          "the odd-fire V6 differs from an even-fire inline six at the same speed");
    check(results[6].half / results[6].line > 1.12 * results[5].half / results[5].line,
          "the Flat-12 has a different bank pulse balance from the V12");

    motor.profile = df::makeEngineSound(df::engineGeometry(df::EngineFamily::v12));
    {
        df::AudioRenderer stereo;
        const auto block = stereo.render(frame);
        check(rms(block, 0) != rms(block, 1), "near-field microphones hear both unequal exhaust banks");
    }
    motor.doppler = 1.10;
    const auto approaching = measure(frame, mix, 660);
    check(approaching.line > 180 && approaching.line > 10 * approaching.off, "approach raises crank firing pitch");
    auto tuned = df::engineGeometry(df::EngineFamily::v12);
    for (auto& header : tuned.headers) header *= 1.3;
    motor.profile = df::makeEngineSound(tuned);
    const auto extended = measure(frame, mix, 660);
    check(std::abs(extended.half / extended.line - approaching.half / approaching.line) > .03,
          "changing header length changes the pressure response");
    auto delayed = frame;
    delayed.microphone = df::Microphone::trackside;
    delayed.motors[0].travelTime = .035;
    delayed.motors[0].doppler = 1;
    df::AudioRenderer outdoors;
    for (int i = 0; i < 3; ++i) check(rms(outdoors.render(delayed), 0) == 0, "a distant motor has not yet arrived");
    check(rms(outdoors.render(delayed), 0) > 300, "direct sound arrives after flight time");
    const auto healthy = measure(frame, mix, 660);
    frame.motors[0].misfire = 0b1011010111;
    const auto damaged = measure(frame, mix, 660);
    check(damaged.line < .88 * healthy.line, "actual cylinder cutouts weaken the exhaust firing note");
    frame.motors[0].misfire = 0;

    mix.set(df::AudioLayer::exhaust, 0);
    mix.set(df::AudioLayer::intake, 0);
    mix.set(df::AudioLayer::mechanics, 0);
    check(measure(frame, mix, 660).rms == 0, "three engine faders isolate the mechanical group");
    frame.engineOn = false;
    frame.isolatedTurbo = true;
    motor.turbineRpm = 100000;
    motor.boost = .88;
    const auto turbine = measure(frame, mix, (175 + motor.turbineRpm * .021) * 1.10);
    check(turbine.line > 300, "the turbine spools independently of the combustion faders");
}

void adelaideEngines() {
    df::AudioFrame frame;
    frame.paused = false;
    frame.count = 1;
    auto& motor = frame.motors[0];
    motor.rpm = 7200;
    motor.gas = .84;
    motor.gain = 1;
    motor.gear = 3;
    df::AudioPreferences exhaustOnly;
    exhaustOnly.set(df::AudioLayer::intake, 0);
    exhaustOnly.set(df::AudioLayer::mechanics, 0);
    for (int number : {7, 9, 11, 31}) {
        const auto engine = df::performance1989(number).engine;
        motor.profile = df::makeEngineSound(engine);
        const double frequency = motor.rpm * engine.cylinders / 120;
        const auto cabin = measure(frame, exhaustOnly, frequency);
        frame.microphone = df::Microphone::trackside;
        const auto outside = measure(frame, exhaustOnly, frequency);
        const auto allCylinders = (1u << engine.cylinders) - 1;
        motor.misfire = allCylinders;
        check(measure(frame, exhaustOnly, frequency).rms == 0, "cut cylinders stop exciting their pipes");
        check(measure(frame, {}, frequency).rms > 300, "intake and mechanics continue with ignition cut");
        motor.misfire = 0;
        frame.microphone = df::Microphone::cockpit;
        std::printf("1989 #%d %.0f Hz: cockpit line/off %.2f, trackside %.2f\n",
                    number, frequency, cabin.line / cabin.off, outside.line / outside.off);
        check(cabin.line > 3 * cabin.off && outside.line > 3 * outside.off,
              "both microphones track the fitted firing order");
        check(std::abs(cabin.half / cabin.line - outside.half / outside.line) > .025,
              "the exterior pulse changes the spectrum of the exhaust");
    }

    df::AudioRenderer holding, shifting;
    for (int i = 0; i < 18; ++i) {
        holding.render(frame, exhaustOnly);
        shifting.render(frame, exhaustOnly);
    }
    auto changed = frame;
    changed.motors[0].gear = 4;
    changed.motors[0].shiftRemaining = .10;
    double steady = 0, cut = 0;
    for (int i = 0; i < 7; ++i) {
        steady += rms(holding.render(frame, exhaustOnly), 0);
        cut += rms(shifting.render(changed, exhaustOnly), 0);
    }
    check(cut < .85 * steady, "an upshift cuts the engine under throttle");
}

void passingEngine() {
    df::AudioFrame frame;
    frame.paused = false;
    frame.count = 1;
    frame.microphone = df::Microphone::trackside;
    auto& motor = frame.motors[0];
    motor.profile = df::makeEngineSound(df::performance1989(7).engine);
    motor.rpm = 9600;
    motor.gas = .8;
    motor.gain = .8;
    motor.directDoppler = motor.doppler = 1.17;
    const double firing = motor.rpm * motor.directDoppler / 12;
    const double frequencies[] = {firing, firing - 30, firing + 30};
    std::array<double, 3> sine{}, cosine{};
    df::AudioPreferences exhaustOnly;
    exhaustOnly.set(df::AudioLayer::intake, 0);
    exhaustOnly.set(df::AudioLayer::mechanics, 0);
    df::AudioRenderer render;
    for (int block = 0; block < 86; ++block) {
        // The same 30 Hz position can feed several 10 ms audio blocks.
        const double time = std::floor(block * .30) / 30;
        motor.directTravelTime = motor.travelTime = .190 - .17 * time;
        const auto pcm = render.render(frame, exhaustOnly);
        if (block < 26) continue;
        for (int i = 0; i < df::audioBlockFrames; ++i) {
            const double sample = pcm[2 * i];
            const double seconds = double(block * df::audioBlockFrames + i) / df::audioSampleRate;
            for (std::size_t j = 0; j < sine.size(); ++j) {
                const double phase = 2 * std::numbers::pi * frequencies[j] * seconds;
                sine[j] += sample * std::sin(phase);
                cosine[j] += sample * std::cos(phase);
            }
        }
    }
    const double centre = std::hypot(sine[0], cosine[0]);
    const double sideband = std::max(std::hypot(sine[1], cosine[1]), std::hypot(sine[2], cosine[2]));
    std::printf("Trackside Doppler %.0f Hz: note/30 Hz sideband %.2f\n", firing, centre / sideband);
    check(centre > 6 * sideband, "a passing engine follows Doppler without flutter at the position update rate");

    df::AudioPreferences rush;
    rush.levels.fill(0);
    rush.set(df::AudioLayer::direct, 1);
    rush.set(df::AudioLayer::tyres, 1);
    rush.set(df::AudioLayer::wind, 1);
    motor.speed = 72;
    motor.roarBlend = 1;
    motor.directDoppler = 1;
    motor.directTravelTime = 9. / 343;
    df::AudioRenderer atRail;
    Block block;
    for (int i = 0; i < 12; ++i) block = atRail.render(frame, rush);
    check(rms(block, 0) > 300, "a passing car has its own audible air and tyre wake");
    motor.speed = 0;
    for (int i = 0; i < 12; ++i) block = atRail.render(frame, rush);
    check(rms(block, 0) == 0, "a parked engine produces no passing wake");
}

void distantEngines() {
    df::AudioFrame frame;
    frame.paused = false;
    frame.count = 1;
    frame.microphone = df::Microphone::trackside;
    auto& motor = frame.motors[0];
    motor.profile = df::makeEngineSound(df::performance1989(7).engine);
    motor.rpm = 7800;
    motor.doppler = .92;
    motor.pan = .8;
    motor.travelTime = 350. / 343;
    motor.ambientGain = .32;
    const double firing = motor.rpm * motor.doppler * motor.profile->geometry.cylinders / 120;
    const auto tone = measure(frame, {}, firing);
    check(tone.rms > 300 && tone.line > 3 * tone.off, "distant exhaust carries Doppler-shifted firing pulses");

    const auto roarAt = [&](double metres) {
        auto atDistance = frame;
        atDistance.motors[0].travelTime = metres / 343;
        return measure(atDistance, {}, firing).rms;
    };
    const double atRail = roarAt(6), atStand = roarAt(18), beyondTrack = roarAt(75);
    std::printf("Roar at 6, 18, 75 and 350 m: RMS %.0f, %.0f, %.0f and %.0f\n",
                atRail, atStand, beyondTrack, tone.rms);
    check(atRail > 1.25 * atStand && atStand > 1.15 * beyondTrack && beyondTrack > 1.6 * tone.rms,
          "the same roar voice rises near the mic and falls with distance");

    df::AudioRenderer mixer;
    auto block = mixer.render(frame);
    for (int i = 0; i < 8; ++i) block = mixer.render(frame);
    check(rms(block, 1) > 1.5 * rms(block, 0), "the distant field follows the position of its engines");
    df::AudioPreferences silent;
    silent.set(df::AudioLayer::exhaust, 0);
    check(rms(mixer.render(frame, silent), 1) == 0, "the exhaust fader also controls the distant field");
    motor.ambientGain = 0;
    for (int i = 0; i < 10; ++i) block = mixer.render(frame);
    check(rms(block, 1) == 0, "a departing distant source leaves only a short pressure tail");
    motor.ambientGain = .32;
    mixer.render(frame);
    frame.paused = true;
    check(rms(mixer.render(frame), 1) == 0, "pause clears distant engine tails");
}

void passingRoar() {
    df::AudioFrame distant;
    distant.paused = false;
    distant.count = 1;
    distant.microphone = df::Microphone::trackside;
    auto& motor = distant.motors[0];
    motor.profile = df::makeEngineSound(df::performance1989(7).engine);
    motor.rpm = 9300;
    motor.speed = 70;
    motor.gas = .9;
    motor.doppler = 1.11;
    motor.travelTime = 18. / 343;
    motor.ambientGain = .24;

    auto passing = distant;
    auto& close = passing.motors[0];
    close.ambientGain = 0;
    close.gain = .74;
    close.roarBlend = 1;
    close.doppler = 1;
    close.directDoppler = motor.doppler;
    close.directTravelTime = motor.travelTime;
    df::AudioPreferences levels;
    levels.levels.fill(0);
    levels.set(df::AudioLayer::direct, 1);
    levels.set(df::AudioLayer::exhaust, 1);
    levels.master = .10f;
    df::AudioRenderer distantMix, passingMix;
    double farPower = 0, nearPower = 0, correlation = 0;
    for (int block = 0; block < 20; ++block) {
        const auto diffuse = distantMix.render(distant, levels);
        const auto beside = passingMix.render(passing, levels);
        for (std::size_t i = 0; i < diffuse.size(); ++i) {
            const double farSample = diffuse[i], nearSample = beside[i];
            farPower += farSample * farSample;
            nearPower += nearSample * nearSample;
            correlation += farSample * nearSample;
        }
    }
    check(nearPower > 4 * farPower && correlation > .995 * std::sqrt(farPower * nearPower),
          "a close 1989 pass amplifies the same firing waveform and follows the direct Doppler path");
    levels.set(df::AudioLayer::exhaust, 0);
    levels.set(df::AudioLayer::intake, 1);
    levels.set(df::AudioLayer::mechanics, 1);
    check(rms(passingMix.render(passing, levels), 0) == 0,
          "the moving trackside roar follows the exhaust fader without a second engine voice");

    close.roarBlend = .78;
    Block detail;
    for (int i = 0; i < 12; ++i) detail = passingMix.render(passing, levels);
    check(rms(detail, 0) > 15, "intake and mechanical detail remain audible under the blended roar");
}

void environment() {
    df::AudioRenderer synth;
    df::AudioFrame frame;
    frame.paused = false;
    auto& a = frame.ambience;
    df::AudioPreferences mix;
    mix.set(df::AudioLayer::direct, 0);
    a.room.left = {3.7, .9, -.85};
    frame.impact = 26;
    check(rms(synth.render(frame, mix), 0) == 0, "a wall reflection arrives after the direct impact");
    frame.impact = 0;
    check(rms(synth.render(frame, mix), 0) == 0, "the wall has a physical travel delay");
    const auto delayed = synth.render(frame, mix);
    check(rms(delayed, 0) > 500 && rms(delayed, 0) > rms(delayed, 1), "a left wall returns a louder left echo");
    a = {};
    synth.render(frame, mix);
    for (int i = 0; i < 20; ++i) {
        check(rms(synth.render(frame, mix), 0) == 0, "the open field has no reflection layer");
    }
    a.rain = .7;
    a.spray = .82;
    a.speed = 61;
    const auto wet = synth.render(frame, mix);
    check(rms(wet, 0) > 400 && rms(wet, 0) != rms(wet, 1), "wet road and rain generate decorrelated stereo");
    a = {};
    a.crowd = .7;
    a.cheers = .85;
    a.crowdPan = -.76;
    synth.silence();
    double energyL = 0, energyR = 0;
    for (int i = 0; i < 120; ++i) {
        const auto block = synth.render(frame, mix);
        energyL += std::pow(rms(block, 0), 2);
        energyR += std::pow(rms(block, 1), 2);
    }
    std::printf("Grandstand L/R %.2f; wet stereo RMS %.1f / %.1f; first wall return RMS %.1f / %.1f\n",
                std::sqrt(energyL / energyR), rms(wet, 0), rms(wet, 1), rms(delayed, 0), rms(delayed, 1));
    check(energyL > 2 * energyR, "a reacting grandstand maintains its stereo position");
    frame.paused = true;
    check(rms(synth.render(frame, mix), 0) == 0, "pause clears the whole environmental mix");
}

void tracksideAmbience() {
    df::AudioFrame parked;
    parked.paused = false;
    parked.microphone = df::Microphone::trackside;
    parked.ambience.crowd = .72;
    parked.ambience.trackside = .34;
    auto moving = parked;
    moving.ambience.speed = 60;

    df::AudioPreferences mix;
    mix.levels.fill(0);
    for (const auto layer : {df::AudioLayer::direct, df::AudioLayer::crowd, df::AudioLayer::trackside}) {
        mix.set(layer, 1);
    }
    df::AudioRenderer parkedMixer, movingMixer;
    for (int i = 0; i < 12; ++i) {
        const auto bed = parkedMixer.render(parked, mix);
        check(rms(bed, 0) > 100, "circuit and crowd ambience are audible between passes");
        check(bed == movingMixer.render(moving, mix), "circuit and crowd ambience do not track car speed");
    }
}

void radio(const std::shared_ptr<const df::RadioBank>& bank) {
    using Role = df::RadioRole;
    using Mic = df::Microphone;
    check(bank && bank->clipCount() == 175, "original bank has all 175 recordings");
    df::RadioCall checkCall{Role::driver, 7, "SEVEN. LOUD AND CLEAR.", 1, 1, {}, {}};
    const auto reference = bank->prepare(checkCall);
    check(std::abs(reference->duration - 2.261333333333333) < 1e-8, "reference push-to-talk duration agrees with legacy");
    const auto verify = [&](Mic mic) {
        df::AudioRenderer synth;
        df::AudioFrame frame;
        frame.paused = false;
        frame.microphone = mic;
        frame.radio = reference;
        double left = 0, right = 0;
        for (int i = 0; i < 230; ++i) {
            const auto block = synth.render(frame);
            left += std::pow(rms(block, 0), 2);
            right += std::pow(rms(block, 1), 2);
        }
        const auto result = std::sqrt(left / right);
        check(left > 1e6 && right > 1e6, "speech and squelch are audible");
        return result;
    };
    const auto cockpit = verify(Mic::cockpit), chase = verify(Mic::chase);
    std::printf("Radio duration %.6f s and L/R cockpit %.5f, chase %.5f\n", reference->duration, cockpit, chase);
    check(cockpit == 1 && std::abs(chase - 1.273326) < .025, "legacy relative stereo placement survives limiting");
    {
        df::AudioRenderer dry, suppressed;
        df::AudioFrame frame;
        frame.count = 1;
        frame.paused = false;
        frame.motors[0] = {6000, 46, .72, 0, 1, 3};
        auto call = frame;
        call.radio = reference;
        df::AudioPreferences levels;
        levels.set(df::AudioLayer::driver, 0);
        levels.set(df::AudioLayer::radioStatic, 0);
        for (int i = 0; i < 44; ++i) {
            check(dry.render(frame) == suppressed.render(call, levels), "a fully muted radio never ducks the field");
        }
    }

    df::TeamRadio desk;
    desk.address(7, "instructions", "PUSH NOW.", 3, true);
    desk.address(8, "routine", "NORMAL PACE.", 1, false, {}, Role::engineer, {}, 20);
    desk.update(0, bank);
    check(desk.active() && desk.active()->text == "SEVEN, PUSH NOW.", "a higher priority instruction takes the channel");
    check(!desk.transmission()->recording.empty(), "pit wall uses recorded phrases");
    const auto initial = desk.active()->serial;
    desk.address(8, "urgent", "STOP THE CAR.", 5);
    desk.update(.10, bank);
    check(desk.active()->text == "EIGHT, STOP THE CAR." && desk.active()->serial > initial,
          "urgent safety call interrupts ordinary advice");
    desk.setChannel(7);
    check(!desk.active() && !desk.queued(), "channel change clears on-air and waiting calls");
    desk.address(8, "reject", "NORMAL PACE.");
    desk.address(7, "order", "PUSH NOW.", 3, true);
    desk.update(0, bank);
    check(desk.active()->number == 7 && !desk.queued(), "car 07 channel excludes car 08 calls");
    desk.update(desk.transmission()->duration + .01, bank);
    check(!desk.active() && desk.queued() == 1, "half-duplex acknowledgement waits through squelch");
    desk.update(.18, bank);
    check(desk.active() && desk.active()->role == Role::driver && desk.active()->text == "SEVEN. COPY.",
          "car 07 acknowledges over the same single radio");
    desk.setChannel(-1);
    desk.address(0, "green", "GREEN FLAG.");
    desk.update(0, bank);
    check(!desk.active() && !desk.queued(), "radio OFF excludes broadcast calls");
}

void soundLab(const std::shared_ptr<const df::RadioBank>& bank) {
    using T = df::SoundLabTab;
    df::SoundLab lab;
    lab.choose(0);
    lab.hold();
    auto frame = lab.sample(.01, false, bank);
    check(frame.motors[0].rpm == 6000 && frame.motors[0].profile->geometry.cylinders == 4,
          "manual engine hold works through the live mixer input");
    lab.tune(3.4, 11000, 1.24);
    lab.fit();
    check(lab.fitted() && lab.fitted()->redlineRpm == 11000 && lab.fitted()->litres == 3.4,
          "the workshop returns a fitted engine geometry");
    lab.toggleTurbo();
    lab.isolateTurbo();
    lab.play();
    for (int tick = 0; tick < 1000; ++tick) frame = lab.sample(.01, false, bank);
    check(frame.isolatedTurbo && lab.turbineRpm() > 10000, "forced-induction test uses actual spool state");
    const auto& trace=lab.boostHistory();
    check(trace.size()>350 && trace.back().seconds-trace.front().seconds<=df::SoundLab::boostWindow &&
          trace.back().boost==lab.boostBar() && trace.back().throttle==lab.throttle() &&
          std::ranges::any_of(trace,[](const auto& p){return p.throttle<.05 && p.boost>.15;}),
          "Boost history must retain four seconds of the actual throttle cut and spool response");
    lab.setTurbo(df::SoundLabTurbo::small);
    check(trace.empty(),"Changing turbo hardware kept the previous trace");
    lab.selectTab(T::engine);
    lab.compare();
    for (int tick = 0; tick < 410; ++tick) frame = lab.sample(.01, false, bank);
    check(lab.preset() == 1 && frame.motors[0].profile->geometry.cylinders == 6,
          "comparison progresses to the second geometry on the four-second chapter clock");

    for (int tab = static_cast<int>(T::chassis); tab < static_cast<int>(T::count); ++tab) {
        lab.selectTab(static_cast<T>(tab));
        double quiet = std::numeric_limits<double>::infinity(), loud = 0;
        for (int chapter = 0; chapter < 8; ++chapter) {
            lab.choose(chapter);
            df::AudioRenderer renderer;
            double peak = 0;
            for (int tick = 0; tick < 255; ++tick) {
                const auto rig = lab.sample(.01, false, bank);
                if (tab == int(T::chassis) && chapter < 3 && tick == 174) {
                    const auto& tyres = rig.motors[0].tyres;
                    check(rig.count == 1 && (chapter == 0 ? tyres[0].squeal > 0 && tyres[2].squeal > 0
                        : chapter == 1 ? tyres[0].hubHz == 0 && tyres[2].squeal == 0
                        : tyres[0].squeal == 0 && tyres[2].squeal > 0),
                        "chassis rigs drive cornering, a front lock and rear spin through the racing contacts");
                }
                const auto pcm = renderer.render(rig);
                peak = std::max(peak, std::max(rms(pcm, 0), rms(pcm, 1)));
            }
            quiet = std::min(quiet, peak);
            loud = std::max(loud, peak);
            check(peak > 80, "each Sound Lab chapter emits measurable PCM");
        }
        const auto title = lab.title();
        std::printf("Sound Lab %.*s: minimum/maximum peak block RMS %.0f / %.0f\n",
                    static_cast<int>(title.size()), title.data(), quiet, loud);
        lab.stop();
        check(lab.sample(.01, false, bank).paused, "stopping a rig stops its real playback");
    }
}

void television() {
    auto speech=std::make_shared<df::tv::Speech>();
    constexpr size_t length=df::audioBlockFrames;
    speech->samples.resize(length*3);
    std::fill_n(speech->samples.begin(),length,.45f);
    std::fill_n(speech->samples.begin()+length,length,-.28f);
    df::AudioFrame frame;
    frame.paused=false;
    frame.trackGain=0;
    frame.broadcast=speech;
    df::AudioRenderer player;
    const auto first=player.render(frame);
    const auto second=player.render(frame);
    const auto third=player.render(frame);
    check(first[0]>5000 && first[0]==first[1] && second[0]<-3000 && second[0]==second[1],
          "TV audio continues over device blocks");
    check(rms(third,0)==0 && rms(player.render(frame),0)==0,"A completed cue stays silent");
    frame.paused=true;
    check(rms(player.render(frame),0)==0,"TV muted during pause");
    frame.speechSample=length;
    frame.paused=false;
    check(player.render(frame)[0]==second[0],"TV speech resumes at programme time");
    df::AudioPreferences muted;
    muted.muted=true;
    frame.speechSample=0;
    check(rms(player.render(frame,muted),0)==0,"Master mute silences the TV voice");
    muted.muted=false;
    muted.master=.5f;
    const auto quiet=player.render(frame,muted);
    check(std::abs(2*int(quiet[0])-int(first[0]))<=3,"TV speech follows master volume");
    frame.broadcast.reset();
    check(rms(player.render(frame),0)==0,"Press stage has no race track bleed");
}

void outputHeadroom() {
    auto speech = std::make_shared<df::tv::Speech>();
    speech->samples = {.8f, 1.f, -.8f, -1.f};
    df::AudioFrame frame;
    frame.paused = false;
    frame.trackGain = 0;
    frame.broadcast = speech;
    df::AudioPreferences levels;
    levels.master = 2;
    df::AudioRenderer playback, capture;
    const auto pcm = playback.render(frame, levels);
    const auto words = capture.record(frame, levels);
    check(pcm[0] > 28000 && pcm[0] < pcm[2] && pcm[2] < 32767 &&
          pcm[4] == -pcm[0] && pcm[6] == -pcm[2], "speech peaks retain shape and headroom at maximum gain");
    for (std::size_t i = 0; i < pcm.size(); ++i) {
        check(std::abs(words[i] / (256. * 8388607) - pcm[i] / 32767.) < 1.1 / 32767,
              "capture and playback use the same peak curve");
    }

    // An almost silent voice must not change the gain of the underlying engine.
    df::AudioRenderer dry, onAir;
    frame.trackGain = 1;
    frame.count = 1;
    frame.motors[0] = {9200, 60, .9, 0, 1, 4};
    auto whisper = std::make_shared<df::tv::Speech>();
    whisper->samples.resize(df::audioBlockFrames, 1e-8f);
    frame.broadcast = whisper;
    const auto spoken = onAir.render(frame, levels);
    frame.broadcast.reset();
    const auto engine = dry.render(frame, levels);
    check(rms(engine, 0) > 500, "engine is audible during the speech gain check");
    for (std::size_t i = 0; i < engine.size(); ++i) {
        check(std::abs(int(spoken[i]) - engine[i]) <= 1, "speech zero crossings preserve race gain");
    }

    frame.stableIdentities = true;
    frame.microphone = df::Microphone::trackside;
    frame.count = 4;
    for (std::size_t i = 0; i < frame.count; ++i) {
        auto& motor = frame.motors[i];
        motor.profile = df::makeEngineSound(df::performance1989(7 + static_cast<int>(i) * 2).engine);
        motor.identity = static_cast<unsigned>(i) + 1;
        motor.rpm = 9300 + 410 * static_cast<double>(i);
        motor.gas = .95;
        motor.gain = .88;
        motor.exhaustDirection = 1;
    }
    df::AudioRenderer close, reference;
    df::AudioPreferences reduced;
    reduced.master = .08f;
    int flattened = 0, samples = 0;
    for (int block = 0; block < 35; ++block) {
        const auto loud = close.render(frame);
        const auto quiet = reference.render(frame, reduced);
        if (block < 15) continue;
        for (std::size_t i = 0; i < loud.size(); ++i) {
            if (std::abs(quiet[i]) < 100) continue;
            ++samples;
            if (std::abs(loud[i]) < .707f * std::abs(quiet[i]) / reduced.master) ++flattened;
        }
    }
    std::printf("Close field headroom: %d of %d samples compressed by more than 3 dB\n", flattened, samples);
    check(samples > 1000 && flattened < samples / 10, "close engine pulses retain headroom at normal master gain");
}

void preferences(const std::filesystem::path& home) {
    const auto path = home / "preferences.txt";
    df::AudioPreferences initial;
    initial.master = .64f;
    initial.channel = 8;
    initial.muted = true;
    initial.set(df::AudioLayer::intake, .12f);
    initial.set(df::AudioLayer::spray, 1.32f);
    initial.save(path);
    const auto read = df::AudioPreferences::load(path);
    check(read.muted && read.channel == 8 && read.master == .64f
          && read.level(df::AudioLayer::intake) == .12f && read.level(df::AudioLayer::spray) == 1.32f,
          "audio preferences round-trip to the isolated home");
    initial.muted = false;
    initial.save(path);
    check(!df::AudioPreferences::load(path).muted, "preferences replace the preceding settings");
}

} // namespace

int wmain(int argc, wchar_t** argv) {
    testEngines();
    tyreContacts();
    testEffects();
    timeGrid();
    historicalEngines();
    adelaideEngines();
    passingEngine();
    distantEngines();
    passingRoar();
    environment();
    tracksideAmbience();
    const auto bank = df::RadioBank::load(argc > 1 ? std::filesystem::path(argv[1]) : "radio_clips.npz");
    radio(bank);
    soundLab(bank);
    television();
    outputHeadroom();
    preferences(argc > 2 ? std::filesystem::path(argv[2]) : std::filesystem::path("audio-test-home"));
    std::puts("Native audio tests passed");
}
#endif
