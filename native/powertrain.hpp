#pragma once

#include <array>
#include <cstdint>
#include <optional>
#include <string_view>

namespace df {

enum class EngineFamily { i4, i6, v6, v8, v10, v12, flat12, h16 };

struct TurboSpec {
    double boost = 1.6; // bar above atmosphere
    double lag = 0.42;
    int maxRpm = 119000;
};

struct EngineGeometry {
    EngineFamily family = EngineFamily::v12;
    std::string_view code, name, crank;
    double litres = 3.0;
    int idleRpm = 1800, redlineRpm = 10500, cylinders = 12, bankCount = 2;
    std::array<int, 16> firingOrder{};
    std::array<double, 16> firingAngles{};
    std::array<int, 16> banks{};
    std::array<double, 16> headers{};
    std::array<double, 4> collectors{};
    double intake = 0.194;
    std::array<double, 3> harmonics{};
    int timingTeeth = 17;
    bool voice1989 = false;
};

struct EngineRules {
    bool turboAllowed = false, turboMandatory = false, refuelling = true;
    double naturalLitres = 3.0;
    int fuelLitres = 0;
    std::optional<double> boostCap; // gauge pressure in bar
    [[nodiscard]] int tank(bool turbo) const;
};

struct PowertrainSpec {
    EngineGeometry engine;
    double powerWatts = 440 * 745.7, massKg = 600.0, inertia = 760.0;
    double load = 1.0, dragCoefficient = 0.52;
    double idleRpm = 1800.0, redlineRpm = 10500.0;
    // Index by forward gear. Neutral is zero and reverse has its own speed.
    std::array<double, 8> speeds{0.0, 29.0, 41.0, 54.0, 67.0, 82.0};
    double reverseSpeed = 12.0, shiftSeconds = 0.105;
    int gears = 5, year = 1967, carNumber = 7;
    bool paddles = false, standalone = false;
    std::optional<TurboSpec> turbo;
    double turboFatigue = 1.0, supplierWear = 1.0;
    EngineRules rules;
    double peakHorsepower() const {
        return powerWatts*(turbo?1.+.30*turbo->boost:1.)/745.7;
    }
};

[[nodiscard]] EngineGeometry engineGeometry(EngineFamily family);
[[nodiscard]] EngineRules engineRules(int year);
[[nodiscard]] PowertrainSpec performance1989(int number, double spread = 0.5);
[[nodiscard]] PowertrainSpec historicalPowertrain(
    int year, EngineFamily family, double powerWatts = 440 * 745.7, bool turbo = false,
    double supplierPower = 1.0, double supplierWear = 1.0);
[[nodiscard]] PowertrainSpec historicalPowertrainFor(
    int year, int team, bool worksTurbo, double powerWatts = 440 * 745.7);

struct GearSetup {
    std::array<int, 6> ratios{379, 268, 204, 164, 134};
    int count = 5, finalDrive = 330, power = 30, coast = 15, preload = 40;
    int mode = 1, bite = 50;
    bool paddles = false;
    [[nodiscard]] static GearSetup factory(int count = 5);
    [[nodiscard]] std::array<double, 8> speeds() const;
    bool operator==(const GearSetup&) const = default;
};

struct CoolingSetup { int radiator = 1, opening = 75, oil = 1; };
struct OilSetup { int grade = 1, capacity = 10, pump = 1, scavenge = 1; };
struct EngineTune { int cam = 0, compression = 0, friction = 0, mixture = 0, ignition = 0; };
struct LaunchPlan { int style = 1, rpm = 5000, bite = 50; };
enum class LaunchLane { clean, dirty, centre };

struct LaunchConditions {
    std::uint64_t seed = 0;
    int driverIndex = 0;
    LaunchLane lane = LaunchLane::centre;
    double water = 0.0, aggression = 0.6, scatter = 0.015, familiarity = 1.0;
    bool manual = false, explicitPlan = false;
};

struct PowertrainSetup {
    std::optional<GearSetup> gearbox;
    CoolingSetup cooling;
    OilSetup oil;
    EngineTune tune;
    LaunchPlan launch;
    double startingFuel = 30.0; // game tank divisions, 0 to 30
    double courseLength = 3780.0;
    int raceLaps = 0;
    int fuelMap = 1, engineMode = 1, mixtureTrim = 0, ignitionTrim = 0;
    int tank = 0, pumpMode = 0, plugGrade = 1, batterySize = 1, electricalMode = 0;
    int hydraulicMode = 0;
    double driverSkill = 0.75;
    bool oilSave = false, steeringAssist = false, failures = true;
    // Unspecified equipment follows the legacy standalone or GP weekend fit.
    std::optional<bool> systems, clutch, fuel;
};

[[nodiscard]] double fuelCalibration(const PowertrainSetup& setup);

enum class PowertrainFault {
    none, clutch, gearbox, driveshaft, differential, overheating, oilFailure, coolantLoss,
    oilPump, engineSeizure, block, pistons, rings, rods, crankshaft, valves, headGasket,
    plugs, ignition, fuelPump, starvation, outOfFuel, battery, alternator, wiring, hydraulics, brakePressure
};
[[nodiscard]] std::string_view faultName(PowertrainFault fault);

enum class PowertrainService {
    clutch, gearbox, driveshaft, differential, cooling, oil, oilPump, bearings, block, pistons,
    rings, rods, crankshaft, valves, headGasket, engine, plugs, ignition, fuelPump, battery, alternator,
    hydraulicFluid, hydraulicLines, hydraulicPump
};

struct TurboState {
    double speed = 0.0, pressure = 0.0, gate = 0.0, flutter = 0.0, throttle = 0.0, stress = 0.0;
    void advance(const TurboSpec& spec, double dt, double rev, double pedal, double damage, double limit = 1.0);
    [[nodiscard]] double boost(const TurboSpec& spec) const { return pressure * spec.boost; }
    [[nodiscard]] double rpm(const TurboSpec& spec) const { return speed * spec.maxRpm; }
};

enum class ClutchEvent { none, stalled, restarted, falseNeutral, grinding, hot, lostGear, failure };

struct ClutchState {
    std::uint32_t seed = 0x42c0ffee, misses = 0;
    int lost = 0, retry = 0;
    double ambient = 20.0, temperature = 20.0, wear = 0.0, shaft = 0.0, differential = 0.0;
    double eventTime = 0.0, restart = 0.0, bog = 0.0, slip = 0.0, engagement = 0.0;
    double throttle = 0.0, grind = 0.0, sync = 0.0;
    bool active = false, stalled = false;
    ClutchEvent event = ClutchEvent::none;
    PowertrainFault failure = PowertrainFault::none;
};

struct CoolingState {
    double coolant = 85.0, oil = 90.0, airflow = 0.0, wake = 0.0, damage = 0.0;
    double blockage = 0.0, level = 1.0, exposure = 0.0;
    bool protectedMode = false, warning = false;
    PowertrainFault failure = PowertrainFault::none;
};

struct OilState {
    double litres = 10.0, pressure = 2.1, required = 1.05, cold = 0.0;
    double starvation = 0.0, bearingWear = 0.0, pumpWear = 0.0, surge = 0.0, leak = 0.0;
    bool warning = false, protectedMode = false;
    PowertrainFault failure = PowertrainFault::none;
};

enum class EnginePart { pistons, rings, rods, crankshaft, valves, headGasket };
enum class WearCause {
    none, mileage, boreScuff, pistonHeat, knock, oilFilmLoss, blowBy, overrev, highRevs, boostLoad,
    journalWear, torqueFatigue, valveFloat, exhaustHeat, coolantHeat, supplier, plugPreignition,
    plugDetonation
};

struct EngineLifeState {
    std::array<double, 6> wear{};
    std::array<WearCause, 6> cause{};
    double block = 0.0, kilometres = 0.0, seconds = 0.0;
    unsigned overrevs = 0;
    bool overLimit = false;
};

struct CombustionReading {
    int rpm = 0;
    double load = 0.0, boost = 0.0, afr = 0.0, advance = 0.0, target = 0.0;
    double efficiency = 1.0, knock = 0.0, power = 1.0, fuel = 1.0, heat = 1.0, wear = 1.0;
};
[[nodiscard]] CombustionReading solveCombustion(double rpm, double redline, double load, double boost,
                                               double coolant, int coarse, int mixture, int ignition,
                                               int compression = 0);

struct PlugState {
    double temperature = 280.0, wear = 0.0, fouling = 0.0, damage = 0.0;
    double knock = 0.0, preignition = 0.0;
    unsigned misses = 0;
};

struct IgnitionState {
    std::array<PlugState, 16> plugs{};
    std::uint32_t tick = 0, cutMask = 0;
    double coil = 0.0, distributor = 0.0, wiring = 0.0;
    double power = 1.0, misfire = 0.0, knock = 0.0, preignition = 0.0;
    int warning = 0;
};

struct EngineUnitState {
    EngineLifeState life;
    IgnitionState ignition;
    EngineTune tune;
    double bearings = 0.0, pump = 0.0;
    int cylinders = 0, plugGrade = 1;
    [[nodiscard]] double severity() const;
    [[nodiscard]] double lifeKm() const;
    [[nodiscard]] PowertrainFault failure() const;
};

struct DynoPoint {
    int rpm = 0;
    double horsepower = 0.0, newtonMetres = 0.0, fuelKgPerHour = 0.0;
    double coolant = 0.0, oil = 0.0, boost = 0.0;
    CombustionReading charge;
};

enum class DynoWarning { none, temperatureLimit, knockLimit, torqueLimit };

struct DynoReport {
    std::array<DynoPoint, 25> points{};
    double wear = 0.0;
    DynoWarning warning = DynoWarning::none;
    [[nodiscard]] const DynoPoint& peakPower() const;
    [[nodiscard]] const DynoPoint& peakTorque() const;
};

[[nodiscard]] DynoReport runDyno(const PowertrainSpec& engine, const EngineTune& tune,
                                 int mode = 1, double wear = 1.0);

struct DeliveryState {
    double wear = 0.0, reserveWear = 0.0;
    bool backup = false, running = true;
    double pressure = 2.5, target = 2.5, temperature = 22.0;
    double pickup = 1.0, collector = 1.0, side = 0.0, fore = 0.0;
    double lateralSpeed = 0.0, foreSpeed = 0.0, cavitation = 0.0;
    double starvation = 0.0, peak = 0.0, delay = 0.0, quiet = 0.0;
    std::uint32_t tick = 0, cutMask = 0;
    int warning = 0;
};

enum class ElectricalWarning { none, lowVoltage, overvoltage, flatBattery, brokenBelt, alternator,
                               wiring, beltSlip, noCharge };

struct ElectricalState {
    double health = 1.0, wear = 0.0, belt = 0.0, regulator = 0.0, wiring = 0.0;
    double charge = 1.0, temperature = 22.0, alternatorTemp = 22.0, voltage = 12.8;
    double output = 0.0, load = 0.0, rpm = 0.0, slip = 0.0, blackout = 0.0, quiet = 0.0;
    bool cranking = false;
    ElectricalWarning warning = ElectricalWarning::none;
    unsigned tick = 0;
};

enum class HydraulicWarning { none, frontLeak, rearLeak, frontPressure, rearPressure, fluidLow,
                             hot, pump, lowPressure, pressureLost, supplyLeak, clutchLeak, pumpWear,
                             accumulatorWear, contamination };
enum class HydraulicImpact { front, rear, side };

struct HydraulicState {
    double fluid = 1.0, leak = 0.0, wear = 0.0, accumulator = 0.0, contamination = 0.0;
    std::array<double, 2> brakeFluid{1.0, 1.0}, brakeLeak{};
    double temperature = 22.0, reserve = 0.0, pressure = 0.0, flow = 0.0, relief = 0.0;
    double actuation = 0.0, rpm = 0.0, rate = 0.0, pedal = 0.0;
    std::array<double, 2> brakePressure{}, brakeRate{}, brakeFactor{1.0, 1.0};
    double clutchFactor = 1.0, lost = 0.0, quiet = 0.0;
    HydraulicWarning warning = HydraulicWarning::none;
    unsigned tick = 0;
};

struct LaunchState {
    LaunchPlan plan;
    bool armed = false, jump = false, stalled = false, bogged = false;
    double reaction = 0.0, nerves = 0.0, grip = 1.0, spin = 0.0, time100 = 0.0;
};

struct PowertrainState {
    int gear = 1;
    double rpm = 1800.0, shift = 0.0; // legacy common crank RPM scale
    double gearWear = 0.0, diffScrub = 0.0, fuel = 30.0, fuelDuty = 1.0;
    double thermalTime = 0.0, deliveryTime = 0.05 - 1.0 / 120.0, steeringDraw = 0.0;
    double throttle = 0.0;
    bool holding = false;
    PowertrainFault failure = PowertrainFault::none;
    ClutchState clutch;
    TurboState turbo;
    CoolingState cooling;
    OilState oil;
    EngineLifeState life;
    std::optional<CombustionReading> combustion;
    IgnitionState ignition;
    DeliveryState delivery;
    ElectricalState electrical;
    HydraulicState hydraulics;
    LaunchState launch;
};

struct PowertrainInput {
    double dt = 1.0 / 120.0;
    double speed = 0.0, throttle = 0.0, brake = 0.0;
    double wheelspin = 0.0, longitudinalG = 0.0, lateralG = 0.0;
    double ambient = 20.0, wake = 0.0, rain = 0.0;
    double driveFactor = 1.0, buildDrive = 1.0, wearFactor = 1.0, fatigue = 0.0;
    double driverExperience = 0.75, steeringFlow = 0.0, brakeBias = 0.60;
    double driverRisk = 0.0, raceSeconds = 0.0;
    int pace = 1, shift = 0;
    std::optional<int> requestedGear;
    std::optional<double> groundSpeed;
    bool autoGearbox = false, inPit = false, pitLane = false, parade = false, manualLaunch = false;
    // When true, finishStep receives the post-integration speed and G forces.
    bool deferSampling = false;
    bool suspendStint = false;
};

struct PowertrainOutput {
    int gear = 1;
    double drive = 0.0, rpm = 1800.0, commonRpm = 1800.0, fuelKg = 0.0;
    double fuel = 30.0, massDelta = 0.0, coolingDrag = 0.0, boost = 0.0;
    double throttle = 0.0, startGrip = 1.0, steeringAssist = 1.0;
    std::array<double, 2> brakeFactor{1.0, 1.0};
    bool holding = false, stalled = false;
    PowertrainFault failure = PowertrainFault::none;
};

class Powertrain {
public:
    explicit Powertrain(PowertrainSpec spec = historicalPowertrain(1967, EngineFamily::v12),
                        const PowertrainSetup& setup = {}, std::uint32_t seed = 0x42c0ffee,
                        double ambient = 20.0);

