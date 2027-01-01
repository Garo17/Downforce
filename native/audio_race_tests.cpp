#include "audio_scene.hpp"
#include "audio_engine.hpp"
#include "grid_networks.hpp"
#include "memory.hpp"
#include "track_probe.hpp"
#include "weekend.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <iostream>
#include <numeric>
#include <set>
#include <stdexcept>

namespace {

using namespace df;
using Clock = std::chrono::steady_clock;

void check(bool valid, const char* report) {
    if (!valid) throw std::runtime_error(report);
}

RaceListener cockpit(const Race& race, std::size_t index) {
    const auto& car = race.cars.at(index);
    return {car.x, car.y, car.z + .84, car.heading, Microphone::cockpit, index};
}

double power(const AudioBlock& pcm) {
    double energy = 0;
    for (const auto sample : pcm) energy += static_cast<double>(sample) * sample;
    return energy / pcm.size();
}

void suspensionAudio() {
    const std::vector<Node> straight{{-200, 0, 0, 6, 6}, {200, 0, 0, 6, 6},
                                     {200, 200, 0, 6, 6}, {-200, 200, 0, 6, 6}};
    Race race(straight, 2, 0);
    RaceAudio scene;
    auto& car = race.vehicle(0);
    std::array<double, 4> strikes{5., 1., 2., 3.};
    const auto sample = [&](std::size_t index = 0, bool paused = false) {
        return scene.sample(race, cockpit(race, index), paused, nullptr, nullptr, .01);
    };
    const auto tick = [&](bool bottomed = false) {
        race.step({}, true);
        car.wheels.state.bumpStrike = strikes;
        car.forces.bottomed = bottomed;
    };
    car.wheels.state.bumpStrike = strikes;
    check(sample().ambience.suspension == 0, "joining a car does not replay its bump history");

    strikes[2] += .02;
    tick();
    const auto left = sample();
    check(left.ambience.suspension > .65 && left.ambience.suspension < .7 && left.ambience.suspensionPan < -.7,
          "a fresh left bump uses only the new travel and pans left");
    check(sample().ambience.suspension == 0, "sampling the same tick does not replay a bump");
    tick();
    const auto quiet = sample();
    check(quiet.ambience.suspension == 0, "old strikes remain quiet on subsequent ticks");

    AudioPreferences suspensionOnly;
    suspensionOnly.levels.fill(0);
    suspensionOnly.set(AudioLayer::suspension, 1);
    AudioRenderer render;
    check(power(render.render(left, suspensionOnly)) > 0, "a fresh bump reaches the suspension mix");
    for (int block = 0; block < 40; ++block) render.render(quiet, suspensionOnly);
    check(power(render.render(quiet, suspensionOnly)) == 0, "the bump mix decays to silence between strikes");

    strikes[1] += .01;
    tick();
    tick();
    const auto right = sample();
    check(right.ambience.suspension > .3 && right.ambience.suspensionPan > .7,
          "a right bump remains audible across an unsampled tick");
    tick(true);
    check(sample().ambience.suspension == .4, "bottoming out triggers a suspension sound");
    tick(true);
    check(sample().ambience.suspension == 0, "remaining bottomed does not retrigger the sound");

    race.vehicle(1).wheels.state.bumpStrike.fill(6.);
    check(sample(1).ambience.suspension == 0, "switching cars does not replay their bump history");
    sample(0, true);
    strikes[0] += .05;
    tick();
    check(sample().ambience.suspension == 0, "resuming discards bumps accumulated while paused");
}

void tyreAudio() {
    const std::vector<Node> straight{{-200, 0, 0, 6, 6}, {200, 0, 0, 6, 6},
                                     {200, 200, 0, 6, 6}, {-200, 200, 0, 6, 6}};
    Race race(straight, 2, 0);
    RaceAudio scene;
    AudioPreferences mix;
    mix.levels.fill(0);
    mix.set(AudioLayer::tyres, 1);
    mix.set(AudioLayer::direct, 1);
    const auto sample = [&](const RaceListener& ear) {
        auto frame = scene.sample(race, ear, false, nullptr, nullptr, .01);
        frame.engineOn = false; // Exclude the separate engine-path passing rush.
        return frame;
    };
    const auto measure = [&](AudioFrame frame) {
        AudioRenderer render;
        frame.flush = false;
        std::array<double, 2> energy{};
        for (int block = 0; block < 32; ++block) {
            const auto pcm = render.render(frame, mix);
            if (block < 12) continue;
            for (std::size_t i = 0; i < pcm.size(); ++i) energy[i % 2] += double(pcm[i]) * pcm[i];
        }
        for (double& channel : energy) channel = std::sqrt(channel / (20 * audioBlockFrames));
        return energy;
    };
    // Leave the aggregate skid at zero. Exercise the real snapshot adapter
    // and tyre bus, including the warning region the old scalar missed.
    const auto ear = cockpit(race, 0);
    auto& car = race.vehicle(0);
    auto& patches = car.forces.contacts;
    auto& front = patches[0];
    front.speed = 32;
    front.load = 1500;
    front.lateralDemand = .8;
    const auto warning = measure(sample(ear));
    front.lateralDemand = 1.5;
    const auto slide = measure(sample(ear));
    check(warning[0] > 100 && slide[0] > warning[0] * 2 && slide[0] > 2.5 * slide[1],
          "left scrub precedes a stronger left slide");
    car.wheels.state.film[0] = .9;
    car.wheels.state.aquaplaning = true;
    const auto wet = measure(sample(ear));
    car.wheels.state.film[0] = 0;
    car.wheels.state.aquaplaning = false;
    front.surface = DrivingSurface::runoff;
    const auto grass = measure(sample(ear));
    check(wet[0] < .2 * slide[0] && grass[0] < .1 * slide[0], "water and runoff suppress rubber squeal");
    front.surface = DrivingSurface::road;
    front.missing = true;
    check(measure(sample(ear))[0] == 0, "a missing tyre is silent");
    front.missing = false;
    std::swap(patches[0], patches[1]);
    const auto right = measure(sample(ear));
    check(right[1] > 2.5 * right[0], "front right slide moves to the right speaker");
    race.vehicle(1).forces.contacts[1] = patches[1];
    patches[1] = {};
    const auto& rival = race.cars[1];
    const RaceListener rail{rival.x, rival.y + 12, rival.z + .45, 0, Microphone::trackside, 0};
    auto passing = sample(rail);
    const auto beside = measure(passing);
    check(beside[0] > 200 && beside[1] == 0, "a non-focused car screeches at its own trackside position");
    AudioRenderer receiver;
    check(power(receiver.render(passing, mix)) == 0, "the tyre sound has a flight time");
    for (int i = 0; i < 8; ++i) receiver.render(passing, mix);
    check(power(receiver.render(passing, mix)) > 1e4, "the passing skid arrives at the microphone");
    mix.set(AudioLayer::tyres, 0);
    check(power(receiver.render(passing, mix)) == 0, "the tyre fader also silences the delayed skid");
    mix.set(AudioLayer::tyres, 1);
    passing.paused = true;
    receiver.render(passing, mix);
    race.vehicle(1).forces.contacts[1] = {};
    const auto silent = sample(rail);
    for (int i = 0; i < 10; ++i)
        check(power(receiver.render(silent, mix)) == 0, "pause discarded outstanding tyre sounds");
    std::cout << "Tyre RMS: scrub " << warning[0] << ", slide " << slide[0]
              << ", aquaplane " << wet[0] << ", passing rival " << beside[0] << std::endl;
}

void flybyAudio() {
    const std::vector<Node> straight{{-200, 0, 0, 6, 6}, {200, 0, 0, 6, 6},
                                     {200, 200, 0, 6, 6}, {-200, 200, 0, 6, 6}};
    double railPower = 0;
    for (const double offset : {6., 18.}) {
        Race race(straight, 1, 0);
        auto& car = race.cars.front();
        car.y = car.z = car.heading = 0;
        car.speed = 70;
        car.gas = .9;
        car.gear = 4;
        race.vehicle(0).engine.state.rpm = 9300;
        const auto microphone = offset < 10 ? Microphone::trackside : Microphone::grandstand;
        const RaceListener ear{0, offset, 1.6, 0, microphone, 0};
        RaceAudio scene;
        AudioRenderer mixer, windMixer;
        AudioPreferences engines, wind;
        engines.levels.fill(0);
        wind.levels.fill(0);
        wind.set(AudioLayer::direct, 1);
        wind.set(AudioLayer::wind, 1);
        for (const auto layer : {AudioLayer::exhaust, AudioLayer::intake, AudioLayer::mechanics, AudioLayer::direct}) {
            engines.set(layer, 1);
        }
        std::array<double, 400> levels{}, windLevels{};
        for (std::size_t block = 0; block < levels.size(); ++block) {
            car.x = -140 + .7 * static_cast<double>(block);
            const auto frame = scene.sample(race, ear, false, nullptr, nullptr, .01);
            levels[block] = power(mixer.render(frame, engines));
            windLevels[block] = power(windMixer.render(frame, wind));
        }
        const auto mean = [](const auto& samples, int first, int last) {
            return std::accumulate(samples.begin() + first, samples.begin() + last, 0.) / (last - first);
        };
        const auto farther = mean(levels, 20, 60), approach = mean(levels, 138, 156);
        const auto closing = mean(levels, 168, 181), beside = mean(levels, 194, 207), leaving = mean(levels, 245, 267);
        int peak = 6, windPeak = 6;
        for (int centre = 7; centre < static_cast<int>(levels.size()) - 6; ++centre) {
            if (mean(levels, centre - 6, centre + 7) > mean(levels, peak - 6, peak + 7)) peak = centre;
            if (mean(windLevels, centre - 6, centre + 7) > mean(windLevels, windPeak - 6, windPeak + 7)) windPeak = centre;
        }
        const double peakPower = mean(levels, peak - 6, peak + 7);
        const double whooshPower = mean(windLevels, windPeak - 6, windPeak + 7);
        std::cout << offset << (microphone == Microphone::trackside ? " m trackside" : " m grandstand")
                  << " pass, " << 10 * std::log10(beside / approach)
                  << " dB rise on approach, close RMS " << std::sqrt(beside)
                  << ", peak at " << -140 + .7 * peak << " m along the track." << std::endl;
        check(closing > approach && beside > 4 * approach && peakPower > 4 * farther && beside > 2 * leaving,
              "the engine builds to a clear peak at the rail and fades after the car passes");
        check(std::abs(-140 + .7 * peak) < 7 && beside > .86 * peakPower,
              "the drive-by is at full intensity as the car reaches the microphone");
        std::cout << "  Air rush RMS " << std::sqrt(whooshPower) << ", peak at "
                  << -140 + .7 * windPeak << " m along the track." << std::endl;
        check(std::abs(-140 + .7 * windPeak) < 9 && whooshPower > .075 * beside
              && whooshPower > 10 * std::max(mean(windLevels, 168, 181), mean(windLevels, 232, 248)),
              "an audible air burst peaks beside the camera and fades on departure");
        if (microphone == Microphone::trackside) railPower = beside;
        else check(railPower > 1.75 * beside, "a pass at the rail is louder than the same pass in the grandstand");
    }
}

void adelaideAudio(const DriverModel& model, const std::shared_ptr<const RadioBank>& bank) {
    check(model && model->adelaide && model->adelaide->circuit, "Adelaide circuit is absent from asset pack");
    RaceSettings settings;
    settings.track = model->adelaide;
    settings.kerbs = true;
    settings.live = std::make_shared<LiveSettings>();
    const auto road = model->adelaide->circuit->nodes();
    Race grid(road, 26, 3, model, settings);
    std::cout << "Adelaide grid created on the packaged circuit." << std::endl;
    RaceAudio world;
    auto first = world.sample(grid, cockpit(grid, 0), false, nullptr, bank, 0);
    check(first.count == 26 && first.motors[0].identity == 1, "the works V10 leads the audio frame");
    std::set<std::shared_ptr<const EngineSound>> profiles;
    for (std::size_t i = 0; i < first.count; ++i) {
        const auto& engine = grid.vehicle(i).engine;
        const auto& motor = first.motors[i];
        check(motor.profile && motor.profile->strokes && motor.profile->matches(engine.spec.engine)
              && motor.rpm == engine.displayRpm(), "each entrant plays its fitted 1989 engine at dash RPM");
        check(motor.profile == first.motors[i ^ 1].profile, "teammates share their engine response");
        profiles.insert(motor.profile);
    }
    check(profiles.size() == 13, "all 13 installations have distinct responses");
    std::cout << "Adelaide mixer prepared " << profiles.size() << " fitted profiles." << std::endl;
    const auto& lead = grid.cars[0];
    const RaceListener distant{lead.x + 360, lead.y + 210, lead.z + 3, lead.heading, Microphone::trackside, 0};
    const auto parked = world.sample(grid, distant, false, nullptr, bank, 0);
    check(std::ranges::none_of(parked.motors, [](const auto& motor) { return motor.ambientGain > 0; }),
          "the distant field starts when cars move");
    AudioRenderer render;
    double energy = 0, sampling = 0, mixing = 0;
    for (int block = 0; block < 300; ++block) {
        grid.step({}, true);
        if (block % 5 != 0) grid.step({}, true);
        const auto before = Clock::now();
        const auto frame = world.sample(grid, cockpit(grid, 0), false, nullptr, bank, .01);
        const auto scene = Clock::now();
        energy += power(render.render(frame));
        const auto audio = Clock::now();
        sampling += std::chrono::duration<double, std::milli>(scene - before).count();
        mixing += std::chrono::duration<double, std::milli>(audio - scene).count();
        const auto focus = world.sample(grid, cockpit(grid, 6), false, nullptr, bank, 0);
        check(focus.motors[0].identity == 7 && focus.motors[6].identity == 1,
              "changing the focused car retains physical audio identities");
    }
    check(std::sqrt(energy / 300) > 1000, "26 simulated engines reach the mixer");
    auto field = world.sample(grid, distant, false, nullptr, bank, .01);
    const auto distantCars = std::ranges::count_if(field.motors, [](const auto& motor) {
        return motor.ambientGain > 0 && motor.gain == 0;
    });
    check(distantCars > 12, "a spectator away from the race hears the moving field beyond the detailed engine range");
    for (auto& motor : field.motors) motor.gain = 0;
    df::AudioPreferences fieldOnly;
    fieldOnly.levels.fill(0);
    fieldOnly.set(AudioLayer::exhaust, 1);
    fieldOnly.set(AudioLayer::direct, 1);
    AudioRenderer distantRender;
    double roar = 0;
    for (int i = 0; i < 20; ++i) roar += power(distantRender.render(field, fieldOnly));
    check(std::sqrt(roar / 20) > 500, "the distant field is audible through the live race mixer");
    std::cout << "Trackside field " << distantCars << " distant engines, RMS " << std::sqrt(roar / 20) << std::endl;
    const auto& leader = grid.cars[0];
    const RaceListener outside{leader.x + 10, leader.y + 16, leader.z + 3, leader.heading, Microphone::trackside, 0};
    const auto remote = world.sample(grid, outside, false, nullptr, bank, .01);
    check(remote.motors[0].gain < 1 && remote.motors[0].travelTime > 0 && std::abs(remote.motors[0].pan) > .1,
          "trackside mics receive a spatially delayed engine");
    const auto projection = [&](double offset) {
        const RaceListener ear{leader.x + offset * std::cos(leader.heading),
            leader.y + offset * std::sin(leader.heading), leader.z + .45, leader.heading, Microphone::trackside, 0};
        return world.sample(grid, ear, false, nullptr, bank, .01).motors[0].exhaustDirection;
    };
    check(projection(-12) > .95 && projection(12) < -.95, "the passing exhaust faces away on approach");
    const auto running = std::ranges::find_if(grid.cars, [](const auto& car) { return car.speed > 10; });
    check(running != grid.cars.end(), "a moving car is available for the trackside check");
    const auto index = static_cast<std::size_t>(running - grid.cars.begin());
    const RaceListener rail{running->x - 7 * std::sin(running->heading), running->y + 7 * std::cos(running->heading),
                           running->z + 1.5, running->heading, Microphone::trackside, index};
    auto close = world.sample(grid, rail, false, nullptr, bank, .01);
    check(close.motors[0].roarBlend > .5 && close.motors[0].roarBlend < 1,
          "a passing car retains exterior engine detail under the ambient roar");
    for (auto& motor : close.motors) motor.ambientGain = 0;
    for (std::size_t i = 1; i < close.count; ++i) close.motors[i].gain = 0;
    AudioRenderer closeRender;
    double passing = 0;
    for (int i = 0; i < 30; ++i) {
        const auto block = closeRender.render(close, fieldOnly);
        if (i >= 10) passing += power(block);
    }
    std::cout << "Single engine passing the rail, RMS " << std::sqrt(passing / 20) << std::endl;
    check(passing > 12.25 * roar, "the close roar dominates the distant field");
    const RaceListener ahead{running->x + 30 * std::cos(running->heading), running->y + 30 * std::sin(running->heading),
                            running->z + .45, running->heading, Microphone::trackside, index};
    const auto approach = world.sample(grid, ahead, false, nullptr, bank, .01).motors[0];
    check(approach.directTravelTime > approach.travelTime && approach.directDoppler > 1,
          "the close flyby pitch uses the car position when the wave was emitted");
    grid.live()->strike(grid, 0, {16, 4, HitEnd::front, -1, 1, true});
    const auto hit = world.sample(grid, cockpit(grid, 0), false, nullptr, bank, .01);
    const auto next = world.sample(grid, cockpit(grid, 0), false, nullptr, bank, .01);
    check(hit.impact > 10 && next.impact == 0, "contact events strike the mixer exactly once");
    check(power(render.render(hit)) > 1e6, "a live wall strike generates PCM");
    const auto paused = world.sample(grid, outside, true, nullptr, bank, .033);
    check(power(render.render(paused)) == 0 && !world.radio().active(), "focus loss flushes audio and radio");
    std::cout << "26-car Adelaide launch RMS " << std::sqrt(energy / 300)
              << ", snapshot " << sampling / 3 << " ms/s, render " << mixing / 3 << " ms/s" << std::endl;
}

void wetWeekend(const std::filesystem::path& assets, const DriverModel& model,
                const std::shared_ptr<const RadioBank>& bank) {
    using namespace df::career;
    auto setup = defaultsFor(Mode::Championship);
    setup.seed = 1967;
    setup.weather = "rain";
    setup.reliability = "off";
    setup.laps = 3;
    auto championship = Career::create(setup);
    auto scheduled = *championship.nextSession(assets / "circuits");
    TrainingGround ground(model);
    Weekend session(scheduled, ground.survey(scheduled), model);
    std::cout << "Rainy Goldstone shakedown completed." << std::endl;
    SessionChoice choice;
    choice.sky = Sky::rain;
    choice.laps = 3;
    choice.strategy.delegate = true;
    choice.strategy.plans[0].push_back({0, TyreCompound::wet, 11});
    // Leave the receiver time for its start check and green flag before a box call.
    choice.strategy.plans[0].push_back({2, TyreCompound::wet, 6});
    session.start(choice);
    RaceAudio world;
    AudioRenderer render;
    std::set<std::string> spoken;
    int pitFrames = 0, wheelFrames = 0, wetFrames = 0, wetRms = 0;
    unsigned elapsed = 0;
    const auto initial = world.sample(session.race(), cockpit(session.race(), 0), false, &session, bank, 0);
    check(initial.count == 6 && initial.motors[0].profile->geometry.family == EngineFamily::v12
          && initial.motors[2].profile->geometry.family == EngineFamily::v8
          && initial.motors[4].profile->geometry.family == EngineFamily::i6,
          "the constructors supply V12, V8 and inline-six audio to the first historical race");
    while (!session.done() && elapsed < 120 * 360) {
        session.step();
        if (++elapsed % 4) continue;
        const auto grid = world.sample(session.race(), cockpit(session.race(), 0), false, &session, bank, 4 * tickSeconds);
        pitFrames += grid.ambience.lane > .4 ? 1 : 0;
        wheelFrames += grid.ambience.wheelGun > .4 ? 1 : 0;
        wetFrames += grid.ambience.rain > .1 ? 1 : 0;
        if (const auto transmission = grid.radio; transmission && !transmission->recording.empty()) {
            spoken.insert(transmission->call.text);
        }
        if (!(elapsed % 120) && grid.ambience.rain > .1) {
            wetRms = std::max(wetRms, static_cast<int>(std::sqrt(power(render.render(grid)))));
        }
    }
    check(session.done() && session.complete() && !session.pits().history[0].empty(),
          "wet weekend completes a real pit stop and classification");
    check(wetFrames > 500 && pitFrames > 30 && wheelFrames > 10 && wetRms > 1000,
          "rain, a moving field and crew work reach the soundscape");
    std::cout << scheduled.track << " full rainy game, " << session.race().elapsed << " s, "
              << wetFrames << " wet snapshots, " << pitFrames << " pit snapshots, " << wheelFrames
              << " wheel-gun snapshots, wet PCM RMS " << wetRms << ", " << spoken.size() << " unique phrases\n";
    for (const auto& phrase : spoken) std::cout << "  " << phrase << '\n';
    check(spoken.contains("GREEN FLAG.") && spoken.contains("SEVEN, BOX THIS LAP.") && spoken.contains("GO, GO, GO."),
          "the speech bank plays race start, box and pit release calls");
}

} // namespace

int wmain(int argc, wchar_t** argv) try {
    if (argc != 3) throw std::invalid_argument("audio-race-tests <native build> <radio archive>");
    const std::filesystem::path assets(argv[1]);
    const auto bank = RadioBank::load(argv[2]);
    const auto model = drivers::loadModel(assets / "Adelaide.dfai", assets / "data");
    suspensionAudio();
    tyreAudio();
    flybyAudio();
    adelaideAudio(model, bank);
    wetWeekend(assets, model, bank);
    return 0;
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
