#include "sound_lab.hpp"

#include "audio_tyres.hpp"
#include "radio.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>

namespace df {
namespace {

using T = SoundLabTab;
using L = AudioLayer;
constexpr double pi = std::numbers::pi;
constexpr double tau = 2 * pi;

double clamp(double f) { return std::clamp(f, 0., 1.); }
double ramp(double x) { const auto u = clamp(x); return u * u * (3 - 2 * u); }
double bump(double t, double center, double width) { return clamp(1 - std::abs(t - center) / width); }
double gate(double t, double start, double stop, double fade) {
    return ramp((t - start) / fade) * ramp((stop - t) / fade);
}

struct TimedHit {
    double time, speed, pan;
};
constexpr TimedHit hits[8][3] = {
    {{.44, 2.5, 0}, {1.52, 3.4, 0}},
    {{.44, 5.8, -.72}, {1.52, 6.5, .72}},
    {{.44, 2.9, -.86}},
    {{.44, 9.5, .50}},
    {{.44, 15.5, -.58}},
    {{.44, 31, 0}},
    {{.44, 39, -.68}, {1.05, 36, .75}, {1.90, 30, -.68}},
    {{.44, 12, .74}, {1.02, 22, -.54}, {1.68, 7, -.52}},
};

void chassis(AudioFrame& frame, int scene, double t) {
    auto& a = frame.ambience;
    const double force = clamp((t - .20) / 1.3) * clamp((2.75 - t) / .75);
    a.speed = 30;
    switch (scene) {
    case 0: break;
    case 1:
        a.brake = force;
        a.speed = 45 - 27 * clamp((t - .4) / 2.3);
        break;
    case 2:
        a.speed = 9 + 21 * clamp(t / 2.7);
        break;
    case 3:
        a.suspension = .48 * bump(t, .49, .10) + .70 * bump(t, 1.26, .10) + .94 * bump(t, 2.22, .14);
        break;
    case 4: a.offRoad = gate(t, .32, 2.53, .08); break;
    case 5:
        a.speed = 43;
        a.water = .96 * force;
        a.spray = .94 * force;
        frame.layers |= std::uint64_t{1} << static_cast<unsigned>(L::spray);
        break;
    case 6:
        a.carcass = .67 * ramp((t - .50) / .25);
        frame.layers |= std::uint64_t{1} << static_cast<unsigned>(L::carcass);
        break;
    case 7:
        a.brake = .56 * force;
        a.speed = 34 - 15 * clamp(t / 2.6);
        a.suspension = .70 * (bump(t, .55, .1) + bump(t, 2.3, .14));
        break;
    }
    if (scene > 2) return;
    frame.count = 1;
    auto& car = frame.motors[0];
    car.speed = a.speed;
    const double lateral = scene == 0 ? 1.47 * force : 0;
    for (unsigned i = 0; i < car.tyres.size(); ++i) {
        const bool front = i < 2, left = i % 2 == 0;
        const double longitudinal = scene == 2 && !front ? (left ? 1.68 : 1.45) * force
            : -a.brake * (front ? (left ? 1.39 : 1.04) : .78);
        const double load = (front ? 1280 + 550 * a.brake : 1660 - 550 * a.brake)
            * (1 + (left ? .29 : -.29) * lateral);
        const double side = lateral * (front ? .9 : 1.);
        car.tyres[i] = tyreSound(i, {a.speed, load, side, longitudinal, a.brake},
                                frame.microphone == Microphone::cockpit);
        frame.skid = std::max(frame.skid, clamp((std::max(side, std::abs(longitudinal)) - 1) * 1.7));
    }
}

void airflow(Ambience& a, int scene, double t) {
    a.speed = scene == 0 ? 65 * ramp(t / 3) : 65;
    if (scene == 1) a.crosswind = std::sin(tau * t / 3);
    if (scene == 3) a.aero = .94;
    if (scene >= 4 && scene <= 6) a.aero = .55;
    if (scene == 5) a.wake = gate(t, .15, 2.9, .70);
    if (scene == 6) {
        const double gust = std::pow(std::sin(pi * t / 3), 2);
        a.crosswind = gust * (14 * std::sin(6 * t) - 5 * std::sin(15 * t)) / 18;
        a.speed -= 39 * ramp(t - 2);
        a.wake = .40 * gust;
    }
    if (scene == 7) {
        a.speed = 26;
        a.wake = .85 * (bump(t, .48, .095) + bump(t, 1.13, .095) + bump(t, 1.76, .095) + bump(t, 2.32, .095));
    }
}

void crash(AudioFrame& frame, int scene, double t, double prior) {
    auto& a = frame.ambience;
    const double inside = frame.microphone == Microphone::cockpit ? .83 : 1;
    for (const auto& hit : hits[scene]) {
        if (prior < hit.time && t >= hit.time) {
            if (scene == 6) a.debris = std::max(a.debris, inside * clamp(hit.speed / 35));
            else frame.impact = std::max(frame.impact, hit.speed * inside);
            a.impactPan = hit.pan;
        }
    }
    if (scene == 2) {
        a.scrape = inside * gate(t, .44, 2.24, .09);
        a.impactPan = -.86;
    }
    if (scene == 4 || scene == 5 || scene == 7) {
        if (frame.impact > 0) a.debris = clamp(frame.impact / 24.);
        a.damage = .48 + .52 * gate(t, .44, 1.55, .12);
    }
}

void weather(Ambience& a, int scene, double t, double prior) {
    switch (scene) {
    case 0: a.rain = .09 + .12 * ramp(t / 3); break;
    case 1: a.rain = .21 + .79 * ramp(t / .75) - .48 * ramp((t - 2.25) / .75); break;
    case 2:
        a.speed = 57 * ramp(t / 2.5);
        a.rain = .52 * ramp((3 - t) / .38);
        a.water = .08 * ramp((t - 2.77) / .23);
        break;
    case 3:
        a.speed = 57 - 25 * ramp((t - 1) / 1.8);
        a.water = .08 + .55 * gate(t, 0, 3, 1.18);
        break;
    case 4:
        a.speed = 32;
        a.water = .08 + .90 * (gate(t, .60, .89, .11) + gate(t, 1.80, 2.09, .11));
        if ((prior < .64 && t >= .64) || (prior < 1.84 && t >= 1.84)) a.splash = .96;
        break;
    case 5:
        a.speed = 32 + 24 * ramp(t / 1.1) - 12 * ramp((t - 1.9) / 1.1);
        a.water = .08 + .88 * ramp(t / 1.5) - .65 * ramp((t - 1.75) / 1.25);
        if (prior < 1.25 && t >= 1.25) a.splash = .86;
        break;
    case 6:
        a.speed = 44;
        a.water = .31;
        a.spray = gate(t, .15, 2.85, .58) * .81;
        a.waterPan = 2 * ramp((t - .48) / 2.04) - 1;
        break;
    case 7:
        a.speed = 44;
        a.water = .31 * (1 - ramp(t / 2.84));
        break;
    }
    a.spray = clamp(a.spray + a.water);
}

void pits(Ambience& a, int scene, double t) {
    switch (scene) {
    case 0: a.lane = .88; a.speed = 19 * (1 - ramp(t / 3)); break;
    case 1: a.lane = .44; a.garage = .32; break;
    case 2: a.wheelGun = .94 * (gate(t, 0, .82, .07) + gate(t, 1.30, 2.18, .08)); a.service = .25; break;
    case 3: a.wheelGun = .91 * (gate(t, .22, 1.02, .07) + gate(t, 1.65, 2.70, .08)); a.service = .37; break;
    case 4: a.service = .80 * gate(t, 0, 2.9, .20); break;
    case 5: a.service = .31 + .62 * bump(t, 1.25, .70); a.garage = .29; break;
    case 6: a.lane = .66 + .32 * ramp(t); a.speed = 18 * ramp(t / 2.5); break;
    case 7: a.garage = .70 + .21 * std::sin(tau * t / 3); a.service = .31 * bump(t, 1.7, .58); break;
    }
}

void crowd(Ambience& a, int scene, double t) {
    a.crowd = .57;
    a.trackside = .22;
    a.cheers = .15;
    switch (scene) {
    case 0: a.crowd = .24; a.trackside = .73; a.crowdPan = -.43 + .13 * t; a.cheers = .04; break;
    case 1: a.cheers = .11 + .14 * t / 3; break;
    case 2: a.cheers = t < .56 ? .25 : .24 + .70 * std::exp(-.88 * (t - .56)); break;
    case 3:
    case 4: {
        const double middle = scene == 3 ? 1.36 : 1.12;
        a.crowdPan = (scene == 3 ? .88 : .54) * std::tanh(2.1 * (t - middle));
        a.cheers = .15 + (scene == 3 ? .54 : .77) * std::exp(-2.8 * std::pow(t - middle - .22, 2));
        break;
    }
    case 5: a.cheers = .46 + .12 * std::sin(2 * t); break;
    case 6: a.cheers = t < 1.04 ? .40 + .28 * t : 1 - .10 * (t - 1.04); break;
    case 7: a.rain = .50 + .50 * t / 3; a.trackside = .82; a.cheers = .07; a.crowd = .42; break;
    }
}

void tyres(Ambience& a, int scene, double t, double prior) {
    const double progress = clamp((t - .36) / 4.36);
    const bool active = scene == 5 ? t < 3.4 : t >= .36 && (scene >= 6 || t < 4.72);
    a.speed = std::array{12., 38 - 23 * progress, 5 + 29 * progress, 24., 26 - 15 * progress,
        31 * (1 - clamp(t / 2.6)) + 16 * clamp((t - 3.8) / 1.2), 48., 64.}[scene];
    if (!active) return;
    if (scene == 0) a.airLoss = .28 * (1 - .52 * progress);
    else if (scene == 1) a.airLoss = .91 * (1 - progress);
    if (scene >= 1) a.carcass = std::min(.98, .34 + .72 * progress);
    if (scene == 3) a.carcass *= .57 + .43 * std::sin(tau * 2 * progress);
    if (scene >= 4) a.rim = scene == 4 ? ramp((t - 1.25) / 2.2) : .72;
    if (scene >= 6 && prior < .36 && t >= .36) a.blowout = scene == 6 ? .83 : 1.;
    constexpr int corner[]{0, 1, 2, 3, 0, 3, 1, 2};
    a.tyrePan = corner[scene] % 2 ? .65 : -.65;
}

} // namespace

void SoundLab::rig(AudioFrame& frame, int chapter, double t, double prior, bool entered,
                   const std::shared_ptr<const RadioBank>& bank) {
    auto& a = frame.ambience;
    auto& source = frame.motors[0];
    const auto permit = [&](AudioLayer layer) {
        frame.layers |= std::uint64_t{1} << static_cast<unsigned>(layer);
    };
    const auto motor = [&](int index, double rpm, double gas, double gain, int gear) {
        frame.engineOn = true;
        frame.count = 1;
        source.profile = profile(index);
        source.rpm = rpm;
        source.speed = a.speed;
        source.gas = gas;
        source.gain = gain;
        source.gear = gear;
        source.identity = identity_;
    };
    constexpr int v12 = static_cast<int>(EngineFamily::v12);
    switch (tab_) {
    case T::engine:
    case T::count:
        break;
    case T::chassis: chassis(frame, chapter, t); break;
    case T::drivetrain: {
        constexpr double from[]{0, 26, 49, 37, 17, 9, 0, 0}, to[]{26, 49, 37, 17, 9, 13, -8.4, 0};
        a.speed = std::abs(std::lerp(from[chapter], to[chapter], t / 3));
        int gear = std::array{1, t < .24 ? 1 : t < 1.65 ? 2 : 3, 3,
            t < .55 ? 3 : t < 1.74 ? 2 : 1, 1, 1, t < .23 ? 0 : -1, 0}[chapter];
        double gas = std::array{ramp((t - .46) * 5), 1., 1 - ramp((t - .27) * 12), .47 * bump(t, .62, .085),
            .81 * bump(t, 1.48, .85), .92 * gate(t, .2, 1.93, .28), .85 * gate(t, .45, 1.86, .20),
            .82 * gate(t, .25, 2.77, .35)}[chapter];
        a.gearbox = gear == -1 ? .90 : gear != 0 ? clamp(a.speed / 42.) : 0.;
        a.clutch = chapter == 5 ? .87 : chapter == 0 ? .57 * gate(t, .40, 1.20, .22) : 0.;
        a.differential = chapter == 4 ? .84 * std::sin(pi * t / 3) : .11 * gas;
        const double rpm = gear == 0 ? 1800 + 8700 * gas : std::clamp(250 * a.speed + 1000 * gas + 2900 * a.clutch, 1800., 10500.);
        motor(v12, rpm, gas, .7, gear);
        break;
    }
    case T::airflow: airflow(a, chapter, t); break;
    case T::crash: crash(frame, chapter, t, prior); break;
    case T::weather: weather(a, chapter, t, prior); break;
    case T::pits:
        pits(a, chapter, t);
        if (chapter == 0 || chapter == 1 || chapter == 6) {
            permit(L::exhaust);
            frame.engineBus = L::lane;
            motor(engine_, geometry().idleRpm + 170 * a.speed, clamp(a.speed / 23), .44, 1);
        }
        break;
    case T::crowd:
        crowd(a, chapter, t);
        if (chapter == 2 || chapter == 3 || chapter == 4) {
            permit(L::exhaust);
            frame.engineBus = L::trackside;
            const double age = t - (chapter == 3 ? 1.36 : chapter == 4 ? 1.12 : .56);
            motor(v12, 7300 + 1400 * ramp(t / 2), .87, .57 * std::exp(-1.19 * age * age), 3);
            source.pan = std::tanh(1.50 * age);
            source.doppler = 1 - .13 * std::tanh(4 * age);
        }
        if (chapter == 7) permit(L::rain);
        break;
    case T::radio:
        if (entered || (!transmission_ && bank)) {
            using Role = RadioRole;
            constexpr struct { Role role; int number; std::string_view line; } calls[]{
                {Role::engineer, 0, "RADIO CHECK."}, {Role::driver, 7, "SEVEN. LOUD AND CLEAR."},
                {Role::driver, 8, "EIGHT. COPY."}, {Role::engineer, 8, "EIGHT, PUSH NOW."},
                {Role::driver, 7, "RAIN ON TRACK."}, {Role::engineer, 7, "SEVEN, BOX THIS LAP."},
                {Role::crew, 7, "TYRES READY."}, {Role::crew, 7, "GO, GO, GO."},
            };
            const auto& call = calls[chapter];
            if (bank) transmission_ = bank->prepare({call.role, call.number, std::string(call.line), 1, ++serial_, {}, {}});
        }
        frame.radio = transmission_;
        break;
    case T::acoustics: {
        permit(L::exhaust);
        permit(L::intake);
        permit(L::mechanics);
        const double pulse = t < 1.22 ? t : t - 1.22;
        const double gas = std::min(1., pulse * 6) * clamp((.68 - pulse) * 8);
        const double gain = std::min(1., pulse * 12) * clamp((.78 - pulse) * 12);
        const double rpm = 2400 + 6700 * std::pow(std::sin(pi * std::min(pulse / .9, 1.)), 2);
        motor(v12, rpm, gas, gain, 0);
        const double wall = 15 - 11 * std::pow(std::sin(pi * t / 3), 2);
        switch (chapter) {
        case 1: a.room.left = {wall, .51 * std::pow(1 - wall / 35, 1.5), -.90}; break;
        case 2: a.room.stand = {29, .26, -.79}; break;
        case 3: a.room = {{13, .14, -.85}, {9, .24, .80}, {31, .21, -.78}, {19, .33, .85}, {}, {}}; break;
        case 4: a.room = {{7.5, .36, -.90}, {9, .32, .90}, {}, {24, .31, -.65}, {}, {}}; break;
        case 5: a.room.roof = {4.8, .56 * std::min(clamp((t - .85) * 3), clamp((2.45 - t) * 3)), 0}; break;
        case 6: a.room = {{6, .39, -.90}, {7.5, .36, .90}, {}, {}, {5.5, .65, 0}, {}}; break;
        case 7: a.room.hill = {64, .26, .67}; break;
        }
        break;
    }
    case T::ignition: {
        const auto& g = engines_[chapter];
        const double catchTime = .91 + .017 * g.cylinders + .055 * (g.litres - 2);
        const double coastTime = .71 + .018 * g.cylinders + .06 * (g.litres - 2);
        const double fire = std::max(0., t - catchTime);
        const double starter = std::max(0., t - .36);
        const double cranking = (320 - 7 * g.cylinders) * (1 - std::exp(-22 * starter));
        const double flare = g.idleRpm * (1 + .68 * std::exp(-3.6 * std::max(0., fire - .31)));
        const double revs = t < 3.48 ? std::lerp(cranking, flare, ramp(fire / .34))
            : g.idleRpm * std::pow(clamp(1 - (t - 3.48) / coastTime), 1.65);
        a.electrics = t < 3.48 ? .32 + .62 * std::exp(-t * 14) : .44 * std::exp(-(t - 3.48) * 17);
        a.starter = gate(t, .36, catchTime + .40, .072);
        a.firing = gate(t, catchTime, catchTime + .37, .065);
        a.rundown = t >= 3.48 ? clamp(1 - (t - 3.48) / coastTime) : 0;
        permit(L::exhaust);
        permit(L::mechanics);
        frame.engineBus = t < 3.48 ? L::firing : L::rundown;
        motor(chapter, revs, .11, t < 3.48 ? ramp(fire / .37) * .54 : .32 * a.rundown, 0);
        break;
    }
    case T::failures: {
        const double wear = clamp((t - .16) / 3.64) * clamp((4.25 - t) / .075);
        const double gas = .69 - .24 * std::cos(tau * t / 1.9);
        const double rpm = chapter == 7 ? (t < 3.8 ? 3600 + 4600 * wear : 0) : 2600 + 3600 * gas;
        a.speed = rpm / 147;
        if (failureReference_) {
            permit(L::exhaust);
            permit(L::intake);
        } else {
            if (chapter < 2 || chapter == 7) a.internals = wear * (chapter == 1 ? .73 : 1.);
            if (chapter == 2 || chapter == 3 || chapter == 7) a.leaks = chapter == 7 ? std::pow(wear, 4) : wear;
            if (chapter >= 4 && chapter <= 6) a.runningGear = wear * (chapter == 4 ? .92 : chapter == 5 ? .65 : .84);
            if (chapter == 7 && prior < 3.8 && t >= 3.8) a.breakdown = .99;
        }
        motor(v12, rpm, gas, .69, chapter == 4 ? 1 : 2);
        break;
    }
    case T::tyres: tyres(a, chapter, t, prior); break;
    }
}

} // namespace df
