#include "powertrain.hpp"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
using namespace df;

void require(bool condition, std::string_view message)
{
    if (!condition)
        throw std::runtime_error(std::string(message));
}

void close(double actual, double expected, std::string_view label, double tolerance = 2e-11)
{
    if (std::abs(actual - expected) <= tolerance * std::max(1.0, std::abs(expected)))
        return;
    std::ostringstream message;
    message.precision(17);
    message << label << " expected " << expected << ", observed " << actual;
    throw std::runtime_error(message.str());
}

PowertrainSetup mechanicalSetup()
{
    PowertrainSetup setup;
    setup.gearbox = GearSetup::factory();
    setup.cooling = {0, 60, 2};
    setup.oil = {0, 9, 0, 0};
    setup.tune = {1, 1, -1, 0, 0};
    setup.mixtureTrim = -1;
    setup.ignitionTrim = 1;
    setup.fuelMap = 2;
    setup.engineMode = 2;
    setup.pumpMode = 1;
    setup.tank = 2;
    setup.startingFuel = 8;
    setup.courseLength = 3780;
    setup.raceLaps = 4;
    return setup;
}

Powertrain mechanicalFixture()
{
    Powertrain car(historicalPowertrainFor(1987, 0, true), mechanicalSetup());
    car.state.gear = 4;
    car.state.delivery.wear = 0.94;
    return car;
}

PowertrainInput df89Input(int tick)
{
    const std::map<int, int> shifts = {{120, 1}, {230, 1}, {330, 1}, {438, 1},
                                      {565, -1}, {610, -1}, {612, -1}};
    PowertrainInput input;
    input.speed = tick < 440 ? 9.0 + tick * 0.13 : 66.2 - (tick - 440) * 0.23;
    input.throttle = tick < 500 ? (tick % 125 < 100 ? 0.9 : 0.0) : 0.36;
    if (const auto gear = shifts.find(tick); gear != shifts.end())
        input.shift = gear->second;
    input.wheelspin = (tick % 17) * 0.005;
    return input;
}

PowertrainInput gpInput(int tick)
{
    const std::map<int, int> shifts = {{180, 1}, {390, -1}, {660, 1}, {850, -1}};
    PowertrainInput input;
    input.speed = 54.0 + 5.0 * std::sin(tick * 0.009);
    input.throttle = tick % 190 < 165 ? 0.98 : 0.10;
    if (const auto gear = shifts.find(tick); gear != shifts.end())
        input.shift = gear->second;
    input.wheelspin = (tick % 19) * 0.003;
    input.longitudinalG = -1.6 * std::sin(tick * 0.018);
    input.lateralG = 2.9 * std::sin(tick * 0.011);
    input.ambient = 38.0 + std::cos(tick * 0.017);
    input.rain = (tick % 311) / 311.0;
    input.wake = (tick % 117) * 0.003;
    input.brake = std::max(0.0, -input.longitudinalG / 2.0);
    input.inPit = tick >= 900 && tick < 1030;
    return input;
}

DynoReport dynoFixture(int index)
{
    switch (index) {
    case 0: return runDyno(historicalPowertrainFor(1967, 0, false), {});
    case 1: return runDyno(historicalPowertrainFor(1987, 0, true), {1, 1, -1, -1, 1}, 2, 1.07);
    case 2: return runDyno(historicalPowertrainFor(1989, 0, false), {2, 2, 2, -2, 2}, 3, 1.2);
    default: throw std::invalid_argument("Unknown dyno case");
    }
}

LaunchState launchFixture(int seed, int driver)
{
    PowertrainSetup setup;
    setup.gearbox = GearSetup::factory();
    setup.gearbox->bite = 60;
    setup.driverSkill = 0.23 + 0.075 * driver;
    setup.launch = {2, 6250, 55};
    Powertrain car(historicalPowertrain(1967, EngineFamily::v12), setup);
    LaunchConditions launch;
    launch.seed = static_cast<std::uint64_t>(seed);
    launch.driverIndex = driver;
    constexpr LaunchLane lanes[] = {LaunchLane::clean, LaunchLane::dirty, LaunchLane::centre};
    launch.lane = lanes[driver % 3];
    launch.water = (seed % 4) * 0.14;
    launch.aggression = 0.40 + 0.085 * driver;
    launch.scatter = 0.005 * driver;
    launch.familiarity = 0.99 + 0.002 * driver;
    launch.manual = seed % 5 == 0 && driver == 1;
    launch.explicitPlan = seed % 2 == 0 && driver < 2;
    car.prepareLaunch(launch);
    return car.state.launch;
}