    PowertrainSpec spec;
    PowertrainState state;
    [[nodiscard]] const PowertrainSetup& setup() const { return setup_; }
    void configure(const PowertrainSetup& setup);
    void resetMotion();
    void service(PowertrainService part, double ambient = 20.0);
    void refuel(double target);
    void hydraulicImpact(HydraulicImpact end, double severity);
    void installHydraulics(const HydraulicState& circuit) {
        state.hydraulics=circuit;
        refreshHydraulics();
    }
    void armLaunch(double reaction, double nerves, double grip);
    void prepareLaunch(const LaunchConditions& conditions);
    void parade(double speed,double laps,double ambient,double rain,bool thermalSample);
    [[nodiscard]] EngineUnitState captureEngine() const;
    void installEngine(const EngineUnitState& engine, bool newOuting = true);
    [[nodiscard]] double gearSpeed(int gear) const;
    [[nodiscard]] int gearCount() const;
    [[nodiscard]] bool hasPaddles() const;
    [[nodiscard]] double displayRpm() const;
    [[nodiscard]] double fuelKg() const;
    [[nodiscard]] double massDelta() const;
    [[nodiscard]] double coolingDrag() const;
    [[nodiscard]] double boost() const;
    [[nodiscard]] bool selectGear(int target, const PowertrainInput& input);
    [[nodiscard]] PowertrainOutput advance(const PowertrainInput& input);
    void finishStep(const PowertrainInput& input);
    [[nodiscard]] std::array<double, 2> differential(double drive, double speed, double leftGrip,
                                                      double rightGrip, double yawRate, double halfTrack);

private:
    friend DynoReport runDyno(const PowertrainSpec&, const EngineTune&, int, double);
    PowertrainSetup setup_{};
    std::array<double, 8> gearSpeeds_{};
    [[nodiscard]] bool hasSystems() const;
    [[nodiscard]] bool hasClutch() const;
    [[nodiscard]] bool hasFuel() const;
    [[nodiscard]] double shiftSeconds() const;
    [[nodiscard]] double boostFactor() const;
    [[nodiscard]] double coolingPower() const;
    [[nodiscard]] double oilPower() const;
    [[nodiscard]] double oilRpmLimit() const;
    [[nodiscard]] double alternatorPower(double watts) const;
    [[nodiscard]] double fuelPower() const;
    [[nodiscard]] double shaftDrive(const PowertrainInput& input, double startRpm);
    void compressor(const PowertrainInput& input, double throttle);
    void advanceClutch(const PowertrainInput& input);
    [[nodiscard]] bool clutchFailed();
    [[nodiscard]] double clutchEngage(const PowertrainInput& input, double ratio, double startRpm);
    [[nodiscard]] double clutchWork(const PowertrainInput& input, double force, double rev);
    void advanceCooling(const PowertrainInput& input, double dt, int pace, double throttle);
    void advanceOil(const PowertrainInput& input, double dt, int pace, double throttle);
    void advanceLife(const PowertrainInput& input, double dt, int pace, double throttle, bool fluidFeedback = true);
    void advanceIgnition(const PowertrainInput& input, double dt, double throttle);
    void advanceDelivery(const PowertrainInput& input, double dt, double throttle);
    void advanceElectrical(const PowertrainInput& input, double dt, double throttle);
    void advanceHydraulics(const PowertrainInput& input, double dt);
    void updateCoolingWarnings();
    void updateOilWarnings();
    void refreshHydraulics();
    void updateFailure();
};

} // namespace df
