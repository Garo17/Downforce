#include "wheels.hpp"
#include "structure.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <numbers>
#include <stdexcept>
#include <string>
#include <string_view>

namespace {

using namespace df;

void require(bool ok, std::string_view description)
{
    if (!ok) throw std::runtime_error(std::string(description));
}

void near(double actual, double expected, double tolerance, std::string_view description)
{
    if (std::abs(actual - expected) <= tolerance) return;
    std::cerr << std::setprecision(16) << description << ": " << actual << " versus " << expected
              << " (tolerance " << tolerance << ")\n";
    throw std::runtime_error(std::string(description));
}

WheelSetup passiveWheels()
{
    WheelSetup setup;
    setup.brakes.mode = BrakeMode::fixed;
    setup.tyres.mode = TyreMode::fixed;
    return setup;
}

void testLoadAndBrake()
{
    WheelSystem wheels(passiveWheels());
    WheelInput in;
    auto result = wheels.step(in);
    const double front = 600 * 9.81 * 1.03 / (2.45 * 2);
    const double rear = 600 * 9.81 * 1.42 / (2.45 * 2);
    near(result.contacts[0].load, front, 1e-11, "FL static load");
    near(result.contacts[1].load, front, 1e-11, "FR static load");
    near(result.contacts[2].load, rear, 1e-11, "RL static load");
    near(result.contacts[3].load, rear, 1e-11, "RR static load");
    near(result.pitch, -0.006 / 2.45, 1e-12, "static rake");
    near(result.forceX, 0, 1e-12, "static longitudinal force");
    near(result.yawMoment, 0, 1e-12, "static yaw moment");
    in.brake = 0.1;
    in.u = 25;
    result = wheels.step(in);
    near(result.forceX, -972, 1e-10, "fixed brake effort at light pedal");
    wheels.reset();
    in.mass = 700;
    near(wheels.step(in).forceX, -972, 1e-10, "brake torque is independent of fuel mass");
    wheels.reset();
    in.u = -20;
    near(wheels.step(in).forceX, 972, 1e-10, "reverse braking changes sign");
    in.u = 0;
    near(wheels.step(in).forceX, 0, 1e-10, "static hold has no reverse force");
    in.u = 0.001;
    near(wheels.step(in).forceX, -in.mass * in.u / in.dt, 1e-10, "stop exactly at zero");
}

void testPerCornerForces()
{
    WheelSystem wheels(passiveWheels());
    WheelInput in;
    in.u = 31;
    in.road[0].bump = 0.02;
    const auto prepared = wheels.prepare(in);
    require(prepared.patches[0].load > prepared.patches[1].load, "kerb compresses one front corner");
    auto result = wheels.solve(in, prepared, {400, 1000});
    near(result.forceX, 1400, 1e-10, "split rear shaft demand reaches the road");
    near(result.yawMoment, (400 - 1000) * 0.72, 1e-10, "different rear shaft demands generate yaw");
    require(result.contacts[0].bumpStrike > result.contacts[1].bumpStrike, "local bump strike telemetry");
    in.road[0].bump = 0;
    result = wheels.step(in);
    near(result.contacts[0].bumpStrike, 0.04, 1e-12, "leading and trailing bump edges counted");

    wheels.reset();
    in.road[0].surface = DrivingSurface::runoff;
    in.throttle = 1;
    in.drive = 9000;
    in.yawRate = 0.6;
    in.v = 5;
    in.frontAngles = std::array{0.2, 0.15};
    result = wheels.step(in);
    require(result.contacts[0].limit < result.contacts[1].limit / 2, "one runoff patch loses adhesion");
    require(result.contacts[0].speed != result.contacts[1].speed, "yaw produces independent patch speeds");
    require(result.contacts[1].lateralDemand != result.contacts[0].lateralDemand, "each front has its own slip");
    require(result.contacts[2].longitudinalDemand > 1 && result.spin > 0, "excess torque produces wheelspin");
    for (std::size_t i = 1; i < 4; ++i) {
        const auto& contact = result.contacts[i];
        require(std::hypot(contact.forceX, contact.forceY) <= contact.limit + 1e-9,
                "combined forces obey the local friction circle");
    }
    in.corner[2].missing = true;
    result = wheels.step(in);
    require(result.contacts[2].missing && result.contacts[2].load == 0, "detached wheel has no patch");
    require(result.contacts[2].forceX < 0 && result.forceX < 0 && result.brake >= 0.48,
            "detached wheel scrapes while the driver brakes");
}

void testSuspensionResponses()
{
    WheelSystem soft(passiveWheels());
    WheelSystem firm(passiveWheels());
    firm.setup.suspension.front.spring = 130;
    firm.setup.suspension.front.bar = 100;
    WheelInput in;
    in.u = 40;
    std::array<double, 4> low{}, high{};
    for (int i = 0; i < 240; ++i) {
        soft.state.longitudinalG = firm.state.longitudinalG = -1;
        soft.state.lateralG = firm.state.lateralG = 1;
        const auto a = soft.prepare(in);
        const auto b = firm.prepare(in);
        for (std::size_t k = 0; k < 4; ++k) {
            low[k] = a.patches[k].load;
            high[k] = b.patches[k].load;
        }
    }
    require(soft.state.suspension.front > 1.99 * firm.state.suspension.front, "stiffer springs reduce dive");
    require(high[0] - high[1] > low[0] - low[1], "stiffer front bar shifts lateral transfer to the front");
    require(soft.state.suspension.rollAngle > firm.state.suspension.rollAngle, "stiffer setup reduces roll");
    near(low[0] + low[1] + low[2] + low[3], in.mass * 9.81, 0.01, "steady chassis supports its weight");
    soft.reset();
    soft.setup.suspension.front.height = 12;
    in.road[0].bump = 0.1;
    in.road[1].bump = -0.1;
    const auto hit = soft.step(in);
    require(hit.bottomed && soft.state.suspension.clearance[0] == 0, "bump stop can bottom on a kerb");
    require(hit.contacts[1].load == 0, "outside the bump another wheel can lift");
    require(hit.forceX < 0, "bottoming creates a floor scrape");

    WheelSystem aligned(passiveWheels());
    aligned.setup.suspension.geometry = WheelGeometry{-200, -150, 800, 15, -10};
    in = {};
    in.steer = std::numbers::pi / 12;
    const auto turn = aligned.step(in);
    near(turn.contacts[0].camber, -0.07093502807411668, 1e-12, "front caster alters outside camber");
    require(turn.contacts[0].steer > in.steer && turn.contacts[1].steer < in.steer,
            "toe mirrors across the axle");
}

void testTyres()
{
    WheelSetup setup;
    setup.brakes.mode = BrakeMode::fixed;
    setup.tyres.coldPressure = {16, 20, 17, 17};
    WheelSystem wheels(setup);
    WheelInput in;
    in.u = 33;
    in.circuitLength = 1500;
    for (int tick = 0; tick < 2400; ++tick) {
        (void)wheels.step(in);
    }
    const auto& low = wheels.state.tyres[0];
    const auto& high = wheels.state.tyres[1];
    require(low.pressure > low.cold && high.pressure > high.cold, "gas pressure rises with heating");
    require(low.tread[0].temperature > low.tread[1].temperature, "low pressure heats the shoulders");
    require(high.tread[1].temperature > high.tread[0].temperature, "high pressure heats the middle");
    require(low.tread[0].wear > low.tread[1].wear && high.tread[1].wear > high.tread[0].wear,
            "pressure changes tread wear distribution");

    WheelSystem dryTrack, floodedTrack, wetTyres;
    auto wetSetup = wetTyres.setup.tyres;
    wetSetup.compound = TyreCompound::wet;
    wetTyres.fitTyres(wetSetup);
    in.u = 53;
    in.v = 8;
    const auto dry = dryTrack.step(in);
    in.road[0].water = 0.7;
    const auto flooded = floodedTrack.step(in);
    const auto wet = wetTyres.step(in);
    require(floodedTrack.state.aquaplaning && floodedTrack.state.tyres[0].lift > 0, "local water causes aquaplaning");
    require(flooded.contacts[0].limit < wet.contacts[0].limit && wet.contacts[0].limit < dry.contacts[0].limit,
            "wets retain more grip in local standing water");
    near(flooded.contacts[1].limit, dry.contacts[1].limit, 1e-10, "dry patch on the other side keeps grip");

    WheelSystem failing(setup);
    failing.state.tyres[0].risk = 0.70;
    failing.state.tyres[0].pressure = 12.001;
    failing.state.tyres[0].leak = 0.60;
    in.tyreFailures = true;
    in.u = 25;
    in.v = 0;
    in.road[0].water = 0;
    (void)failing.step(in);
    require(failing.state.tyres[0].punctured && failing.state.tyres[0].pressure == 0,
            "leaking casing punctures at twelve PSI");
    const auto flat = failing.step(in);
    require(flat.contacts[0].flat && flat.contacts[0].forceX < 0, "flat sidewall drags at its corner");
    require(flat.contacts[0].limit < flat.contacts[1].limit * 0.65, "puncture reduces local friction limit");
    require(failing.state.tyres[0].flatDistance > 0, "puncture distance is measured for race control");
    failing.fitTyres(setup.tyres);
    require(!failing.state.tyres[0].punctured && failing.state.tyres[0].pressure == setup.tyres.coldPressure[0],
            "tyre service fits fresh chambers and tread");
    failing.state.tyres[0].risk = 1;
    in.tyreFailures = false;
    (void)failing.step(in);
    require(!failing.state.tyres[0].punctured, "reliability off preserves worn tyres without spontaneous flats");

    for (auto& tyre : failing.state.tyres) tyre.carcass = 68;
    failing.state.tyreTicks = 12;
    (void)failing.step(in);
    require(failing.state.heated && failing.state.heatCycles == 0, "hot tyres arm a thermal cycle");
    for (auto& tyre : failing.state.tyres) tyre.carcass = 43;
    failing.state.tyreTicks = 24;
    (void)failing.step(in);
    require(!failing.state.heated && failing.state.heatCycles == 1, "casing cooldown completes the thermal cycle");
}

void testBrakeState()
{
    WheelSetup setup;
    setup.tyres.mode = TyreMode::fixed;
    setup.brakes.material = BrakeMaterial::steel;
    setup.brakes.bias = 65;
    setup.brakes.frontDuct = 5;
    setup.brakes.rearDuct = 1;
    WheelSystem brakes(setup);
    WheelInput in;
    in.u = 31;
    in.brake = 0.41;
    in.frontAngles = std::array{0.13, 0.10};
    in.road[0].surface = DrivingSurface::runoff;
    in.yawRate = 0.09;
    for (int tick = 0; tick < 75; ++tick) (void)brakes.step(in);
    const auto& left = brakes.state.brakes[0];
    const auto& right = brakes.state.brakes[1];
    require(left.temperature < right.temperature, "local slide dissipates less heat in the rotor");
    require(left.padWear < right.padWear, "rotor energy governs independent pad wear");
    require(right.rim > in.ambient, "hot rotor conducts to the rim");
    const double rim = right.rim;
    brakes.replaceBrakes(19);
    near(brakes.state.brakes[1].rim, rim, 1e-12, "brake service retains rim heat");
    near(brakes.state.brakes[1].temperature, 19, 1e-12, "brake service replaces hot hardware");

    brakes.state.brakes[0].temperature = 1400;
    in.brake = 0;
    in.brakeWater = 1;
    in.brakeFailures = true;
    (void)brakes.step(in);
    require(brakes.state.brakes[0].crack > 0 && brakes.state.brakes[0].glow > 0.9,
            "wet thermal shock cracks glowing hardware");
    require(brakes.state.brakes[0].efficiency < brakes.state.brakes[1].efficiency,
            "hot brake fade affects only that wheel");
    brakes.state.brakes[0].crack = 1;
    (void)brakes.step(in);
    require(brakes.state.brakeFailed && brakes.state.brakes[3].efficiency == 0, "terminal brake fault stops the assembly");
}

constexpr std::array checks{0, 11, 80, 150, 260, 431};

struct TraceResult {
    WheelForces forces;
    WheelState state;
    Flex flex;
};

auto scriptedTrace(TyreMode mode, TyreCompound compound)
{
    const bool standalone = mode == TyreMode::standalone;
    WheelSetup setup;
    setup.suspension.active = !standalone;
    setup.suspension.front = {70, 2200, 3200, 25, 50};
    setup.suspension.rear = {95, 2800, 3900, 15, 56};
    setup.suspension.geometry = WheelGeometry{-220, -150, 650, 15, -10};
    setup.brakes = {standalone ? BrakeMode::standalone : BrakeMode::assembly, BrakeMaterial::steel, 64, 105, 4, 2};
    setup.tyres.mode = mode;
    setup.tyres.compound = compound;
    setup.tyres.coldPressure = {16, 20, 18, 17};
    WheelSystem wheels(setup);
    wheels.reset(27);
    Flex flex;
    WheelInput in;
    in.mass = 612;
    in.circuitLength = 1100;
    in.chassisGrip = 1.04;
    in.axleGrip = {1.01, 0.97};
    in.surfaceGrip = 0.99;
    in.buildGrip = 0.98;
    in.startGrip = 0.91;
    in.brakeFactor = 1.07;
    in.cgHeight = standalone ? 0.28 : 0.32;
    in.flex = standalone ? nullptr : &flex;
    in.ambient = 27;
    in.useLocalClimate = true;
    in.brakeFailures = true;
    in.tyreFailures = true;
    constexpr std::array heights{0.13, 0.16, 0.10, 0.13};
    constexpr std::array grip{0.94, 1.12, 1.03, 0.86};
    constexpr std::array rubber{0.62, 0.26, 0.19, 0.17};
    constexpr std::array marbles{0.12, 0.01, 0.12, 0.17};
    constexpr std::array pickup{0.10, 0.20, 0.13, 0.27};
    constexpr std::array temperatures{30., 23., 18., 25.};
    constexpr std::array film{0.08, 0.63, 0.41, 0.15};
    std::array<TraceResult, checks.size()> result;
    std::size_t next = 0;
    for (int tick = 0; tick < 432; ++tick) {
        in.u = tick < 300 ? 18 + (tick % 54) * 0.64 : -(12 + (tick % 28) * 0.42);
        in.v = (tick % 73 - 36) * 0.11;
        in.yawRate = (tick % 31 - 15) * 0.025;
        in.steer = (tick % 49 - 24) * 0.006;
        in.frontAngles = std::array{in.steer + 0.005, in.steer - 0.002};
        in.throttle = tick < 100 || (tick >= 225 && tick < 280) ? 0.71 : 0;
        in.brake = (tick >= 100 && tick < 225) || tick >= 315 ? 0.93 : 0;
        in.drive = in.throttle * (in.u > 0 ? 7800 : -2300);
        in.aeroLoad = {0.178 * 1.10 * in.u * in.u, 0.292 * 1.10 * in.u * in.u};
        in.brakeWater = tick >= 120 ? 0.21 + 0.55 * 0.27 : 0;
        in.pace = static_cast<TyrePace>(tick / 144);
        for (std::size_t i = 0; i < in.road.size(); ++i) {
            auto& road = in.road[i];
            road.height = heights[i];
            road.surfaceGrip = grip[i];
            road.roadTemperature = temperatures[i];
            road.rubber = rubber[i];
            road.marbles = marbles[i];
            road.pickup = pickup[i];
            road.water = tick >= 120 ? film[i] : 0;
            road.bump = 0;
            road.surface = (tick >= 210 && tick < 275 && i == 3) ? DrivingSurface::runoff : DrivingSurface::road;
        }
        if (tick >= 12 && tick < 23) in.road[0].bump = 0.018;
        if (tick >= 132 && tick < 154) in.road[2].bump = 0.041;
        if (tick >= 248 && tick < 285) in.road[3].bump = -0.012;
        if (tick == 170) wheels.puncture(3);
        const auto patches = wheels.prepare(in);
        const auto forces = wheels.solve(in, patches, {0.5 * in.drive, 0.5 * in.drive});
        const double wingDrag = in.u > 0 ? 0.13202 * in.u * in.u : -0.13202 * in.u * in.u;
        const double along = forces.forceX - in.mass * 9.81 * forces.grade
                           - (0.52 + forces.brakeDuctDrag) * in.u * std::abs(in.u)
                           - 105 * std::clamp(in.u, -1.0, 1.0) - wingDrag;
        const double across = forces.forceY - in.mass * 9.81 * forces.bank - 0.90 * in.v * std::abs(in.v);
        const double speed = std::hypot(in.u + along * in.dt / in.mass, in.v + across * in.dt / in.mass);
        wheels.advanceTyres(in, forces, speed);
        if (next < checks.size() && tick == checks[next]) {
            result[next++] = {forces, wheels.state, flex};
        }
    }
    return result;
}

void testReferenceTrace()
{
    // Samples from the Python Car, SuspensionState, Flex, Brakes and Stint on
    // the same 432-tick input script. Use absolute tolerances above roundoff.
    const auto dry = scriptedTrace(TyreMode::stint, TyreCompound::soft);
    const auto wet = scriptedTrace(TyreMode::stint, TyreCompound::wet);
    const auto exhibition = scriptedTrace(TyreMode::standalone, TyreCompound::soft);
    const auto& softBraking = dry[3];
    near(softBraking.forces.forceX, -4627.351681685797, 1e-8, "legacy slick braking force");
    near(softBraking.forces.forceY, 1547.1232556661337, 1e-8, "legacy slick cornering force");
    near(softBraking.forces.yawMoment, -2448.099334445399, 1e-8, "legacy slick yaw moment");
    constexpr std::array loads{878.4857738528988, 2640.462399695437, 2315.274697682931, 585.2644141213179};
    for (std::size_t i = 0; i < loads.size(); ++i)
        near(softBraking.forces.contacts[i].load, loads[i], 1e-8, "legacy sprung corner load over a kerb");
    near(softBraking.forces.pitch, -0.0014783839289170657, 1e-12, "legacy body pitch");
    near(softBraking.forces.roll, 0.004421266252232109, 1e-12, "legacy body roll");
    near(softBraking.flex.angle, 0.008890790858420643, 1e-12, "legacy monocoque twist");
    near(softBraking.state.brakes[1].temperature, 90.29073054595801, 1e-9, "legacy brake temperature");
    near(softBraking.state.tyres[0].tread[1].temperature, 63.522082604757244, 1e-9, "legacy slick tread temperature");
    near(softBraking.state.tyres[0].tread[1].wear, 0.003513622107509972, 1e-12, "legacy slick tread wear");
    near(softBraking.state.tyres[0].pressure, 16.139539265275218, 1e-10, "legacy heated tyre pressure");

    const auto& wetReverse = wet.back();
    near(wetReverse.forces.forceX, 3012.0335866926835, 1e-8, "legacy wet reverse braking");
    near(wetReverse.forces.yawMoment, 727.5803201953571, 1e-8, "legacy wet yaw with puncture");
    near(wetReverse.state.tyres[0].tread[2].wear, 0.02438198472527156, 1e-12, "legacy wet shoulder wear");
    near(wetReverse.state.tyres[1].pressure, 20.438324112245937, 1e-10, "legacy wet pressure");
    require(wetReverse.forces.contacts[3].flat, "legacy wet rear puncture persists");

    const auto& standalone = exhibition.back();
    near(standalone.forces.contacts[3].load, 2585.7391741058145, 1e-8, "legacy quasi-static corner load");
    near(standalone.forces.yawMoment, 86.40553638163139, 1e-8, "legacy exhibition yaw");
    near(standalone.state.brakes[1].temperature, 180.64805420350328, 1e-9, "legacy exhibition disc heat");
}

void printTrace(std::string_view name, const std::array<TraceResult, checks.size()>& trace, bool standalone)
{
    const auto emit = [](double value) { std::cout << ' ' << value; };
    for (std::size_t point = 0; point < trace.size(); ++point) {
        const auto& [forces, state, flex] = trace[point];
        std::cout << name << ' ' << checks[point];
        for (double value : {forces.forceX, forces.forceY, forces.yawMoment, forces.pitch, forces.roll,
                             forces.slip, forces.spin, state.wheelSpin})
            emit(value);
        for (const auto& contact : forces.contacts) {
            for (double value : {contact.speed, contact.load, contact.lateralDemand, contact.longitudinalDemand,
                                 forces.brake, contact.bump, contact.bumpStrike})
                emit(value);
        }
        for (const auto& brake : state.brakes) emit(brake.temperature);
        if (!standalone) {
            for (double travel : state.suspension.travel) emit(travel);
            for (double clearance : state.suspension.clearance) emit(clearance);
            for (double value : {flex.angle, flex.velocity, flex.torque, flex.fatigue}) emit(value);
            for (const auto& brake : state.brakes) emit(brake.rim);
            for (const auto& brake : state.brakes) emit(brake.padWear);
            for (const auto& tyre : state.tyres)
                for (const auto& tread : tyre.tread)
                    emit(tread.temperature);
        }
        for (const auto& tyre : state.tyres)
            for (const auto& tread : tyre.tread)
                emit(tread.wear);
        if (!standalone) {
            for (const auto& tyre : state.tyres) emit(tyre.pressure);
            for (const auto& tyre : state.tyres) emit(tyre.carcass);
            for (const auto& tyre : state.tyres) emit(tyre.air);
        }
        for (const auto& tyre : state.tyres) emit(tyre.spot);
        if (!standalone) {
            for (const auto& tyre : state.tyres) emit(tyre.risk);
            for (const auto& tyre : state.tyres) emit(tyre.grip);
        }
        std::cout << '\n';
    }
}

} // namespace

int main(int argc, char* argv[])
try {
    if (argc == 2 && std::string_view(argv[1]) == "--trace") {
        std::cout << std::setprecision(17);
        printTrace("soft", scriptedTrace(TyreMode::stint, TyreCompound::soft), false);
        printTrace("wet", scriptedTrace(TyreMode::stint, TyreCompound::wet), false);
        printTrace("standalone", scriptedTrace(TyreMode::standalone, TyreCompound::soft), true);
        return 0;
    }
    testLoadAndBrake();
    testPerCornerForces();
    testSuspensionResponses();
    testTyres();
    testBrakeState();
    testReferenceTrace();
    std::cout << "Wheel physics tests passed\n";
    return 0;
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