void profileChecks()
{
    const auto williams = performance1989(7);
    const auto ferrari = performance1989(9);
    const auto mclaren = performance1989(32);
    close(williams.powerWatts, 475839.40283653844, "Williams rated crank power");
    close(williams.massKg, 575.3846153846154, "Williams race weight");
    close(williams.speeds[6], 89.07673888741961, "Williams top speed");
    close(ferrari.shiftSeconds, 0.080, "Ferrari paddle cut");
    require(ferrari.paddles && ferrari.gears == 7 && ferrari.engine.cylinders == 12, "Ferrari drivetrain");
    require(williams.engine.cylinders == 10 && !williams.paddles, "Williams drivetrain");
    require(mclaren.powerWatts > williams.powerWatts && mclaren.engine.family == EngineFamily::v10,
            "McLaren reference spread");
    close(performance1989(7, 0).powerWatts, performance1989(32, 0).powerWatts, "Equal-performance field");
    require(historicalPowertrainFor(1977, 1, false).turbo.has_value(), "Rival turbo debut");
    require(!historicalPowertrainFor(1988, 2, true).turbo, "Rival atmospheric re-entry");
    require(engineRules(1986).turboMandatory && engineRules(1984).fuelLitres == 220
            && engineRules(1988).tank(false) == 0 && engineRules(1994).refuelling, "Period fuel regulations");
    close(historicalPowertrain(1988, EngineFamily::v6, 330000, true).turbo->boost, 1.5, "1988 gauge pressure cap");
    const auto oddFire = engineGeometry(EngineFamily::v6);
    require(oddFire.firingAngles[1] == 90.0 && oddFire.firingAngles[2] == 240.0, "Odd-fire V6 geometry");
    for (auto family : {EngineFamily::i4, EngineFamily::i6, EngineFamily::v6, EngineFamily::v8,
                        EngineFamily::v10, EngineFamily::v12, EngineFamily::flat12, EngineFamily::h16}) {
        const auto motor = engineGeometry(family);
        std::array<bool, 16> fired{};
        for (int i = 0; i < motor.cylinders; ++i) {
            require(motor.firingOrder[i] > 0 && motor.firingOrder[i] <= motor.cylinders, "Firing order");
            require(!fired[motor.firingOrder[i] - 1] && motor.headers[i] > 0.0, "Unique exhaust primary");
            fired[motor.firingOrder[i] - 1] = true;
        }
    }
}

