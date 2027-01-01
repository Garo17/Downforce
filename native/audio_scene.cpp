#include "audio_scene.hpp"

#include "audio_engine.hpp"
#include "audio_tyres.hpp"
#include "live.hpp"
#include "weather.hpp"
#include "weekend.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <utility>

namespace df {
namespace {

double unit(double scalar) { return std::clamp(scalar, 0., 1.); }

bool nearListener(Microphone microphone) {
    return microphone == Microphone::cockpit || microphone == Microphone::chase;
}

double sideOf(double dx, double dy, double distance, const RaceListener& listener) {
    return std::clamp((-dx * std::sin(listener.heading) + dy * std::cos(listener.heading))
                      / std::max(4., distance), -1., 1.);
}

double falloff(double distance, double reference) {
    return reference / (reference + distance);
}

void directPath(Motor& motor, double dx, double dy, double distance, double headingX, double headingY,
                double speed, double listenerVx, double listenerVy) {
    constexpr double soundSpeed = 343.;
    const double velocity = std::clamp(speed, -150., 150.);
    const double vx = velocity * headingX, vy = velocity * headingY;
    const double projection = dx * vx + dy * vy;
    const double square = distance * distance;
    // Solve for where the car was when the wave now at the listener left it.
    const double time = distance > 0 ? square / (projection
        + std::sqrt(projection * projection + (soundSpeed * soundSpeed - velocity * velocity) * square)) : 0.;
    const double x = dx - vx * time, y = dy - vy * time;
    const double path = std::max(1., soundSpeed * time);
    const double source = (x * vx + y * vy) / path;
    const double listener = (x * listenerVx + y * listenerVy) / path;
    motor.directTravelTime = time;
    motor.directDoppler = std::clamp((soundSpeed + listener) / (soundSpeed + source), .70, 1.40);
    motor.exhaustDirection = (x * headingX + y * headingY) / std::max(2., path);
}

double pathObstruction(const Circuit& course, const Car& source, const RaceListener& listener, double distance) {
    if (distance < 8 || distance > 650) return 0;
    const auto count = std::clamp(static_cast<int>(distance / 2), 4, 40);
    double obstruction = 0;
    for (int i = 1; i < count; ++i) {
        const double t = static_cast<double>(i) / count;
        const double x = std::lerp(listener.x, source.x, t);
        const double y = std::lerp(listener.y, source.y, t);
        const double z = std::lerp(listener.z, source.z + .45, t);
        const double ground = course.heightAt(x, y);
        if (z + .8 < ground) obstruction = std::max(obstruction, .77);
        if (z < ground + 2.1 && course.surfaceAt(x, y, z) == DrivingSurface::barrier) {
            obstruction = std::max(obstruction, .59);
        }
        for (const auto& deck : course.decks) {
            const auto local = deck.local(x, y);
            if (std::abs(local.x) < deck.halfDeck && std::abs(local.y) < deck.halfWidth
                && std::abs(z - course.drivingHeight(x, y, ground + deck.height)) < 1.6) {
                obstruction = std::max(obstruction, .53);
            }
        }
    }
    return obstruction;
}

void tyreSounds(Motor& motor, const Vehicle& v, bool focused, Microphone mic, double distance) {
    const bool nearby = nearListener(mic);
    const bool onboard = focused && nearby;
    const bool cockpit = onboard && mic == Microphone::cockpit;
    // A trackside microphone hears every passing car, regardless of camera focus.
    // The distant exhaust crossfade and engine shutdown do not apply to rubber.
    double level = 1;
    if (!nearby) {
        const double fade = unit(1 - distance * distance / (140 * 140));
        level = fade * fade / std::hypot(1., distance / 15);
    } else if (!focused) {
        level = .72 * unit(1 - distance / 80) / (1 + distance * distance / (14 * 14));
    }
    if (v.engine.spec.engine.voice1989) {
        const double speed = unit(std::abs(motor.speed) / 80);
        const double far = unit(1 - std::sqrt(2.) * level);
        const double perspective = mic == Microphone::cockpit ? .92 - .15 * speed * speed : .81;
        level *= 1.22 * (!nearby ? .92 + .48 * far * far : perspective * (focused ? 1 : .54));
    }
    motor.tyreGain = float(level * (1 - .62 * motor.occlusion));
    if (motor.tyreGain < .008f) return;
    const auto& state = v.wheels.state;
    for (std::size_t i = 0; i < motor.tyres.size(); ++i) {
        const auto& w = v.forces.contacts[i];
        if (w.missing) continue;
        const auto& tread = state.tyres[i].tread;
        const double wear = (tread[0].wear + tread[1].wear + tread[2].wear) / 3;
        motor.tyres[i] = tyreSound(i, {w.speed, w.load, w.lateralDemand, w.longitudinalDemand,
            v.forces.brake, state.film[i], wear, w.surface != DrivingSurface::road, state.aquaplaning}, cockpit);
    }
}

void wearSound(Ambience& a, const Vehicle& v) {
    const auto& power = v.engine.state;
    const auto& tyres = v.wheels.state.tyres;
    a.internals = unit(1.8 * *std::ranges::max_element(power.life.wear) + .40 * power.oil.starvation);
    a.leaks = unit(.35 * power.oil.leak + .35 * power.cooling.blockage + .9 * power.hydraulics.leak);
    a.runningGear = unit(.60 * power.gearWear + .50 * power.clutch.grind);
    for (std::size_t i = 0; i < tyres.size(); ++i) {
        const auto& tyre = tyres[i];
        if (tyre.leak * .25 > a.airLoss || (tyre.punctured && (tyre.targetPressure - tyre.pressure) / 14. > a.carcass)) {
            a.tyrePan = i % 2 ? .64 : -.64;
        }
        a.airLoss = std::max(a.airLoss, unit(tyre.leak * .25));
        if (tyre.punctured) {
            a.carcass = std::max(a.carcass, unit((tyre.targetPressure - tyre.pressure) / 14.));
            a.rim = std::max(a.rim, unit((6 - tyre.pressure) / 6.));
        }
    }
}

SoundRoom reflections(const Circuit& circuit, const RaceListener& ear) {
    SoundRoom room;
    if (ear.microphone == Microphone::helicopter) return room;
    constexpr double maxWallRange = 35;
    const auto walls = circuit.wallsNear(ear.x, ear.y, maxWallRange, ear.z);
    for (const auto& point : walls) {
        const double dx = point.x - ear.x, dy = point.y - ear.y;
        const double distance = std::hypot(dx, dy);
        if (distance > maxWallRange || ear.z - circuit.heightAt(point.x, point.y) > 8) continue;
        const double pan = sideOf(dx, dy, distance, ear);
        const double gain = std::pow(1 - distance / maxWallRange, 1.5) * (circuit.adelaide ? .51 : .28) * std::abs(pan);
        auto& side = pan < 0 ? room.left : room.right;
        if (gain > side.gain) side = {distance, gain, .85 * pan};
    }
    const auto landmark = [&](CircuitPoint point, SoundSurface& surface, double range, double strength) {
        const double dx = point.x - ear.x, dy = point.y - ear.y;
        const double distance = std::hypot(dx, dy);
        const double gain = strength * unit(1 - distance / range);
        if (gain > surface.gain) surface = {distance, gain, sideOf(dx, dy, distance, ear)};
    };
    if (!circuit.gates.empty()) {
        const auto& start = circuit.gates.front();
        for (const double station : {-42., -14., 14.}) {
            landmark(start.center + start.forward * station + start.forward.right() * 27,
                     room.building, 83, circuit.adelaide ? .36 : .25);
        }
        landmark(start.center + start.forward * 24 - start.forward.right() * 29, room.stand, 96, .31);
    }
    for (const auto& deck : circuit.decks) {
        const auto local = deck.local(ear.x, ear.y);
        const double overhead = circuit.drivingHeight(ear.x, ear.y, ear.z + deck.height) - ear.z;
        if (overhead <= 0 || overhead > 7) continue;
        const double cover = unit((deck.halfDeck + 8 - std::abs(local.x)) / 8)
            * unit((deck.halfWidth + 5 - std::abs(local.y)) / 5);
        if (.58 * cover > room.roof.gain) room.roof = {overhead, .58 * cover, 0};
    }
    for (int i = 0; i < 16; ++i) {
        const double angle = 2 * std::numbers::pi * i / 16;
        const double ux = std::cos(angle), uy = std::sin(angle);
        for (double distance : {16., 26., 38., 52., 68., 86.}) {
            const double x = ear.x + distance * ux, y = ear.y + distance * uy;
            const double gain = std::clamp((circuit.heightAt(x, y) - ear.z - 1.5) / distance, 0., .3);
            if (gain > room.hill.gain) room.hill = {distance, gain, sideOf(ux * distance, uy * distance, distance, ear)};
        }
    }
    return room;
}

} // namespace

void RaceAudio::reset() {
    const int channel = radio_.channel();
    *this = RaceAudio{};
    radio_.setChannel(channel);
}

AudioFrame RaceAudio::sample(const Race& race, const RaceListener& listener, bool paused,
                             const Weekend* weekend, const std::shared_ptr<const RadioBank>& bank,
                             double seconds) {
    if (weekend && (!weekend->started() || &weekend->race() != &race)) weekend = nullptr;
    const bool newSession = race_ != &race || weekend_ != weekend || race.ticks() < tick_;
    if (newSession) {
        reset();
        race_ = &race;
        weekend_ = weekend;
        eventTick_ = race.ticks() > 12 ? race.ticks() : 0;
        if (!paused) {
            if ((!weekend && race.ticks() == 0) || (weekend && weekend->countdown() > 0)) {
                const int number = radio_.channel() == 8 ? 8 : 7;
                const char* reply = number == 7 ? "SEVEN. LOUD AND CLEAR." : "EIGHT. LOUD AND CLEAR.";
                radio_.say("check", {RadioRole::engineer, 0, "RADIO CHECK.", 1, 0, {}, {}},
                           RadioCall{RadioRole::driver, number, reply, 1, 0, {}, {}}, 1.);
            } else if (weekend && weekend->report().run != Run::race && race.ticks() == 0) {
                const auto number = listener.focus == 1 ? 8 : 7;
                radio_.address(number, "session", "OUT LAP.");
            }
        }
    }
    // Calls are normally displayed until the device finishes their transmission.
    // Focus loss discards on-air and queued audio and advances the event cursor.
    const bool wasPaused = paused_;
    if (paused && !wasPaused) radio_.clear();
    paused_ = paused;
    AudioFrame frame;
    frame.paused = paused;
    frame.flush = newSession;
    frame.stableIdentities = true;
    frame.microphone = listener.microphone;
    if (race.cars.empty() || listener.focus >= race.cars.size()) {
        focus_ = audioMaxMotors;
        return frame;
    }
    const auto& car = race.cars[listener.focus];
    const auto& vehicle = race.vehicle(listener.focus);
    const auto& wheels = vehicle.wheels.state;
    const auto previousBumpStrike = std::exchange(bumpStrike_, wheels.bumpStrike);
    const bool wasBottomed = std::exchange(bottomed_, vehicle.forces.bottomed);
    const auto& power = vehicle.engine.state;
    const auto* live = race.live();
    const auto* weather = race.environment();
    const auto& track = race.settings().track;
    const auto* circuit = track && track->circuit ? track->circuit.get() : nullptr;
    const double time = std::isfinite(seconds) ? std::clamp(seconds, 0., .5) : 0;
    const double distance = std::hypot(car.x - listener.x, car.y - listener.y, car.z + .45 - listener.z);
    const bool cabin = listener.microphone == Microphone::cockpit;
    const bool local = nearListener(listener.microphone);
    const auto previousTick = tick_;
    const bool focusChanged = focus_ != listener.focus;
    const bool micChanged = microphone_ != listener.microphone || focusChanged;
    focus_ = listener.focus;
    microphone_ = listener.microphone;
    tick_ = race.ticks();
    auto& a = frame.ambience;
    cheers_ *= std::exp(-time * 1.5);
    if (auto events = live ? &live->events : nullptr; events && !events->empty()) {
        std::size_t ordinal = 0;
        for (auto it = events->rbegin(); it != events->rend() && it->tick >= eventTick_; ++it) {
            if (it->tick == eventTick_) ++ordinal;
        }
        std::size_t observed = 0;
        for (const auto& event : *events) {
            if (event.tick < eventTick_ || (event.tick == eventTick_ && ++observed <= eventsOnTick_)) continue;
            if (event.driver >= race.cars.size()) continue;
            const auto& source = race.cars[event.driver];
            const double x = source.x - listener.x, y = source.y - listener.y;
            const double d = std::hypot(x, y);
            const double gain = cabin && event.driver == listener.focus ? 1. : falloff(d, 8);
            switch (event.kind) {
            case LiveEvent::Kind::impact:
                if (event.value * gain > frame.impact) {
                    frame.impact = event.value * gain;
                    a.impactPan = sideOf(x, y, d, listener);
                    a.damage = unit(event.value / 29.);
                }
                if (event.value > 10 && d < 130) cheers_ = std::max(cheers_, .76 * falloff(d, 55));
                break;
            case LiveEvent::Kind::debris: a.debris = std::max(a.debris, gain * unit(event.value / 12)); break;
            case LiveEvent::Kind::puncture: a.blowout = std::max(a.blowout, gain * .85); break;
            case LiveEvent::Kind::retired: a.breakdown = std::max(a.breakdown, gain * .71); break;
            case LiveEvent::Kind::pass:
                if (d < 125) cheers_ = std::max(cheers_, .68 * falloff(d, 40));
                break;
            default: break;
            }
            if (!paused) observeRadio(race, weekend, event);
        }
        const auto latest = events->back().tick;
        if (latest == eventTick_) {
            eventsOnTick_ = ordinal;
        } else {
            eventTick_ = latest;
            eventsOnTick_ = static_cast<std::size_t>(std::find_if(events->rbegin(), events->rend(),
                [&](const LiveEvent& event) { return event.tick != latest; }) - events->rbegin());
        }
    } else if (tick_ != previousTick) {
        frame.impact = car.impact * (cabin ? 1. : falloff(distance, 9));
    }
    observe(race, weekend, time);
    if (paused) {
        radio_.clear();
        return frame;
    }
    radio_.update(time, bank);
    frame.radio = radio_.transmission();

    a.proximity = cabin ? 1. : falloff(distance, 10.);
    a.speed = std::abs(car.speed);
    frame.skid = unit(std::abs(car.slip));
    a.scrape = unit(car.scrape);
    a.damage = std::max(a.damage, unit(frame.impact / 22.));
    if (!race.waiting(listener.focus)) {
        a.brake = unit(vehicle.forces.brake / 1.35 + car.brake * .25);
        if (!focusChanged && !wasPaused && tick_ != previousTick && !car.retired) {
            // The wheel counters accumulate edge travel, including across skipped physics ticks.
            std::array<double, 4> strikes{};
            for (std::size_t i = 0; i < strikes.size(); ++i) {
                strikes[i] = std::max(0., wheels.bumpStrike[i] - previousBumpStrike[i]);
            }
            const bool hitFloor = vehicle.forces.bottomed && !wasBottomed;
            a.suspension = unit(34 * std::ranges::max(strikes) + (hitFloor ? .40 : 0.));
            const double left = strikes[0] + strikes[2], right = strikes[1] + strikes[3];
            a.suspensionPan = std::clamp((right - left) / std::max(.002, left + right), -.8, .8);
        }
        for (const auto& wheel : vehicle.forces.contacts) {
            if (wheel.surface != DrivingSurface::road) a.offRoad += .25;
        }
        a.clutch = unit(power.clutch.slip * .33 + .60 * power.clutch.grind);
        a.gearbox = car.gear == 0 ? 0. : unit(a.speed / 80. * (.41 + .59 * std::abs(car.gas)));
        a.differential = unit(power.diffScrub * .54 + std::abs(car.steer) * .23 * std::abs(car.gas));
        a.aero = unit(.28 + (.50 * vehicle.setup.wing.front + .25 * vehicle.setup.wing.rear) / 30.);
        a.wake = unit(power.cooling.wake * 2);
        if (weather) {
            a.rain = weather->rainAt(listener.x, listener.y);
            a.water = unit(weather->waterAt(car.x, car.y));
            a.spray = unit(a.water * a.proximity * (1 + wheels.aquaplaning * .38));
            a.waterPan = .84 * (wheels.film[1] + wheels.film[3] - wheels.film[0] - wheels.film[2]);
            const double rise = a.water - previousWater_;
            if (rise > .10 && a.speed > 9 && !micChanged) a.splash = unit(rise * a.speed * .09);
            previousWater_ = a.water;
            a.crosswind = std::clamp((-weather->wind[0] * std::sin(listener.heading)
                + weather->wind[1] * std::cos(listener.heading)) / 10, -1., 1.);
        }
        wearSound(a, vehicle);
    }
    if (weather && race.waiting(listener.focus)) a.rain = weather->rainAt(listener.x, listener.y);
    a.electrics = unit(power.delivery.cavitation * .40 + power.electrical.slip * .6
        + power.hydraulics.actuation * .08 + power.electrical.blackout * .12);
    if (power.delivery.running && !car.retired && car.rpm > 0) {
        const double pressure = std::max(0., power.delivery.pressure);
        a.fuelPump = .7 * pressure / (pressure + 3) + .3 * car.gas;
        a.fuelCavitation = unit(power.delivery.cavitation);
        a.backupFuelPump = power.delivery.backup;
    }
    a.alternatorRpm = power.electrical.cranking ? 0 : power.electrical.rpm * 1.9;
    a.alternatorLoad = power.electrical.output / (30 + std::max(0., power.electrical.output));
    a.beltSlip = power.electrical.slip;
    a.hydraulicFlow = unit(power.hydraulics.flow * .61 + power.hydraulics.actuation * .24);
    a.rackSpeed = unit(std::abs(vehicle.rack.velocity) * .25 + vehicle.rack.kick * .33);
    a.rackWear = unit(vehicle.rack.wear + std::abs(vehicle.rack.bent));
    a.starter = power.electrical.cranking ? 1.0 : 0.;
    a.firing = unit(power.clutch.restart * .75 + power.ignition.misfire * .33);
    a.rundown = power.clutch.stalled ? unit(std::max(0., 1. - power.clutch.eventTime * .67)) : 0.;
    if (live && live->inLane(race, listener.focus)) a.lane = .78;
    if (weekend && listener.focus < weekend->pits().visits.size()) {
        const auto& visit = weekend->pits().visits[listener.focus];
        if (visit) {
            a.lane = std::max(a.lane, .74);
            a.garage = visit->phase == PitVisit::Phase::queue ? .62 : .22;
            if (visit->phase == PitVisit::Phase::service) {
                a.wheelGun = visit->stop.compound && visit->progress < std::min(4., visit->service) ? .93 : .12;
                a.service = unit((visit->added > 0 ? .67 : .29) + (visit->repairs > 0 ? .28 : 0.));
            }
        }
    }
    if (race.waiting(listener.focus) && weekend) a.garage = .42;
    const auto& grid = race.cars.front();
    const double standX = circuit && !circuit->route.empty() ? circuit->route.front().x : grid.x;
    const double standY = circuit && !circuit->route.empty() ? circuit->route.front().y : grid.y;
    const double toStand = std::hypot(standX - listener.x, standY - listener.y);
    a.crowd = .80 * falloff(toStand, 83) * (cabin ? .29 : listener.microphone == Microphone::grandstand ? 1.6 : 1.);
    a.crowdPan = sideOf(standX - listener.x, standY - listener.y, toStand, listener);
    a.cheers = unit(cheers_ * (cabin ? .44 : 1.));
    a.trackside = (local ? .08 : .34) * (1 - .5 * a.rain);
    a.rotor = listener.microphone == Microphone::helicopter ? .84 : 0.;

    const bool updatePaths = micChanged || tick_ < acousticTick_ || tick_ - acousticTick_ >= 12;
    if (updatePaths && circuit) {
        acousticTick_ = tick_;
        room_ = reflections(*circuit, listener);
    }
    a.room = room_;
    const auto count = std::min(race.cars.size(), frame.motors.size());
    frame.count = count;
    const bool rail = listener.microphone == Microphone::trackside || listener.microphone == Microphone::grandstand;
    const double listenerVx = local ? car.speed * std::cos(car.heading) : 0;
    const double listenerVy = local ? car.speed * std::sin(car.heading) : 0;
    for (std::size_t i = 0; i < count; ++i) {
        const auto index = i == 0 ? listener.focus : i == listener.focus ? 0 : i;
        const auto& source = race.cars[index];
        const auto& engine = race.vehicle(index).engine;
        const auto& geometry = engine.spec.engine;
        const double dx = source.x - listener.x, dy = source.y - listener.y;
        const double separation = std::hypot(dx, dy, source.z + .45 - listener.z);
        auto& motor = frame.motors[i];
        motor.identity = static_cast<unsigned>(index) + 1;
        if (geometry.voice1989) {
            motor.rpm = engine.displayRpm();
            motor.shiftRemaining = engine.state.shift;
        } else if (engine.state.rpm > 0) {
            const double fraction = unit((engine.state.rpm - 1800.) / (10500. - 1800.));
            motor.rpm = std::lerp(static_cast<double>(geometry.idleRpm), static_cast<double>(geometry.redlineRpm), fraction);
        }
        motor.gas = source.gas;
        motor.gear = source.gear;
        motor.speed = source.speed;
        motor.misfire = engine.state.ignition.cutMask | engine.state.delivery.cutMask;
        motor.damage = live ? live->entries[index].health[Work::engine] : 0;
        if (cabin && i == 0) {
            motor.gain = 1.;
        } else {
            motor.pan = sideOf(dx, dy, separation, listener);
            const double scale = geometry.voice1989 ? (local && i != 0 ? 20. : 27.) : (local ? 27. : 37.);
            const double pass = rail && geometry.voice1989 ? unit((std::abs(source.speed) - 2) / 10) : 0;
            const double nearRange = separation / 25.;
            const double nearGain = 1 / (1 + nearRange * nearRange * nearRange * nearRange);
            motor.gain = std::lerp(std::pow(falloff(separation, scale), 1.72), nearGain, pass);
            if (geometry.voice1989 && local && i != 0) motor.gain *= .62;
            if (motor.gain < .004) motor.gain = 0;
            const double headingX = std::cos(source.heading), headingY = std::sin(source.heading);
            const double sourceHeading = dx * headingX + dy * headingY;
            const double radial = (source.speed * sourceHeading - listenerVx * dx - listenerVy * dy)
                / std::max(separation, 1.);
            motor.exhaustDirection = sourceHeading / std::max(separation, 2.);
            motor.doppler = 343 / std::clamp(343 + radial, 245., 490.);
            motor.travelTime = separation / 343.;
            if (updatePaths && circuit) obstruction_[index] = static_cast<float>(pathObstruction(*circuit, source, listener, separation));
            motor.occlusion = obstruction_[index];
            motor.gain *= 1 - .62 * motor.occlusion;
            if (!local && geometry.voice1989 && motor.rpm > 0 && std::abs(source.speed) >= 2
                && !source.retired && !race.waiting(index)) {
                const double blend = unit((separation - 65) / 65);
                const double passBlend = unit((separation - 28) / 102);
                const double range = std::min(1., separation / 1800);
                const double horizon = 1 - range * range;
                const double load = (.40 + .60 * unit(source.gas)) * unit(std::abs(source.speed) / 22);
                const double diffuse = std::lerp(blend, std::sqrt(passBlend), pass);
                motor.ambientGain = diffuse * load * horizon * horizon * (.456 + .192 * unit(a.crowd));
                // Both paths use the same pressure pulses, so crossfade their amplitudes.
                motor.gain *= 1 - diffuse;
                // Keep the close engine detail underneath the roar of the passing car.
                motor.roarBlend = .78 * pass;
            }
            if (geometry.voice1989 && motor.gain > 0) {
                directPath(motor, dx, dy, separation, headingX, headingY, source.speed, listenerVx, listenerVy);
            }
            if (weather && separation < 75 && source.speed > 12) {
                a.spray += .42 * motor.gain * weather->waterAt(source.x, source.y);
            }
        }
        if (race.waiting(index)) motor.gain *= .10;
        if (source.retired) motor.gain = 0;
        // Guided pit motion can retain the final on-track wheel solution.
        if (!source.retired && !race.waiting(index) && !race.visiting(index)) {
            tyreSounds(motor, race.vehicle(index), i == 0, listener.microphone, separation);
        }
        if (engine.spec.turbo) {
            motor.boost = engine.state.turbo.pressure;
            motor.turbineRpm = engine.state.turbo.rpm(*engine.spec.turbo);
            motor.wastegate = engine.state.turbo.gate;
            motor.turboFlutter = engine.state.turbo.flutter;
        }
        auto& profile = profiles_[index];
        if (!profile || !profile->matches(geometry)) profile = makeEngineSound(geometry);
        motor.profile = profile;
    }
    return frame;
}

void RaceAudio::update(Audio& audio, const Race& race, const RaceListener& listener, bool paused,
                       const Weekend* weekend) {
    const auto now = std::chrono::steady_clock::now();
    const auto dt = clock_ == std::chrono::steady_clock::time_point{} ? 0.
        : std::chrono::duration<double>(now - clock_).count();
    audio.update(sample(race, listener, paused || audio.preferences().muted, weekend, audio.radioBank(), dt));
    clock_ = now;
}

} // namespace df
