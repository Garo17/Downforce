#include "wheels.hpp"
#include "structure.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <numeric>

namespace df {
namespace {

constexpr double gravity = 9.81;
constexpr double nominalMass = 600.0;
constexpr double halfTrack = wheelLateral[1];
constexpr double wheelbase = wheelLongitudinal[0] - wheelLongitudinal[2];
constexpr double frontShare = -wheelLongitudinal[2] / wheelbase;
constexpr double tau = 2 * std::numbers::pi;
constexpr double radians = std::numbers::pi / 180;
constexpr double atmosphere = 14.7;
constexpr double kelvin = 273.15;
constexpr std::array targetHotPressure{24.0, 24.0, 23.0, 23.0};

constexpr double saturate(double value)
{
    return std::clamp(value, 0.0, 1.0);
}

constexpr double symmetric(double value, double bound)
{
    return std::clamp(value, -bound, bound);
}

constexpr double square(double value)
{
    return value * value;
}

constexpr double positive(double value)
{
    return std::max(0.0, value);
}

template <std::size_t Size>
double mean(const std::array<double, Size>& values)
{
    return std::accumulate(values.begin(), values.end(), 0.0) / static_cast<double>(Size);
}

double phase(double value)
{
    const double wrapped = std::fmod(value, tau);
    return wrapped < 0 ? wrapped + tau : wrapped;
}

double springForce(const AxleSuspension& axle, double travel, double velocity)
{
    const double damping = velocity >= 0 ? axle.bump : axle.rebound;
    return 1000 * axle.spring * travel + damping * symmetric(velocity, 0.85);
}

double bumpStop(double clearance)
{
    return 120000 * positive(0.004 - clearance) + 180000 * positive(-clearance);
}

void suspensionReadings(const WheelSuspension& setup, SuspensionMotion& motion)
{
    motion.frontHeight = setup.front.height - 1000 * (motion.front + motion.settle);
    motion.rearHeight = setup.rear.height - 1000 * (motion.rear + motion.settle);
    motion.pitch = (motion.frontHeight - motion.rearHeight) / (1000 * wheelbase);
    motion.rollAngle = motion.roll / halfTrack;
    const double frontRoll = motion.roll + (1 - frontShare) * motion.twist * halfTrack;
    const double rearRoll = motion.roll - frontShare * motion.twist * halfTrack;
    const std::array travel{motion.front + frontRoll, motion.front - frontRoll,
                            motion.rear + rearRoll, motion.rear - rearRoll};
    motion.bottomed = false;
    for (std::size_t wheel = 0; wheel < travel.size(); ++wheel) {
        const double height = wheel < 2 ? setup.front.height : setup.rear.height;
        motion.travel[wheel] = 1000 * (travel[wheel] + motion.bump[wheel]);
        motion.clearance[wheel] = positive(height - 1000 * motion.settle - motion.travel[wheel]);
        motion.bottomed |= motion.clearance[wheel] == 0;
    }
}

std::array<double, 4> suspensionLoads(const WheelSuspension& setup, WheelState& state,
                                       const WheelInput& in)
{
    auto& motion = state.suspension;
    motion.settle = in.slidingSkirts1981 ? 0.034 * std::min(1.0, square(in.u) / 1225) : 0;
    const double hf = setup.front.height * 0.001 - motion.settle;
    const double hr = setup.rear.height * 0.001 - motion.settle;
    const double massG = in.mass * gravity;
    const double cg = setup.cgHeight + (hf + hr) * 0.5 - 0.053;
    const double transfer = massG * state.longitudinalG * cg / wheelbase;
    const double fore = in.floorLoad * frontShare - transfer + (in.u > 0 ? in.aeroLoad[0] : 0);
    const double aft = in.floorLoad * (1 - frontShare) + transfer + (in.u > 0 ? in.aeroLoad[1] : 0);
    const double turn = massG * state.lateralG * cg / halfTrack;
    const double frontMass = in.mass * frontShare;
    const double rearMass = in.mass * (1 - frontShare);
    std::array<double, 4> bumpSpeed{};
    for (std::size_t wheel = 0; wheel < bumpSpeed.size(); ++wheel) {
        const double bump = symmetric(in.road[wheel].bump, 0.1);
        bumpSpeed[wheel] = (bump - motion.bump[wheel]) / in.dt;
        motion.bump[wheel] = bump;
    }
    const std::array rest{hf, hf, hr, hr};
    std::array<double, 4> forces{}, gaps{};
    // Semi-implicit integration keeps the effective roll and bump stops stable
    // even with the stiffest supported springs and bars.
    const auto substeps = std::max(1, static_cast<int>(std::ceil(in.dt * 240)));
    const double h = in.dt / substeps;
    const double previousTorque = in.flex ? in.flex->torque : 0;
    for (int step = 0; step < substeps; ++step) {
        const double twist = in.flex ? in.flex->angle * halfTrack : 0;
        const double twistSpeed = in.flex ? in.flex->velocity * halfTrack : 0;
        const double frontRoll = motion.roll + (1 - frontShare) * twist;
        const double rearRoll = motion.roll - frontShare * twist;
        const double frontRollSpeed = motion.rollSpeed + (1 - frontShare) * twistSpeed;
        const double rearRollSpeed = motion.rollSpeed - frontShare * twistSpeed;
        const std::array travel{motion.front + frontRoll + motion.bump[0],
                                motion.front - frontRoll + motion.bump[1],
                                motion.rear + rearRoll + motion.bump[2],
                                motion.rear - rearRoll + motion.bump[3]};
        const std::array velocity{motion.frontSpeed + frontRollSpeed + bumpSpeed[0],
                                  motion.frontSpeed - frontRollSpeed + bumpSpeed[1],
                                  motion.rearSpeed + rearRollSpeed + bumpSpeed[2],
                                  motion.rearSpeed - rearRollSpeed + bumpSpeed[3]};
        const double barFront = setup.front.bar * 1000 * (travel[0] - travel[1]);
        const double barRear = setup.rear.bar * 1000 * (travel[2] - travel[3]);
        const std::array bar{barFront, -barFront, barRear, -barRear};
        for (std::size_t i = 0; i < forces.size(); ++i) {
            gaps[i] = rest[i] - travel[i];
            const auto& axle = i < 2 ? setup.front : setup.rear;
            forces[i] = springForce(axle, travel[i], velocity[i]) + bar[i] + bumpStop(gaps[i]);
        }
        if (in.flex) {
            const double torque = halfTrack * (frontShare * (forces[2] - forces[3])
                                - (1 - frontShare) * (forces[0] - forces[1]));
            in.flex->integrate(h, torque);
        }
        motion.frontSpeed = symmetric(motion.frontSpeed + h * (fore - forces[0] - forces[1]) / frontMass, 4);
        motion.rearSpeed = symmetric(motion.rearSpeed + h * (aft - forces[2] - forces[3]) / rearMass, 4);
        motion.rollSpeed = symmetric(motion.rollSpeed
            + h * (turn - forces[0] + forces[1] - forces[2] + forces[3]) / (0.5 * in.mass), 4);
        motion.front = symmetric(motion.front + h * motion.frontSpeed, 0.12);
        motion.rear = symmetric(motion.rear + h * motion.rearSpeed, 0.12);
        motion.roll = symmetric(motion.roll + h * motion.rollSpeed, 0.08);
    }
    if (in.flex)
        in.flex->observe(in.dt, state.longitudinalG, state.lateralG, fore + aft, previousTorque);
    motion.twist = in.flex ? in.flex->angle : 0;
    suspensionReadings(setup, motion);
    std::array<double, 4> loads{};
    for (std::size_t i = 0; i < loads.size(); ++i) {
        const double preload = (i < 2 ? frontMass : rearMass) * 4.905;
        // The chassis takes some of the reaction when a corner bottoms out.
        loads[i] = std::clamp(preload + forces[i] - 220000 * positive(-gaps[i]), 0.0, 4 * preload);
    }
    return loads;
}

struct BrakeCompound {
    double cold, hot, coldLoss, capacity, discLife, padLife;
};

constexpr std::array brakeCompounds{
    BrakeCompound{90, 555, 0.10, 310, 17, 12},
    BrakeCompound{125, 630, 0.14, 285, 21, 15},
    BrakeCompound{300, 900, 0.32, 203, 27, 21},
};

const BrakeCompound& brakeCompound(BrakeMaterial material)
{
    return brakeCompounds[static_cast<std::size_t>(material)];
}

double frontBrakeShare(const WheelBrakeSetup& brakes)
{
    return brakes.mode == BrakeMode::assembly ? brakes.bias / 200.0 : 0.30;
}

double rearBrakeShare(const WheelBrakeSetup& brakes)
{
    return brakes.mode == BrakeMode::assembly ? (100 - brakes.bias) / 200.0 : 0.20;
}

double discGlow(double temperature)
{
    return saturate((temperature - 510) / 405);
}

double lockAmount(const WheelContact& wheel, double pressure, bool standalone)
{
    if (pressure <= 0.02 || std::abs(wheel.speed) <= 10 || wheel.load <= 0
        || wheel.surface == DrivingSurface::runoff || wheel.flat)
        return 0;
    const double braking = wheel.speed >= 0 ? -wheel.longitudinalDemand : wheel.longitudinalDemand;
    const double threshold = standalone ? 1.45 : 1.135;
    return saturate((braking - threshold) / 0.5);
}

double pressureShape(double delta)
{
    if (delta < -0.25) return std::max(-1.45, (delta + 0.25) / 1.75);
    if (delta > 0.25) return std::min(1.45, (delta - 0.25) / 1.75);
    return 0.0;
}

void pressureProfile(WheelTyreState& tyre, std::size_t corner)
{
    const double rise = 0.065 * (tyre.air - 20) + 0.055 * (tyre.carcass - 40);
    tyre.targetPressure = std::min(targetHotPressure[corner], standardTyrePressure[corner] + positive(rise));
    const double delta = tyre.pressure > 0 ? tyre.pressure - tyre.targetPressure : 0;
    const double shape = tyre.shape = pressureShape(delta);
    tyre.abrasion = 1 - (shape < 0 ? 0.065 : 0.055) * shape;
    const double collapse = saturate((-delta - 2.5) / 6);
    tyre.pressureGrip = -0.009 * shape - 0.14 * collapse;
    tyre.rolling = -0.0015 * shape + 0.012 * collapse;
}

double pressureMinimum(const WheelTyreState& tyre, std::size_t corner)
{
    return standardTyrePressure[corner] - 3.5 + std::clamp(0.1 * (tyre.air - 20), 0.0, 5.5);
}

double meanWear(const WheelState& state)
{
    double used = 0;
    for (const auto& tyre : state.tyres)
        for (const auto& tread : tyre.tread)
            used += tread.wear;
    return used / 12;
}

double meanTreadTemperature(const WheelState& state)
{
    double temperature = 0;
    for (const auto& tyre : state.tyres)
        for (const auto& tread : tyre.tread)
            temperature += tread.temperature;
    return temperature / 12;
}

void sampleFilm(const WheelTyreSetup& setup, WheelState& state, const WheelInput& in)
{
    const bool wet = setup.compound == TyreCompound::wet;
    const double wear = meanWear(state);
    double shape = 0;
    for (const auto& tyre : state.tyres) shape += tyre.shape;
    double threshold = wet ? 43 - 12 * wear : 26 - 2 * wear;
    threshold *= 1 + 0.01 * shape;
    if (wet) threshold *= setup.evacuation;
    const double speedFactor = in.inPitLane ? 0 : square(in.u / threshold);
    state.aquaplaning = false;
    state.needsWaterSample = false;
    for (std::size_t i = 0; i < state.tyres.size(); ++i) {
        state.film[i] = saturate(in.road[i].water);
        const double lift = state.film[i] * speedFactor;
        state.aquaplaning |= lift >= 1;
        state.tyres[i].lift = std::min(0.16, 0.18 * positive(lift - 0.75));
    }
}

void updateTyreGrip(const WheelTyreSetup& setup, WheelState& state, const WheelInput& in)
{
    constexpr std::array baseGrip{0.987, 1.02, 1.046, 0.909};
    const bool wet = setup.compound == TyreCompound::wet;
    const auto [low,high]=treadWindow(setup.compound);
    const double waterLoss = wet ? 0.068 : 0.45;
    double base = baseGrip[static_cast<std::size_t>(setup.compound)] + (wet ? setup.wetGrip : setup.dryGrip);
    if (state.heatCycles > 0) {
        base -= std::min(0.045, 0.0025 * state.heatCycles);
        if (state.heatCycles == 1 && state.tyreAge <= 3.5)
            base += std::min(0.006, 0.0003 * positive(low - meanTreadTemperature(state)));
    }
    base -= 0.0005 * in.fuel;
    for (std::size_t i = 0; i < state.tyres.size(); ++i) {
        auto& tyre = state.tyres[i];
        double loss = 0;
        double damage = 0.065 * tyre.spot;
        for (const auto& tread : tyre.tread) {
            loss += 0.05 * tread.wear + 0.65 * positive(tread.wear - 0.8)
                  + 0.0012 * positive(low - tread.temperature) + 0.002 * positive(tread.temperature - high);
            damage += 0.025 * square(tread.grain) + 0.035 * tread.blister;
        }
        const double film = state.film[i];
        tyre.grip = std::max({0.76 - 0.36 * film, 0.48 - 0.12 * tyre.lift,
                             base - waterLoss * film - tyre.lift + tyre.pressureGrip - loss / 3 - damage});
    }
}

struct TreadConditions {
    double movement, target, contact, rate, water, loadScale;
};

double advanceTread(WheelTyreState& tyre, const WheelContact& wheel, const WheelInput& in,
                  const TreadConditions& conditions, std::size_t corner,
                  double film, double roughness, double differentialScrub, double appliedBrake)
{
    const auto [movement, target, contact, rate, water, loadScale] = conditions;
    const bool front = corner < 2;
    const double shape = tyre.shape;
    const double middle = shape * 0.26;
    const double shoulder = 1 - middle * 0.5;
    double heat = 0;
    double duty = 1;
    double bias = 0;
    double patch = contact;
    if (!in.inPitLane) {
        const double load = wheel.load * loadScale;
        patch *= std::min(1.0, load * 2);
        const double lateral = symmetric(wheel.lateralDemand, 1);
        const double longitudinal = std::min(1.5, std::abs(wheel.longitudinalDemand));
        const double effort = 0.22 * std::abs(lateral) + 0.27 * longitudinal + 0.07 * appliedBrake;
        duty = std::min(1.0, load * 2) * (0.61 + 0.29 * load + effort);
        heat = 23 * (load - 1) + 54 * effort - 5;
        if (!front && differentialScrub != 0) {
            const double extra = differentialScrub * patch;
            duty *= 1 + extra;
            heat += 30 * extra;
        }
        if (wheel.surface == DrivingSurface::runoff)
            duty *= 1.35;
        else if (wheel.flat)
            duty *= 1.6;
        bias = (corner % 2 == 0 ? -0.21 : 0.21) * lateral;
    }
    if (wheel.camber != 0 || wheel.toe != 0) {
        const double camber = wheel.camber / radians;
        const double toe = wheel.toe / radians;
        const double extra = std::min(0.75, 0.010 * square(camber) + 0.55 * square(toe)) * contact;
        duty *= 1 + extra;
        heat += 20 * extra;
        bias = symmetric(bias - 0.105 * camber, 0.58);
    }
    heat += 0.08 * (tyre.carcass - target) - (shape < 0 ? 7 : 6) * shape;
    duty *= tyre.abrasion * roughness;
    double localTarget = target + (water - film) * (12 + 21 * movement);
    double floor = 20;
    if (in.useLocalClimate) {
        const double airDelta = in.ambient - (20 - 5 * water);
        const double reference = 30 - 12 * water;
        const double road = in.road[corner].roadTemperature;
        const double transfer = patch * (1 - 0.30 * in.road[corner].pickup);
        heat += 0.23 * (road - reference) * transfer + 0.15 * airDelta;
        localTarget += (1 - movement) * (0.62 * in.ambient + 0.38 * road - reference);
        floor = std::min(20.0, in.ambient);
    }
    const double inside = tyre.tread[0].temperature;
    const double centre = tyre.tread[1].temperature;
    const double outside = tyre.tread[2].temperature;
    const std::array share{shoulder + bias, 1 + middle, shoulder - bias};
    const std::array flow{centre - inside, inside + outside - 2 * centre, centre - outside};
    double work=0;
    for (std::size_t strip = 0; strip < tyre.tread.size(); ++strip) {
        auto& tread = tyre.tread[strip];
        const double local = localTarget + movement * (heat + 47 * (share[strip] - 1));
        const double equilibrium = std::clamp(local, floor, 220.0);
        tread.temperature += (equilibrium - tread.temperature + 0.32 * flow[strip]) * (in.dt / 11);
        double abrasion = duty * share[strip] * (1 + 0.19 * square(tread.grain) + 0.16 * tread.blister + 0.4 * tyre.spot);
        if (tread.temperature > 95)
            abrasion *= 1 + 0.018 * (tread.temperature - 95);
        tread.wear = std::min(1.0, tread.wear + rate * abrasion);
        work+=abrasion;
    }
    return work;
}

void advanceRubber(WheelTyreState& tyre, const WheelContact& wheel, const WheelInput& in,
                   bool wet, double appliedBrake, double laps, double contact)
{
    if (in.inPitLane || laps <= 0 || wheel.flat || wheel.load <= 0) {
        tyre.sustainedLock = 0;
        return;
    }
    const double speed = std::abs(wheel.speed);
    const double work = std::min(1.4, wheel.load / 1500) * std::min(1.0, speed / 15) * contact;
    const double braking = wheel.speed >= 0 ? -wheel.longitudinalDemand : wheel.longitudinalDemand;
    if (appliedBrake > 0.02 && braking > 1.135 && speed > 10 && wheel.surface != DrivingSurface::runoff) {
        tyre.sustainedLock = std::min(1.0, tyre.sustainedLock + in.dt);
        if (tyre.sustainedLock > 0.23) {
            const double gouge = std::min(1.0, (braking - 1) * 2.5) * speed * work;
            tyre.spot = std::min(1.0, tyre.spot + in.dt * 0.035 * gouge);
        }
    } else {
        tyre.sustainedLock = 0;
    }

    const double cold = wet ? 57 : 82;
    const double hot = wet ? 98 : 122;
    const double shear = std::min(1.5, std::abs(wheel.lateralDemand) + 0.85 * std::abs(wheel.longitudinalDemand));
    double fatigue = 0;
    for (auto& tread : tyre.tread) {
        const double temperature = tread.temperature;
        if (temperature < cold && shear > 0.55) {
            const double growth = std::min(1.0, (cold - temperature) / 24) * (shear - 0.55);
            tread.grain = std::min(1.0, tread.grain + in.dt * work * 0.065 * growth);
        } else if (tread.grain > 0 && temperature >= cold && temperature <= hot && shear < 0.90) {
            tread.grain = positive(tread.grain - in.dt * work * (0.90 - shear) * 0.037);
        }
        if (temperature > hot) {
            const double excess = std::min(2.0, (temperature - hot) / 15);
            tread.blister = std::min(1.0, tread.blister + in.dt * work * 0.006 * excess);
        }
        if (tread.wear > 0.85 || tread.blister > 0.35) {
            const double bald = positive((tread.wear - 0.85) / 0.15);
            const double split = positive(tread.blister - 0.35);
            fatigue = std::max(fatigue, 0.32 * square(bald) + 0.45 * split);
        }
    }
    fatigue += 0.49 * positive(tyre.spot - 0.25);
    if (std::abs(wheel.bump) > 0.025)
        fatigue += std::min(3.0, (std::abs(wheel.bump) - 0.025) * 40) * (1 + fatigue);
    if (fatigue > 0)
        tyre.risk = std::min(1.0, tyre.risk + laps * work * fatigue);
}

void advancePressure(WheelTyreState& tyre, const WheelContact& wheel, const WheelInput& in,
                     std::size_t corner, double movement, double water, double appliedBrake,
                     std::optional<double> rim)
{
    const double ambient = in.useLocalClimate ? in.ambient : 20 - 5 * water;
    double load = 1;
    double brake = 0;
    if (!in.inPitLane) {
        load = std::min(1.8, wheel.load / 1500);
        brake = appliedBrake * std::min(1.25, std::abs(wheel.speed) / 40) * (corner < 2 ? 22 : 15);
    }
    if (rim)
        brake = 0.085 * positive(*rim - ambient);
    double road = in.useLocalClimate ? in.road[corner].roadTemperature : 30 - 12 * water;
    if (in.useLocalClimate && load < 0.5)
        road = ambient + (road - ambient) * positive(load * 2);
    const double surface = (tyre.tread[0].temperature + tyre.tread[1].temperature + tyre.tread[2].temperature) / 3;
    const double flex = movement * load * (10 - 3 * tyre.shape);
    const double target = 0.81 * surface + 0.08 * road + 0.11 * ambient + flex + brake - 5 * water;
    tyre.carcass += (std::min(250.0, target) - tyre.carcass) * (in.dt / 29);
    const double airTarget = 0.86 * tyre.carcass + 0.14 * ambient + 0.22 * brake;
    const double old = tyre.air;
    tyre.air += (airTarget - old) * (in.dt / 17);
    double pressure = tyre.pressure;
    if (pressure == 0) return;

    // Heat acts on the remaining charge after any prior leak.
    pressure += (pressure + atmosphere) * (tyre.air - old) / (old + kelvin);
    if (in.tyreFailures) {
        if (pressure >= 30 || pressure < 20) {
            const double excess = std::max(pressure - 30, pressureMinimum(tyre, corner) - pressure);
            if (excess > 0) {
                const double damage = in.dt * movement * load * std::min(0.05, 0.011 * excess);
                tyre.risk = std::min(1.0, tyre.risk + damage);
            }
        }
        if (tyre.risk >= 0.65)
            tyre.leak = std::max(tyre.leak, 0.1 + 0.65 * (tyre.risk - 0.65));
        if (tyre.leak > 0) {
            pressure = std::max(1.0, pressure - tyre.leak * in.dt);
            if (pressure <= 12) tyre.risk = 1;
        }
    }
    tyre.pressure = pressure;
    pressureProfile(tyre, corner);
}

void advanceStandaloneTyre(WheelTyreState& tyre, const WheelContact& contact, double brake,
                           std::size_t corner, double dt, double metres)
{
    if (contact.flat || contact.load <= 0 || metres <= 0) {
        tyre.sustainedLock = 0;
        return;
    }
    const double load = std::min(1.65, contact.load / (corner < 2 ? 1450 : 1850));
    const double lateral = symmetric(contact.lateralDemand, 1);
    const double work = 0.54 + 0.52 * std::abs(lateral) + 0.32 * std::min(1.5, std::abs(contact.longitudinalDemand));
    const double depth = metres * load * work / 14500;
    const double bias = (corner % 2 == 0 ? -0.38 : 0.38) * lateral;
    const std::array share{1.05 + bias, 0.94, 1.01 - bias};
    for (std::size_t strip = 0; strip < share.size(); ++strip) {
        auto& wear = tyre.tread[strip].wear;
        wear = std::min(1.0, wear + depth * share[strip]);
    }
    const double braking = contact.speed >= 0 ? -contact.longitudinalDemand : contact.longitudinalDemand;
    if (brake > 0.02 && braking > 1.45 && std::abs(contact.speed) > 10 && contact.surface != DrivingSurface::runoff) {
        tyre.sustainedLock += dt;
        if (tyre.sustainedLock > 0.32) {
            const double gouge = std::min(1.0, braking - 1.35) * load;
            tyre.spot = std::min(1.0, tyre.spot + metres * 0.012 * gouge);
        }
    } else {
        tyre.sustainedLock = 0;
    }
}

} // namespace

WheelSystem::WheelSystem(WheelSetup fitted) : setup(fitted)
{
    reset();
}

void WheelSystem::fitTyres(const WheelTyreSetup& tyres)
{
    setup.tyres = tyres;
    state.tyres = {};
    state.tyreAge = state.tyreDistance = 0;
    state.tyreStress=0;
    state.heatCycles = 0;
    state.heated = false;
    state.aquaplaning = false;
    state.needsWaterSample = true;
    for (std::size_t i = 0; i < state.tyres.size(); ++i) {
        auto& tyre = state.tyres[i];
        tyre.cold = tyre.pressure = tyres.coldPressure[i];
        pressureProfile(tyre, i);
        state.tyreStress+=.25*tyre.abrasion;
    }
}

void WheelSystem::primeTyres(double fuel,double standingWater)
{
    if (setup.tyres.mode!=TyreMode::stint) return;
    WheelInput in{};
    in.fuel=fuel;
    for (auto& road:in.road) road.water=standingWater;
    sampleFilm(setup.tyres,state,in);
    updateTyreGrip(setup.tyres,state,in);
    state.needsWaterSample=true;
}

void WheelSystem::warmTyres(const WheelInput& in,int style)
{
    if (state.needsWaterSample || state.tyreTicks%12==0 || in.inPitLane) sampleFilm(setup.tyres,state,in);
    WheelForces forces;
    if (in.inPitLane) advanceBrakes(in,forces);
    else for (auto& contact:forces.contacts) contact.load=in.mass*9.81/4;
    advanceTyres(in,forces,in.u,0,style);
    updateTyreGrip(setup.tyres,state,in);
}

double WheelSystem::life() const
{
    const auto& tyre=setup.tyres;
    const double water=mean(state.film);
    const bool wet=tyre.compound==TyreCompound::wet;
    const double factor=wet ? (1+2.2*square(positive(1-water/.45)))*tyre.wetWear
                            : (1-.2*water)*tyre.dryWear;
    constexpr std::array paceWear{.84,1.,1.19};
    constexpr std::array nominalLife{25,20,10,22};
    const double rate=paceWear.at(state.tyrePace)*state.tyreStress*factor;
    const auto avg=meanWear(state);
    double peak=0;
    for (const auto& t:state.tyres) for (const auto& s:t.tread) peak=std::max(peak,s.wear);
    return (1-peak)*nominalLife.at(std::size_t(tyre.compound)) /
        std::max(1e-9,(avg>0 ? peak/avg : 1.)*rate);
}

void WheelSystem::replaceBrakes(double ambient)
{
    for (auto& wheel : state.brakes) {
        const double rim = wheel.rim;
        wheel = {};
        wheel.temperature = setup.brakes.mode == BrakeMode::assembly ? ambient : 20;
        wheel.rim = rim;
    }
    refreshBrakes();
}

void WheelSystem::reset(double ambient)
{
    state = {};
    suspensionReadings(setup.suspension, state.suspension);
    state.pitch = setup.suspension.active ? state.suspension.pitch : 0;
    fitTyres(setup.tyres);
    for (auto& wheel : state.brakes) wheel.rim = ambient;
    replaceBrakes(ambient);
}

void WheelSystem::puncture(std::size_t corner)
{
    auto& tyre = state.tyres.at(corner);
    tyre.punctured = true;
    tyre.pressure = tyre.leak = 0;
    tyre.risk = 1;
    pressureProfile(tyre, corner);
}

void WheelSystem::refreshBrakes()
{
    const auto& spec = brakeCompound(setup.brakes.material);
    const bool assembly = setup.brakes.mode == BrakeMode::assembly;
    double worst = 0;
    double loss = 0;
    double hottest = 0;
    state.brakeFailed = false;
    for (std::size_t i = 0; i < state.brakes.size(); ++i) {
        auto& wheel = state.brakes[i];
        wheel.glow = discGlow(wheel.temperature);
        if (!assembly) continue;
        wheel.fade = std::clamp((wheel.temperature - spec.hot) / 310, 0.0, 0.79);
        const double cold = spec.coldLoss * positive(1 - wheel.temperature / spec.cold);
        const double wear = std::max(wheel.padWear, wheel.discWear);
        const double thin = positive(wear - 0.72);
        const double torque = (1 - cold - wheel.fade) * (1 - 1.4 * thin) * (1 - 0.44 * wheel.crack);
        wheel.efficiency = torque;
        loss += (1 - torque) * (i < 2 ? frontBrakeShare(setup.brakes) : rearBrakeShare(setup.brakes));
        hottest = std::max(hottest, wheel.temperature);
        worst = std::max(worst, wheel.fade);
        state.brakeFailed |= std::max(wear, wheel.crack) >= 1;
    }
    if (state.brakeFailed) {
        for (auto& wheel : state.brakes) wheel.efficiency = 0;
    }
    const double linePressure = setup.brakes.pressure / 100.0;
    const double peak = linePressure * std::max(frontBrakeShare(setup.brakes) / 0.30,
                                               rearBrakeShare(setup.brakes) / 0.20);
    const double margin = std::max(1 - linePressure, 0.5 * (peak - 1));
    state.brakeCompensation = assembly ? 1 + std::min({0.22, 0.52 * loss, worst * 0.4}) : 1;
    state.brakeMargin = assembly ? std::min(1.0, loss + 0.3 * worst + margin) : 0;
    state.brakeCoast = assembly ? saturate((hottest - spec.hot + 65) / 150) : 0;
}

void WheelSystem::advanceBrakes(const WheelInput& in, const WheelForces& forces)
{
    if (setup.brakes.mode == BrakeMode::fixed) return;
    const double speed = in.inPitLane ? 0 : std::abs(in.u);
    if (setup.brakes.mode == BrakeMode::standalone) {
        const double cooling = 26 + 0.82 * speed;
        for (std::size_t i = 0; i < state.brakes.size(); ++i) {
            auto& wheel = state.brakes[i];
            const double power = in.inPitLane ? 0 : forces.contacts[i].brakePower;
            const double net = power - cooling * (wheel.temperature - 20);
            wheel.temperature = std::min(1500.0, wheel.temperature + in.dt * net / (i < 2 ? 360.0 : 320.0));
            wheel.glow = discGlow(wheel.temperature);
        }
        return;
    }
    const auto& spec = brakeCompound(setup.brakes.material);
    double water = in.brakeWater;
    if (water < 0) {
        water = 0;
        for (const auto& road : in.road) water += 0.25 * (road.water + 0.55 * road.rain);
    }
    water = saturate(water);
    const double spray = water * (12 + 0.35 * speed);
    const double front = 2 + 0.21 * speed * ((setup.brakes.frontDuct + 1) / 4.0) + spray;
    const double rear = 2 + 0.21 * speed * ((setup.brakes.rearDuct + 1) / 4.0) + spray;
    const double rimAir = 9 + 0.55 * speed + 26 * water;
    const double ambientRadiation = square(square(in.ambient + 273));
    for (std::size_t i = 0; i < state.brakes.size(); ++i) {
        auto& wheel = state.brakes[i];
        const double power = in.inPitLane ? 0 : forces.contacts[i].brakePower;
        const double temperature = wheel.temperature;
        const double conduction = 3 * (temperature - wheel.rim);
        const double radiated = 1.3e-9 * (square(square(temperature + 273)) - ambientRadiation);
        const double net = power - (i < 2 ? front : rear) * (temperature - in.ambient) - conduction - radiated;
        wheel.temperature = std::min(1500.0, temperature + in.dt * net / spec.capacity);
        wheel.rim = std::min(450.0, wheel.rim + in.dt * (conduction - rimAir * (wheel.rim - in.ambient)) / 1500);
        if (power > 0) {
            const double energy = in.dt * power * in.brakeWear * 1e-6;
            const double excess = square(positive((temperature - spec.hot) / 130));
            const double cap = in.brakeFailures ? 1 : 0.99;
            wheel.discWear = std::min(cap, wheel.discWear + energy * (1 + 4 * excess) / spec.discLife);
            wheel.padWear = std::min(cap, wheel.padWear + energy * (1 + 6 * excess) / spec.padLife);
        }
        const double critical = spec.hot + 140;
        if (in.brakeFailures && temperature > critical) {
            const double stress = square((temperature - critical) / 160);
            wheel.crack = std::min(1.0, wheel.crack + in.dt * stress * (0.09 + 0.14 * water));
        }
    }
    refreshBrakes();
}

PreparedWheels WheelSystem::prepare(const WheelInput& in)
{
    PreparedWheels prepared;
    if (in.dt <= 0 || in.mass <= 0) return prepared;

    const WheelSuspension factory;
    const auto& platform = setup.suspension.active ? setup.suspension : factory;
    const bool hasPlatform = setup.suspension.active || in.flex;
    const auto& tyres = setup.tyres;
    const bool stint = tyres.mode == TyreMode::stint;
    double meanGrip = 1;
    if (stint) {
        if (state.needsWaterSample || state.tyreTicks % 12 == 0 || in.inPitLane)
            sampleFilm(tyres, state, in);
        updateTyreGrip(tyres, state, in);
        meanGrip = 0;
        for (const auto& tyre : state.tyres) meanGrip += 0.25 * tyre.grip;
    }
    for (std::size_t i = 0; i < in.corner.size(); ++i) {
        if (in.corner[i].punctured && !state.tyres[i].punctured)
            puncture(i);
    }
    std::array<double, 4> loads{};
    if (hasPlatform)
        loads = suspensionLoads(platform, state, in);
    const double massG = in.mass * gravity;
    const double front = std::clamp((-wheelLongitudinal[2] - in.cgHeight * state.longitudinalG)
                                    / wheelbase, 0.22, 0.67);
    const double left = std::clamp(0.5 + in.cgHeight * state.lateralG / (2 * halfTrack), 0.15, 0.85);
    const auto steer = in.frontAngles.value_or(std::array{in.steer, in.steer});
    const bool alignment = setup.suspension.active && platform.geometry.has_value();
    const auto angles = platform.geometry.value_or(WheelGeometry{});
    const auto& motion = state.suspension;
    const double tilt = motion.rollAngle + (1 - frontShare) * motion.twist
                      - std::asin(std::sin(angles.caster * radians * 0.01) * std::sin(in.steer));
    const double rearRoll = motion.rollAngle - frontShare * motion.twist;
    const std::array camberChange{tilt, -tilt, rearRoll, -rearRoll};
    for (std::size_t i = 0; i < prepared.patches.size(); ++i) {
        auto& patch = prepared.patches[i];
        const bool isFront = i < 2;
        const bool isLeft = i % 2 == 0;
        const std::size_t axle = i / 2;
        const double normal = massG * (isFront ? front : 1 - front)
            + in.floorLoad * (isFront ? frontShare : 1 - frontShare)
            + (in.u > 0 ? in.aeroLoad[axle] : 0);
        const auto& road = in.road[i];
        const auto& corner = in.corner[i];
        const auto& tyre = state.tyres[i];
        const bool asphalt = road.surface == DrivingSurface::road;
        double mu = asphalt ? (isFront ? 1.285 : 1.37) * in.chassisGrip * meanGrip : 0.60;
        mu *= road.surfaceGrip * in.axleGrip[axle] * in.surfaceGrip * in.buildGrip * corner.grip;
        if (!isFront) mu *= in.startGrip;
        patch.flat = tyre.punctured;
        if (patch.flat) mu *= isFront ? 0.50 : 0.75;
        if (asphalt && stint) {
            const double change = road.rubber * (0.048 - 0.13 * std::min(1.0, road.water * 2.5))
                                - 0.105 * road.marbles - 0.065 * road.pickup;
            mu *= (tyre.grip / meanGrip) * (1 + change);
        }
        double load = loads[i];
        if (hasPlatform) {
            const double fraction = load / std::max(1.0, 0.5 * normal);
            mu *= std::clamp(1 - 0.10 * (fraction - 1), 0.76, 1.10);
        } else {
            load = normal * (isLeft ? left : 1 - left)
                 * std::clamp(1 - std::abs(road.bump) * std::abs(in.u) * 0.24, 0.45, 1.0);
        }
        if (in.flex) {
            const double movement = std::abs(in.flex->side) + std::abs(in.flex->fore) * (isFront ? 1 : 0.6);
            mu *= 1 - std::min(0.09, movement * 0.002 + std::abs(in.flex->angle) * 0.65);
        }
        prepared.grade += isFront ? road.height : -road.height;
        prepared.bank += isLeft ? -road.height : road.height;

        patch.steer = (isFront ? steer[i] : 0) + corner.steer;
        patch.camber = corner.camber;
        patch.aligned = alignment || corner.camber != 0;
        if (alignment) {
            patch.toe = (isFront ? angles.frontToe : angles.rearToe) * radians * 0.01;
            patch.camber += (isFront ? angles.frontCamber : angles.rearCamber) * radians * 0.01
                          + camberChange[i] - (isFront ? 0.00075 : 0.00060) * motion.travel[i];
            patch.steer += isLeft ? patch.toe : -patch.toe;
        }
        patch.cosSteer = std::cos(patch.steer);
        patch.sinSteer = std::sin(patch.steer);
        patch.yawVelocity = in.u - in.yawRate * wheelLateral[i];
        const double lateralVelocity = in.v + in.yawRate * wheelLongitudinal[i];
        patch.speed = patch.yawVelocity * patch.cosSteer + lateralVelocity * patch.sinSteer;
        if (stint && tyre.spot > 0 && !patch.flat) {
            const double pulse = positive((std::cos(state.wheelSpin) - 0.5) * 2);
            load *= 1 - 0.23 * tyre.spot * pulse * std::min(1.0, std::abs(patch.speed) / 18);
        }
        const double lateralSpeed = lateralVelocity * patch.cosSteer - patch.yawVelocity * patch.sinSteer;
        patch.side = -(isFront ? 8.5 : 14) * std::atan2(lateralSpeed, std::max(std::abs(patch.speed), 4.0));
        if (patch.aligned) {
            const double lean = isLeft ? -patch.camber : patch.camber;
            const double flex = 0.035 * symmetric(patch.side, 1);
            mu *= std::max(0.78, 1 + 21 * (square(flex) - square(lean - flex)));
            patch.side += 1.1 * lean * std::min(1.0, std::abs(patch.speed) / 4);
        }
        patch.load = load;
        patch.limit = std::max(1.0, load * mu);
    }
    prepared.grade = symmetric(prepared.grade / (2 * wheelbase), 0.4);
    prepared.bank = symmetric(prepared.bank / (4 * halfTrack), 0.4);
    return prepared;
}

WheelForces WheelSystem::solve(const WheelInput& in, const PreparedWheels& prepared,
                              std::array<double, 2> rearDrive)
{
    WheelForces forces;
    if (in.dt <= 0 || in.mass <= 0) return forces;
    const auto& brakes = setup.brakes;
    const bool assembly = brakes.mode == BrakeMode::assembly;
    const bool missing = std::ranges::any_of(in.corner, &WheelDamage::missing);
    const double throttle = missing ? 0 : saturate(in.throttle);
    const double pedal = saturate(in.brake);
    double pressure = (missing ? std::max(pedal, 0.48) : pedal) * in.brakeFactor;
    if (assembly)
        pressure = std::min(1.0, pressure * state.brakeCompensation) * brakes.pressure / 100;
    forces.brake = pressure;
    const double drive = missing ? std::min(0.0, in.drive) : in.drive;
    // Full pedal has fixed hardware effort. At crawl it only holds the car.
    const double deceleration = std::min(pressure * 16.2 * (nominalMass / in.mass),
                                         std::abs(in.u) / in.dt + std::abs(drive) / in.mass);
    const double braking = deceleration * in.mass * (in.u >= 0 ? 1 : -1);
    if (missing && in.drive > 0) rearDrive = {};
    double spin = 0;
    double skid = 0;
    const bool stint = setup.tyres.mode == TyreMode::stint;
    for (std::size_t i = 0; i < forces.contacts.size(); ++i) {
        auto& contact = forces.contacts[i];
        const auto& patch = prepared.patches[i];
        const auto& road = in.road[i];
        const auto& damage = in.corner[i];
        const bool front = i < 2;
        const double x = wheelLongitudinal[i];
        const double y = wheelLateral[i];
        contact.speed = patch.speed;
        contact.surface = road.surface;
        contact.steer = patch.steer;
        contact.camber = patch.camber;
        contact.toe = patch.toe;
        if (damage.missing) {
            contact.missing = true;
            contact.forceX = -0.33 * patch.load * symmetric(patch.yawVelocity, 1);
        } else {
            contact.load = patch.load;
            contact.limit = patch.limit;
            contact.bump = road.bump;
            contact.flat = patch.flat;
            const double effort = braking * (front ? frontBrakeShare(brakes) : rearBrakeShare(brakes))
                * (assembly ? state.brakes[i].efficiency : 1) * in.hydraulicFactor[i / 2];
            const double side = contact.lateralDemand = patch.side;
            double thrust = (front ? 0 : rearDrive[i - 2]) - effort;
            thrust /= patch.limit;
            contact.longitudinalDemand = thrust;
            if (!front && throttle) spin = std::max(spin, std::abs(thrust) - 1);
            skid = std::max({skid, std::abs(thrust) - 1, std::abs(side) - 1});
            if (throttle && !pressure) thrust = symmetric(thrust, 1.05);
            const double traction = patch.limit / std::max(1.0, std::hypot(thrust, side));
            if (effort != 0 && brakes.mode != BrakeMode::fixed) {
                const double rolling = positive(1 - positive(std::abs(thrust) - 1) * 0.8);
                contact.brakePower = std::abs(effort * patch.speed) * (traction / patch.limit) * rolling;
            }
            contact.forceX = (thrust * patch.cosSteer - side * patch.sinSteer) * traction;
            contact.forceY = (thrust * patch.sinSteer + side * patch.cosSteer) * traction;
            const double rolling = patch.load * symmetric(patch.yawVelocity, 1);
            if (patch.aligned) contact.forceX -= 0.45 * rolling * square(patch.camber);
            if (road.surface != DrivingSurface::road) contact.forceX -= 0.12 * rolling;
            if (patch.flat)
                contact.forceX -= 0.055 * rolling;
            else if (stint)
                contact.forceX -= state.tyres[i].rolling * rolling;
            const double bump = road.bump - state.previousBump[i];
            forces.bumpStep += bump;
            state.previousBump[i] = road.bump;
            state.bumpStrike[i] += std::abs(bump);
            contact.bumpStrike = state.bumpStrike[i];
        }
        forces.forceX += contact.forceX;
        forces.forceY += contact.forceY;
        forces.yawMoment += x * contact.forceY - y * contact.forceX;
    }
    advanceBrakes(in, forces);
    state.spin += (std::min(1.0, spin) - state.spin) * std::min(1.0, in.dt * 12);
    state.slip = saturate(skid * 1.7);
    const double spinStep = (in.u + 12 * state.spin) * in.dt / wheelRadius;
    state.wheelSpin = phase(state.wheelSpin + spinStep);
    for (std::size_t i = 0; i < forces.contacts.size(); ++i) {
        auto& contact = forces.contacts[i];
        state.wheelLock[i] = std::max(lockAmount(contact, pressure, !assembly), state.wheelLock[i] - in.dt * 7.5);
        state.spinOffset[i] = phase(state.spinOffset[i] - spinStep * state.wheelLock[i]);
        contact.lock = state.wheelLock[i];
        contact.rotation = phase(state.wheelSpin + state.spinOffset[i]);
    }
    const double smoothing = std::min(1.0, in.dt * 15);
    const double massG = in.mass * gravity;
    state.longitudinalG += (forces.forceX / massG - state.longitudinalG) * smoothing;
    state.lateralG += (forces.forceY / massG - state.lateralG) * smoothing;
    forces.grade = prepared.grade;
    forces.bank = prepared.bank;
    const bool platform = setup.suspension.active || in.flex;
    const auto& suspension = state.suspension;
    const double pitch = platform ? suspension.pitch : 0.031 * state.longitudinalG;
    const double roll = platform ? suspension.rollAngle : 0.046 * state.lateralG;
    state.pitch += (forces.grade + pitch - state.pitch) * smoothing;
    state.roll += (forces.bank + roll - state.roll) * smoothing;
    forces.bottomed = platform && suspension.bottomed;
    if (forces.bottomed) forces.forceX -= 320 * symmetric(in.u, 1);
    forces.brakeDuctDrag = assembly ? 0.006 * (brakes.frontDuct + brakes.rearDuct - 6) : 0;
    forces.longitudinalG = state.longitudinalG;
    forces.lateralG = state.lateralG;
    forces.pitch = state.pitch;
    forces.roll = state.roll;
    forces.slip = state.slip;
    forces.spin = state.spin;
    return forces;
}

void WheelSystem::advanceTyres(const WheelInput& in,const WheelForces& forces,double speed,double differentialScrub)
{
    advanceTyres(in,forces,speed,differentialScrub,-1);
}

void WheelSystem::advanceTyres(const WheelInput& in, const WheelForces& forces, double speed,
                              double differentialScrub,int formationStyle)
{
    const auto& setupTyres = setup.tyres;
    if (in.dt <= 0 || in.mass <= 0 || setupTyres.mode == TyreMode::fixed) return;
    if (setupTyres.mode == TyreMode::standalone) {
        const double metres = std::hypot(in.u, in.v) * in.dt;
        for (std::size_t i = 0; i < state.tyres.size(); ++i) {
            advanceStandaloneTyre(state.tyres[i], forces.contacts[i], forces.brake, i, in.dt, metres);
        }
        return;
    }
    const double metres = in.inPitLane ? 0 : std::abs(speed) * in.dt;
    const double laps = in.circuitLength > 0 ? metres / in.circuitLength : 0;
    state.tyreAge += laps;
    state.tyreDistance += metres;
    const bool wet = setupTyres.compound == TyreCompound::wet;
    const double water = mean(state.film);

    if (state.tyreTicks % 12 == 0 || in.inPitLane) {
        double casing = 0;
        for (const auto& tyre : state.tyres) casing += 0.25 * tyre.carcass;
        if (casing >= (wet ? 50 : 65)) {
            state.heated = true;
        } else if (state.heated && casing <= (wet ? 35 : 45)) {
            ++state.heatCycles;
            state.heated = false;
        }
    }
    if (state.tyreTicks % 12 == 0 && !in.inPitLane) {
        for (std::size_t i = 0; i < state.roughness.size(); ++i) {
            const auto& road = in.road[i];
            double roughness = 0.6 + 0.4 * road.surfaceGrip + 2 * road.bump;
            if (road.surface != DrivingSurface::road) roughness *= 1.4;
            state.roughness[i] = roughness;
        }
    }
    if (!in.inPitLane) ++state.tyreTicks;
    const double effort = std::min(2.5, std::abs(state.lateralG) + std::abs(state.longitudinalG));
    constexpr std::array paceTarget{74, 87, 99};
    constexpr std::array compoundTarget{-2, 0, 3, 31};
    const auto compound = static_cast<std::size_t>(setupTyres.compound);
    const auto pace = static_cast<std::size_t>(in.pace);
    double target = paceTarget[pace] + compoundTarget[compound] + 13 * (effort - 0.9) + 35 * state.slip;
    double lift = 0;
    for (const auto& tyre : state.tyres) lift += tyre.lift;
    double contact = in.inPitLane ? 0 : (1 - 0.45 * water) * (1 - lift);
    target -= wet ? 40 * std::min(1.0, water / 0.45) + 12 * water : 33 * water;
    const double road = 30 - 12 * water;
    const double movement = in.inPitLane ? 0 : std::min(1.0, std::abs(speed) / 14);
    target = road + (target - road) * movement;

    constexpr std::array paceWear{0.84, 1.0, 1.19};
    constexpr std::array nominalLife{25, 20, 10, 22};
    const double wetWear = wet ? 1 + 2.2 * square(positive(1 - water / 0.45)) : 1 - 0.2 * water;
    const double abrasion = mean(state.roughness);
    const double stress = abrasion * (0.82 + 0.2 * effort + 1.5 * state.slip);
    double rate = laps * paceWear[pace] * stress * wetWear
                      * (wet ? setupTyres.wetWear : setupTyres.dryWear) / nominalLife[compound];
    if (formationStyle>=0 && !in.inPitLane) {
        const double weave=wet ? std::array{70.,82.,92.}.at(formationStyle)-14*water :
                                 std::array{72.,87.,99.}.at(formationStyle)-26*water;
        target=32+(weave-32)*movement;
        contact=1-.4*water;
        rate=std::array{.12,.22,.36}.at(formationStyle)*laps/nominalLife[compound];
    }
    double totalLoad = 0;
    for (const auto& wheel : forces.contacts) totalLoad += wheel.load;
    const TreadConditions conditions{movement, target, contact, rate, water, 4 / std::max(1.0, totalLoad)};
    double work=0;
    for (std::size_t i = 0; i < state.tyres.size(); ++i) {
        auto& tyre = state.tyres[i];
        const auto& wheel = forces.contacts[i];
        const double roughness = abrasion > 0 ? state.roughness[i] / abrasion : 1;
        work+=advanceTread(tyre,wheel,in,conditions,i,state.film[i],roughness,differentialScrub,forces.brake);
        advanceRubber(tyre, wheel, in, wet, forces.brake, laps, contact);
        const auto rim = setup.brakes.mode == BrakeMode::assembly ? std::optional{state.brakes[i].rim} : std::nullopt;
        advancePressure(tyre, wheel, in, i, movement, water, forces.brake, rim);
        if (tyre.punctured) tyre.flatDistance += metres;
    }
    if (!in.inPitLane) {
        state.tyrePace=int(in.pace);
        state.tyreStress+=std::min(1.,2*laps)*(stress*(work/12)-state.tyreStress);
    }
    if (in.tyreFailures && !std::ranges::any_of(state.tyres, &WheelTyreState::punctured)) {
        for (std::size_t i = 0; i < state.tyres.size(); ++i) {
            if (state.tyres[i].risk >= 1) {
                puncture(i);
                break;
            }
        }
    }
    updateTyreGrip(setupTyres, state, in);
}

WheelForces WheelSystem::step(const WheelInput& in)
{
    const auto prepared = prepare(in);
    const auto forces = solve(in, prepared, {0.5 * in.drive, 0.5 * in.drive});
    advanceTyres(in, forces, std::hypot(in.u, in.v));
    return forces;
}

} // namespace df