void driveChecks()
{
    Powertrain car(performance1989(7));
    const auto first = car.advance(df89Input(0));
    close(first.drive, 10112.702339446538, "DF-89 launch shaft force");
    close(first.rpm, 2780.2554071706286, "DF-89 gauge RPM");
    close(first.commonRpm, 2032.211623084235, "DF-89 crank RPM");
    PowertrainInput input;
    input.speed = car.gearSpeed(1) * 1.02;
    input.throttle = 1.0;
    close(car.advance(input).drive, 0.0, "Limiter torque cut");
    input.throttle = 0.0;
    require(car.advance(input).drive < 0.0, "Engine braking above redline");
    input.requestedGear = -1;
    require(car.advance(input).gear == 1, "Reverse speed interlock");
    input.speed = 0.0;
    require(car.advance(input).gear == -1, "Reverse direct selection");
    input.requestedGear.reset();
    input.speed = -5.0;
    input.throttle = 0.5;
    for (int i = 0; i < 20; ++i)
        (void)car.advance(input);
    require(car.advance(input).drive < 0.0, "Reverse drives backwards");
    input.shift = 1;
    require(car.advance(input).gear == 0, "Shift out of reverse into neutral");
    input.shift = 0;
    input.speed = 0.0;
    const auto neutral = car.advance(input);
    require(neutral.drive == 0.0 && neutral.rpm > first.rpm, "Free-revving neutral");

    PowertrainSetup box;
    box.gearbox = GearSetup::factory();
    box.systems = box.fuel = false;
    Powertrain manual(historicalPowertrain(1967, EngineFamily::v12), box);
    input = {};
    input.requestedGear = 4;
    input.throttle = 1.0;
    require(manual.advance(input).gear == 4, "Select a tall gear at rest");
    input.requestedGear.reset();
    for (int i = 0; i < 75; ++i)
        (void)manual.advance(input);
    require(manual.state.clutch.stalled && manual.state.rpm == 0.0, "Tall-gear clutch bog and stall");
    input.throttle = 0.0;
    input.requestedGear = 1;
    for (int i = 0; i < 190; ++i)
        (void)manual.advance(input);
    require(!manual.state.clutch.stalled && manual.state.gear == 1, "Starter and gear recovery");

    PowertrainSetup attack = box;
    attack.gearbox->mode = 2;
    attack.driverSkill = 0.1;
    Powertrain dogbox(historicalPowertrain(1967, EngineFamily::v12), attack, 1972);
    input = {};
    input.speed = 26.0;
    input.throttle = 1.0;
    dogbox.state.rpm = 10500.0 * input.speed / dogbox.gearSpeed(1);
    (void)dogbox.advance(input);
    input.shift = 1;
    require(dogbox.advance(input).gear == 0 && dogbox.state.clutch.retry == 2
            && dogbox.state.clutch.misses == 1, "Seeded false neutral");
    Powertrain restored(historicalPowertrain(1967, EngineFamily::v12), attack);
    restored.state = dogbox.state;
    input.shift = 0;
    for (int i = 0; i < 84; ++i)
        close(dogbox.advance(input).drive, restored.advance(input).drive, "Resume clutch RNG snapshot", 0.0);
    require(dogbox.state.gear == 2 && dogbox.state.clutch.event == ClutchEvent::grinding, "Recover from false neutral");

    auto locking = box;
    locking.gearbox->power = 100;
    locking.gearbox->preload = 90;
    manual.configure(locking);
    const auto split = manual.differential(3800, 14, 1200, 3400, 0.3, 0.72);
    require(split[0] < 1900 && split[1] > 1900 && manual.state.diffScrub > 0.0, "LSD redistributes axle demand");
    close(split[0] + split[1], 3800.0, "Conserve axle thrust");
    locking.gearbox->power = 0;
    locking.gearbox->preload = 0;
    manual.configure(locking);
    const auto open = manual.differential(3800, 14, 1200, 3400, 0.3, 0.72);
    require(open[0] > 1900 && open[1] < 1900, "Open differential unloads the outside wheel");

    Powertrain start(historicalPowertrain(1967, EngineFamily::v12), box);
    start.armLaunch(0.15, 0.35, 0.945);
    input = {};
    input.raceSeconds = -0.8;
    for (int tick = 0; tick < 100; ++tick)
        require(start.advance(input).holding, "A launch holds the clutch open before the reaction time");
    require(start.state.rpm > 4900, "Staged rev target");
    input.raceSeconds = 0.15;
    const auto release = start.advance(input);
    require(release.startGrip < 1.0 && release.drive > 0.0 && !release.holding, "Dirty-side clutch release");
}

void systemChecks()
{
    auto car = mechanicalFixture();
    const auto first = car.advance(gpInput(0));
    close(first.drive, 5197.611059065181, "Turbo GP initial shaft force");
    close(car.state.fuel, 7.999302334628205, "Turbo GP distance-based fuel burn");
    close(car.state.delivery.starvation, 0.2899175280791947, "First pressure rail sample");
    for (int tick = 1; tick < 420; ++tick)
        (void)car.advance(gpInput(tick));
    require(car.state.delivery.backup && car.state.delivery.wear < 0.941, "Automatic reserve pump switchover");
    require(car.state.turbo.stress > 0.1 && car.state.life.seconds > 3.0 && car.state.life.kilometres > 0.15,
            "Loaded turbo and accumulated engine life");
    require(car.state.ignition.tick > 0 && car.state.ignition.plugs[0].wear > 0.0
            && car.state.electrical.voltage > 12.0, "Live ignition and alternator");
    const double fuel = car.state.fuel;
    car.refuel(25);
    close(car.state.fuel, fuel, "Refuelling ban");
    const double brake = car.state.hydraulics.brakeFactor[0];
    car.hydraulicImpact(HydraulicImpact::front, 0.8);
    require(car.state.hydraulics.brakeFactor[0] < brake, "Front hydraulic brake leak");
    close(car.state.hydraulics.brakeFactor[1], 1.0, "Independent rear brake circuit");
    car.service(PowertrainService::hydraulicLines);
    close(car.state.hydraulics.brakeFactor[0], brake, "Repair brake lines");
    const double time = car.state.life.seconds;
    car.state.oil.bearingWear = 0.75;
    car.state.life.wear[4] = 1.0;
    (void)car.advance(gpInput(421));
    require(car.state.failure == PowertrainFault::valves, "Valvetrain failure");
    car.service(PowertrainService::valves);
    require(car.state.failure == PowertrainFault::none && car.state.oil.bearingWear >= 0.75
            && car.state.life.seconds >= time, "Service the failed part only");
    car.state.cooling.coolant = 130.0;
    car.state.oil.litres = 2.0;
    auto input = gpInput(110);
    input.lateralG = 2.8;
    for (int tick = 0; tick < 120; ++tick)
        (void)car.advance(input);
    require(car.state.cooling.warning && car.state.cooling.protectedMode, "Cooling protection with hysteresis");
    require(car.state.oil.warning && car.state.oil.pressure < car.state.oil.required, "Low oil and pressure warning");
    car.service(PowertrainService::oil);
    close(car.state.oil.litres, car.setup().oil.capacity, "Restore oil level");

    const auto stock = solveCombustion(8400, 10500, 0.9, 1.5, 108, 1, 0, 0);
    const auto advance = solveCombustion(8400, 10500, 0.9, 1.5, 108, 1, -2, 4, 2);
    require(stock.power == 1.0 && stock.heat == 1.0 && advance.knock > 0.5 && advance.wear > stock.wear,
            "Mixture and spark changes affect knock, wear and heat");
    TurboState turbo;
    TurboSpec compressor;
    for (int tick = 0; tick < 360; ++tick)
        turbo.advance(compressor, 1.0 / 120, 0.90, 1.0, 0.0);
    require(turbo.boost(compressor) > 1.30 && turbo.gate > 0.04, "Turbo builds boost and opens the wastegate");
    const double charged = turbo.boost(compressor);
    for (int tick = 0; tick < 10; ++tick)
        turbo.advance(compressor, 1.0 / 120, 0.90, 0.0, 0.0);
    require(turbo.boost(compressor) < charged / 2.0 && turbo.flutter > 0.4, "Lift vents charge and surges");
}

void workshopChecks()
{
    auto running = mechanicalFixture();
    running.state.life.wear[3] = 0.58;
    running.state.life.cause[3] = WearCause::journalWear;
    running.state.life.kilometres = 157.9;
    running.state.life.seconds = 2400.0;
    running.state.life.overLimit = true;
    running.state.oil.bearingWear = 0.77;
    running.state.ignition.plugs[0].temperature = 942.0;
    running.state.ignition.plugs[0].damage = 0.22;
    const auto removed = running.captureEngine();
    close(removed.severity(), 0.77, "Unit life limited by weakest part");
    require(removed.lifeKm() > 0.0 && removed.lifeKm() < 100.0, "Remaining engine life estimate");
    Powertrain other(running.spec, running.setup());
    other.installEngine(removed);
    close(other.state.life.kilometres, 157.9, "Engine mileage follows the unit");
    close(other.state.life.wear[3], 0.58, "Crank fatigue survives refit");
    require(other.state.life.cause[3] == WearCause::journalWear && !other.state.life.overLimit,
            "Transient overrev latch resets for a new outing");
    close(other.state.ignition.plugs[0].damage, 0.22, "Plug damage stays with the fitted unit");
    close(other.state.ignition.plugs[0].temperature, 280.0, "New outing starts on cold plugs");
    other.service(PowertrainService::bearings);
    require(running.state.oil.bearingWear == 0.77 && other.state.oil.bearingWear == 0.0,
            "Workshop repairs preserve the previous outing");
    other.installEngine({}, false);
    require(other.state.life.kilometres == 0.0 && other.state.life.wear[3] == 0.0
            && other.state.ignition.plugs[0].damage == 0.0, "Fresh unit fits without inheriting wear");

    const auto basic = dynoFixture(0);
    const auto tuned = dynoFixture(1);
    const auto weak = dynoFixture(2);
    require(basic.points.front().rpm == 2100 && basic.points.back().rpm == 10500
            && basic.peakPower().horsepower > 430.0, "Stock dynamometer from idle range to redline");
    require(tuned.peakTorque().newtonMetres > basic.peakTorque().newtonMetres
            && tuned.peakPower().fuelKgPerHour > basic.peakPower().fuelKgPerHour, "Boost tradeoffs on dyno");
    require(weak.warning == DynoWarning::knockLimit && weak.points.back().charge.knock > 0.0,
            "Unsafe tuning produces a knock warning");

    const auto clean = launchFixture(4, 0);
    const auto dirty = launchFixture(4, 1);
    require(clean.grip > dirty.grip && clean.plan.rpm == 6250 && clean.plan.bite == 55,
            "Explicit launch plan and grid lane");
    require(launchFixture(5, 1).reaction == 0.0 && launchFixture(7, 4).grip < 1.0,
            "Manual starter timing and wet grip");
}

void mechanicalResumeChecks()
{
    auto active = mechanicalFixture();
    for (int tick = 0; tick < 200; ++tick)
        (void)active.advance(gpInput(tick));
    Powertrain restored(active.spec, active.setup());
    restored.state = active.state;
    for (int tick = 200; tick < 480; ++tick) {
        auto input = gpInput(tick);
        const auto live = active.advance(input);
        input.deferSampling = true;
        const auto motion = restored.advance(input);
        restored.finishStep(input);
        close(motion.drive, live.drive, "Wheel-integrated resume has identical shaft motion", 0.0);
        close(restored.state.fuel, active.state.fuel, "Fuel clock resumes at its prior phase", 0.0);
        close(restored.state.oil.pressure, active.state.oil.pressure, "Oil pressure resumes deterministically", 0.0);
        close(restored.state.delivery.pressure, active.state.delivery.pressure, "Pump sampling phase resumes", 0.0);
    }

    auto setup = active.setup();
    setup.electricalMode = 2;
    active.configure(setup);
    active.state.electrical.charge = 0.0;
    for (int tick = 0; tick < 240; ++tick)
        (void)active.advance(gpInput(tick));
    require(active.state.failure == PowertrainFault::alternator && active.state.delivery.starvation > 0.9,
            "An exhausted battery cuts pump supply and eventually stops the car");
    active.service(PowertrainService::battery);
    require(active.state.failure == PowertrainFault::none && active.state.electrical.charge == 1.0,
            "A new battery supplies the electrical circuit");

    auto hydraulics = mechanicalFixture();
    setup = hydraulics.setup();
    setup.hydraulicMode = 2;
    hydraulics.configure(setup);
    for (int tick = 0; tick < 1200; ++tick)
        (void)hydraulics.advance(gpInput(tick % 850));
    require(hydraulics.state.failure == PowertrainFault::hydraulics && hydraulics.state.hydraulics.clutchFactor == 0.0,
            "An isolated hydraulic pump depletes its accumulator");
    close(hydraulics.state.hydraulics.brakeFactor[0], 1.0, "Hydraulic isolation leaves front brake pressure");
    close(hydraulics.state.hydraulics.brakeFactor[1], 1.0, "Hydraulic isolation leaves rear brake pressure");
    hydraulics.service(PowertrainService::hydraulicPump);
    require(hydraulics.state.failure == PowertrainFault::none && hydraulics.setup().hydraulicMode == 0,
            "Pump replacement restores actuator pressure");
}

struct ParityRun {
    Powertrain car;
    PowertrainOutput result;
    int tick = -1;
};

std::vector<std::string> csvRow(std::string line)
{
    std::istringstream stream(std::move(line));
    std::vector<std::string> fields;
    for (std::string field; std::getline(stream, field, ',');)
        fields.push_back(std::move(field));
    return fields;
}

void legacyParity(const char* filename)
{
    std::ifstream file(filename);
    require(static_cast<bool>(file), "Cannot open legacy powertrain trace");
    std::map<int, ParityRun> field;
    ParityRun gp{mechanicalFixture(), {}, -1};
    std::array<std::optional<DynoReport>, 3> dynoReports;
    std::size_t rows = 0;
    std::size_t cells = 0;
    double maxAbsolute = 0.0;
    for (std::string line; std::getline(file, line);) {
        ++rows;
        const auto ref = csvRow(std::move(line));
        const auto compare = [&](std::size_t column, double actual) {
            const double expected = std::stod(ref.at(column));
            close(actual, expected, ref[0] + " trace row " + std::to_string(rows)
                  + " column " + std::to_string(column) + " [" + ref[1] + ", " + ref[2] + "]");
            maxAbsolute = std::max(maxAbsolute, std::abs(actual - expected));
            ++cells;
        };

        const int key = std::stoi(ref[1]);
        if (ref[0] == "profile") {
            const auto spec = performance1989(key, std::stod(ref[2]));
            const std::array data{spec.powerWatts, spec.massKg, spec.inertia, spec.load, spec.dragCoefficient,
                                  spec.shiftSeconds, static_cast<double>(spec.gears)};
            std::size_t column = 3;
            for (double value : data)
                compare(column++, value);
            for (int gear = 1; gear <= spec.gears; ++gear)
                compare(column++, spec.speeds[gear]);
            compare(column++, spec.engine.idleRpm);
            compare(column++, spec.engine.redlineRpm);
            for (int cylinder = 0; cylinder < spec.engine.cylinders; ++cylinder)
                compare(column++, spec.engine.headers[cylinder]);
        } else if (ref[0] == "df89") {
            auto& run = field.try_emplace(key, ParityRun{Powertrain(performance1989(key)), {}, -1}).first->second;
            const int target = std::stoi(ref[2]);
            for (; run.tick < target;)
                run.result = run.car.advance(df89Input(++run.tick));
            compare(3, run.result.drive);
            compare(4, run.result.gear);
            compare(5, run.result.commonRpm);
            compare(6, run.result.rpm);
            compare(7, run.car.state.shift);
        } else if (ref[0] == "gp") {
            for (; gp.tick < key;) {
                if (++gp.tick == 510)
                    gp.car.hydraulicImpact(HydraulicImpact::front, 0.45);
                gp.result = gp.car.advance(gpInput(gp.tick));
            }
            const auto& s = gp.car.state;
            const std::array data{
                gp.result.drive, s.rpm, static_cast<double>(s.gear), s.shift, s.fuel, s.cooling.coolant,
                s.cooling.oil, s.cooling.airflow, s.oil.litres, s.oil.pressure, s.oil.starvation,
                s.oil.bearingWear, gp.car.boost(), s.turbo.stress, s.turbo.gate, s.clutch.temperature,
                s.clutch.engagement, s.clutch.sync, s.clutch.wear, s.gearWear, s.hydraulics.pressure,
                s.hydraulics.brakeFactor[0], s.electrical.voltage, s.electrical.charge, s.electrical.output,
                s.delivery.pressure, s.delivery.starvation, s.delivery.side, static_cast<double>(s.delivery.cutMask),
                static_cast<double>(s.delivery.backup), s.ignition.plugs[0].temperature, s.ignition.plugs[0].wear,
                s.ignition.power, static_cast<double>(s.ignition.cutMask), s.life.kilometres,
                static_cast<double>(s.life.overrevs)
            };
            std::size_t column = 2;
            for (double value : data)
                compare(column++, value);
            for (double wear : s.life.wear)
                compare(column++, wear);
        } else if (ref[0] == "launch") {
            const auto launch = launchFixture(key, std::stoi(ref[2]));
            compare(3, launch.plan.style);
            compare(4, launch.plan.rpm);
            compare(5, launch.plan.bite);
            compare(6, launch.grip);
            compare(7, launch.nerves);
            compare(8, launch.reaction);
        } else if (ref[0] == "dyno") {
            auto& report = dynoReports.at(static_cast<std::size_t>(key));
            if (!report)
                report.emplace(dynoFixture(key));
            const auto& point = report->points.at(static_cast<std::size_t>(std::stoi(ref[2])));
            const std::array data{static_cast<double>(point.rpm), point.horsepower, point.newtonMetres,
                point.fuelKgPerHour, point.oil, point.coolant, point.boost, point.charge.afr, point.charge.power,
                point.charge.knock, report->wear, static_cast<double>(report->warning)};
            for (std::size_t i = 0; i < data.size(); ++i)
                compare(3 + i, data[i]);
        } else {
            throw std::runtime_error("Unknown legacy trace row");
        }
    }
    require(rows > 1700 && cells > 14000, "Incomplete legacy reference trace");
    std::cout << rows << " legacy records and " << cells << " readings matched. Maximum absolute difference "
              << maxAbsolute << '\n';
}

} // namespace

int main(int argc, char** argv)
{
    try {
        profileChecks();
        driveChecks();
        systemChecks();
        workshopChecks();
        mechanicalResumeChecks();
        if (argc == 2)
            legacyParity(argv[1]);
        require(argc <= 2, "Powertrain tests accept one optional legacy reference CSV");
        std::cout << "Powertrain checks passed\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "Powertrain check failed. " << e.what() << '\n';
        return 1;
    }
}
