#include "powertrain.hpp"
#include "random_stream.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <numbers>
#include <stdexcept>
#include <string>

namespace df {
namespace {

constexpr double fuelCapacity = 30.0;
constexpr double kilogramPerFuelUnit = 1.8;
constexpr double thermalStep = 0.1;
constexpr double deliveryStep = 0.05;
constexpr int hydraulicPowerYear = 1986;
constexpr int steeringAssistYear = 1991;
constexpr double pressurePumps[] = {0.82, 1.0, 1.15};
constexpr double mapFuel[] = {0.89, 1.0, 1.11};
constexpr double mapPower[] = {0.92, 1.0, 1.038};
constexpr double enginePower[] = {0.85, 1.0, 1.03, 1.06};
constexpr double engineWear[] = {0.50, 1.0, 1.65, 3.0};
constexpr double mixtureHeat[] = {0.93, 1.0, 1.09};

double unit(double value)
{
    return std::clamp(value, 0.0, 1.0);
}

double square(double value)
{
    return value * value;
}

double cube(double value)
{
    return value * value * value;
}

double approach(double value, double target, double step)
{
    return value + std::clamp(target - value, -step, step);
}

double relax(double value, double target, double dt, double timeConstant)
{
    return value + (target - value) * (1.0 - std::exp(-dt / timeConstant));
}

double roundEven(double value)
{
    const double lower = std::floor(value);
    const double fraction = value - lower;
    return lower + (fraction > 0.5 || (fraction == 0.5 && std::fmod(lower, 2.0) != 0.0));
}

bool stepped(int value, int low, int high, int step = 1)
{
    return low <= value && value <= high && (value - low) % step == 0;
}

bool finiteBetween(double value, double low, double high)
{
    return low <= value && value <= high;
}

int partIndex(EnginePart part)
{
    return static_cast<int>(part);
}

struct TurboDevelopment {
    double pressure, lag, power, fatigue;
};

constexpr TurboDevelopment development[] = {
    {1.00, 1.05, 0.91, 1.80}, {1.15, 0.96, 0.92, 1.68}, {1.35, 0.74, 0.93, 1.55},
    {1.50, 0.69, 0.94, 1.45}, {1.70, 0.62, 0.95, 1.34}, {1.95, 0.56, 0.96, 1.26},
    {2.20, 0.52, 0.97, 1.18}, {2.45, 0.48, 0.98, 1.13}, {2.75, 0.45, 0.99, 1.09},
    {3.00, 0.42, 1.03, 1.06}, {3.00, 0.38, 1.00, 1.03}, {1.50, 0.30, 1.00, 1.00},
};

struct AdelaideReference {
    double powerPs, mass, wheelbase, gridSeconds;
    EngineFamily family;
    int idle, redline;
    double headerScale;
    std::array<double, 2> collectors;
    double intake;
};

using enum EngineFamily;
constexpr AdelaideReference adelaide[] = {
    {669, 500, 2920, 77.791, v10, 2500, 13000, 1.13, {0.49, 0.53}, 0.148},
    {659, 505, 2830, 78.313, v12, 2400, 13200, 0.87, {0.59, 0.60}, 0.170},
    {634, 500, 2851, 77.762, v8,  2100, 12300, 0.81, {0.625, 0.59}, 0.162},
    {618, 500, 2895, 79.392, v8,  2100, 11500, 0.94, {0.795, 0.73}, 0.198},
    {618, 500, 2794, 78.750, v8,  2100, 12500, 0.84, {0.67, 0.64}, 0.184},
    {603, 500, 2819, 79.309, v8,  2100, 11200, 0.93, {0.77, 0.73}, 0.214},
    {603, 500, 2845, 79.599, v8,  2100, 11200, 0.89, {0.72, 0.69}, 0.201},
    {618, 500, 2794, 79.269, v8,  2100, 12500, 0.80, {0.61, 0.65}, 0.172},
    {603, 500, 2927, 77.623, v8,  2100, 11200, 0.96, {0.81, 0.76}, 0.226},
    {603, 505, 2850, 80.073, v8,  2100, 11200, 0.91, {0.74, 0.78}, 0.208},
    {603, 500, 2921, 78.828, v8,  2100, 11200, 0.86, {0.68, 0.71}, 0.192},
    {608, 500, 2850, 79.568, v12, 2400, 12600, 0.94, {0.65, 0.68}, 0.190},
    {685, 500, 2895, 76.665, v10, 2500, 13000, 1.13 * 0.98, {0.49, 0.52}, 0.152},
};

constexpr double adelaideMean(double AdelaideReference::*field)
{
    double result = 0.0;
    for (const auto& row : adelaide)
        result += row.*field;
    return result / std::size(adelaide);
}

double fuelScale(const PowertrainSpec& spec, int raceLaps)
{
    if (spec.rules.refuelling || raceLaps <= 0)
        return 1.0;
    const int litres = spec.rules.tank(spec.turbo.has_value());
    const double nominal = litres == 220 ? 175.0 : litres == 195 ? 167.0 : litres == 150 ? 137.0 : 80.0;
    return fuelCapacity * nominal / ((litres ? litres : 100) * raceLaps);
}

double fuelMass(const PowertrainSpec& spec, double fuel, int raceLaps)
{
    const int litres = spec.rules.refuelling || raceLaps <= 0 ? 0 : spec.rules.tank(spec.turbo.has_value());
    return fuel * kilogramPerFuelUnit * (litres ? litres / 220.0 : 1.0);
}

double tuneTorque(const EngineTune& tune, double rev)
{
    const double timing = 0.10 * (std::clamp(rev, 0.5, 1.0) - 0.75);
    return 1.0 + tune.cam * timing + tune.compression * 0.020 + tune.friction * 0.009;
}

double tuneWear(const EngineTune& tune)
{
    return 1.0 + tune.cam * 0.07 + tune.compression * 0.13 + tune.friction * 0.11;
}

double tuneFuel(const EngineTune& tune, int trim)
{
    const double hardware = 1.0 + tune.cam * 0.006 + tune.compression * 0.025 - tune.friction * 0.017;
    return hardware * (1.0 + (tune.mixture + trim) * 0.03);
}

double tuneHeat(const EngineTune& tune)
{
    return 1.0 + tune.cam * 0.02 + tune.compression * 0.08 - tune.friction * 0.025;
}

double partExcess(double wear)
{
    return std::max(0.0, wear - 0.30) / 0.70;
}

double internalsPower(const EngineLifeState& life)
{
    if (*std::max_element(life.wear.begin(), life.wear.end()) >= 1.0)
        return 0.0;
    constexpr double weights[] = {0.27, 0.22, 0.07, 0.10, 0.24, 0.18};
    double loss = 0.0;
    for (std::size_t i = 0; i < life.wear.size(); ++i)
        loss += weights[i] * partExcess(life.wear[i]);
    return std::max(0.45, 1.0 - loss);
}

double oilParasitic(const OilSetup& setup, const OilState& oil)
{
    return 0.005 * (setup.pump - 1) + 0.003 * (setup.scavenge - 1)
           + 0.004 * (setup.grade - 1) + 0.022 * oil.cold;
}

double plugWear(const IgnitionState& ignition, int cylinders)
{
    double wear = 0.0;
    for (int i = 0; i < cylinders; ++i)
        wear = std::max({wear, ignition.plugs[i].wear, ignition.plugs[i].fouling});
    return wear;
}

void updateIgnitionPower(IgnitionState& ignition, int cylinders)
{
    double available = 0.0;
    for (int i = 0; i < cylinders; ++i) {
        const auto& plug = ignition.plugs[i];
        const auto bit = std::uint32_t{1} << i;
        if (ignition.coil >= 1.0 || ignition.distributor >= 1.0 || plug.wear >= 1.0 || plug.damage >= 1.0)
            ignition.cutMask |= bit;
        else if (!(ignition.cutMask & bit))
            available += 1.0 - 0.5 * plug.damage;
    }
    ignition.power = available / cylinders;
}

PowertrainFault internalsFailure(const EngineLifeState& life)
{
    using enum PowertrainFault;
    constexpr PowertrainFault failures[] = {pistons, rings, rods, crankshaft, valves, headGasket};
    const auto found = std::find_if(life.wear.begin(), life.wear.end(), [](double wear) { return wear >= 1.0; });
    if (found != life.wear.end())
        return failures[found - life.wear.begin()];
    return none;
}

PowertrainFault ignitionFailure(const IgnitionState& spark, int cylinders)
{
    if (spark.coil >= 1.0 || spark.distributor >= 1.0)
        return PowertrainFault::ignition;
    if (cylinders > 0 && std::all_of(spark.plugs.begin(), spark.plugs.begin() + cylinders,
        [](const PlugState& plug) { return plug.wear >= 1.0 || plug.damage >= 1.0; }))
        return PowertrainFault::plugs;
    return PowertrainFault::none;
}

double batteryOpenVoltage(const ElectricalState& electrical)
{
    const double knee = unit((0.08 - electrical.charge) / 0.08);
    return 11.95 + 0.85 * electrical.charge - 4.8 * knee - 0.8 * (1.0 - electrical.health);
}

double starterSpeed(const ElectricalState& electrical)
{
    if (electrical.charge < 0.006 || electrical.health <= 0.05)
        return 0.0;
    return unit((electrical.voltage - 8.0) / 2.0);
}

void report(ClutchState& clutch, ClutchEvent event, double duration = 2.0)
{
    clutch.event = event;
    clutch.eventTime = duration;
}

double clutchFade(const ClutchState& clutch)
{
    return unit((clutch.temperature - 300.0) / 250.0);
}

} // namespace

double fuelCalibration(const PowertrainSetup& setup)
{
    return tuneFuel(setup.tune, setup.mixtureTrim);
}

EngineGeometry engineGeometry(EngineFamily family)
{
    EngineGeometry engine;
    engine.family = family;
    switch (family) {
    case i4:
        engine = {family, "I4", "Inline-4", "180°", 2.0, 1200, 9400, 4, 1,
                  {1, 3, 4, 2}, {}, {}, {0.91, 0.82, 0.79, 0.94}, {0.92}, 0.276,
                  {0.24, 0.88, 0.13}, 19};
        break;
    case i6:
        engine = {family, "I6", "Inline-6", "120°", 3.0, 1300, 8500, 6, 1,
                  {1, 5, 3, 6, 2, 4}, {}, {}, {1.01, 0.94, 0.89, 0.88, 0.93, 1.02}, {1.06},
                  0.314, {0.16, 0.19, 0.67}, 21};
        break;
    case v6:
        engine = {family, "V6", "V6", "90° odd-fire", 2.4, 1500, 11200, 6, 2,
                  {1, 4, 3, 6, 2, 5}, {0, 90, 240, 330, 480, 570}, {0, 0, 0, 1, 1, 1},
                  {0.74, 0.62, 0.71, 0.67, 0.58, 0.65}, {0.81, 0.76}, 0.218,
                  {0.68, 0.29, 0.53}, 16};
        return engine;
    case v8:
        engine = {family, "V8", "V8", "Cross-plane", 3.0, 1450, 9800, 8, 2,
                  {1, 8, 4, 3, 6, 5, 7, 2}, {}, {0, 1, 0, 1, 0, 1, 0, 1},
                  {0.92, 0.81, 0.78, 0.71, 0.74, 0.76, 0.84, 0.91}, {0.95, 0.89}, 0.246,
                  {0.52, 0.61, 0.29}, 18};
        break;
    case v10:
        engine = {family, "V10", "V10", "72°", 3.0, 2500, 15500, 10, 2,
                  {1, 6, 5, 10, 2, 7, 3, 8, 4, 9}, {}, {0, 0, 0, 0, 0, 1, 1, 1, 1, 1},
                  {0.55, 0.49, 0.47, 0.50, 0.54, 0.54, 0.48, 0.48, 0.51, 0.56},
                  {0.49, 0.53}, 0.148, {0.23, 0.38, 0.54}, 23};
        break;
    case v12:
        engine = {family, "V12", "V12", "60°", 3.0, 1800, 10500, 12, 2,
                  {1, 7, 5, 11, 3, 9, 6, 12, 2, 8, 4, 10}, {}, {0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1},
                  {0.70, 0.67, 0.64, 0.74, 0.65, 0.76, 0.79, 0.82, 0.67, 0.78, 0.73, 0.70},
                  {0.705, 0.752}, 0.194, {0.41, 0.28, 0.53}, 17};
        break;
    case flat12:
        engine = {family, "F12", "Flat-12", "180° shared", 3.0, 1900, 12200, 12, 2,
                  {1, 9, 5, 7, 3, 11, 6, 10, 2, 12, 4, 8}, {}, {0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1},
                  {0.96, 0.90, 0.83, 0.77, 0.72, 0.66, 0.93, 0.86, 0.84, 0.78, 0.69, 0.65},
                  {0.60, 0.58}, 0.166, {0.19, 0.32, 0.73}, 20};
        break;
    case h16:
        engine = {family, "H16", "H16", "Twin geared", 3.0, 2050, 10800, 16, 4,
                  {1, 9, 6, 14, 4, 12, 7, 15, 2, 10, 5, 13, 3, 11, 8, 16}, {},
                  {0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3},
                  {0.88, 0.74, 0.80, 0.90, 0.85, 0.76, 0.72, 0.87,
                   0.61, 0.56, 0.49, 0.65, 0.66, 0.54, 0.53, 0.63},
                  {0.87, 0.79, 0.57, 0.61}, 0.182, {0.62, 0.41, 0.35}, 22};
        break;
    default:
        throw std::invalid_argument("Unknown engine family");
    }
    for (int i = 0; i < engine.cylinders; ++i)
        engine.firingAngles[i] = i * 720.0 / engine.cylinders;
    return engine;
}

int EngineRules::tank(bool turbo) const
{
    return fuelLitres == 150 && !turbo ? 0 : fuelLitres;
}

EngineRules engineRules(int year)
{
    if (year < 1947)
        throw std::invalid_argument("Year outside the GP1 calendar");
    EngineRules rules;
    rules.turboAllowed = year >= 1977 && year < 1989;
    rules.turboMandatory = year == 1986;
    rules.naturalLitres = year >= 1987 && year <= 1994 ? 3.5 : 3.0;
    rules.refuelling = year < 1984 || year > 1993;
    if (year == 1984 || year == 1985)
        rules.fuelLitres = 220;
    else if (year == 1986 || year == 1987)
        rules.fuelLitres = 195;
    else if (year == 1988)
        rules.fuelLitres = 150;
    if (year == 1987 || year == 1988)
        rules.boostCap = year == 1987 ? 3.0 : 1.5;
    return rules;
}

PowertrainSpec performance1989(int number, double spread)
{
    if (number < 7 || number > 32 || !finiteBetween(spread, 0.0, 1.0))
        throw std::invalid_argument("Invalid DF-89 car number or performance spread");
    constexpr double powerMean = adelaideMean(&AdelaideReference::powerPs);
    constexpr double massMean = adelaideMean(&AdelaideReference::mass);
    constexpr double wheelbaseMean = adelaideMean(&AdelaideReference::wheelbase);
    constexpr double gridMean = adelaideMean(&AdelaideReference::gridSeconds);
    const auto team = (number - 7) / 2;
    const auto& row = adelaide[team];
    const double power = powerMean + spread * (row.powerPs - powerMean);
    const double mass = massMean + spread * (row.mass - massMean) + 75.0;
    const double length = 1.0 + spread * (row.wheelbase / wheelbaseMean - 1.0);
    const double pace = spread * (gridMean - row.gridSeconds - 0.01 * (row.powerPs - powerMean));
    const double scale = std::cbrt(power / powerMean * 0.75 / (0.75 - 0.006 * pace));
    PowertrainSpec spec;
    spec.standalone = true;
    spec.year = 1989;
    spec.carNumber = number;
    spec.rules = engineRules(spec.year);
    spec.engine = engineGeometry(row.family);
    spec.engine.voice1989 = true;
    spec.engine.litres = 3.5;
    spec.engine.idleRpm = row.idle;
    spec.engine.redlineRpm = row.redline;
    spec.idleRpm = row.idle;
    spec.redlineRpm = row.redline;
    if (row.family == v8) {
        spec.engine.crank = "Flat-plane";
        spec.engine.firingOrder = {1, 8, 3, 6, 7, 2, 5, 4};
        spec.engine.harmonics = {0.33, 0.67, 0.37};
    } else if (row.family == v12) {
        spec.engine.headers = {0.73, 0.71, 0.69, 0.73, 0.70, 0.75, 0.76, 0.77, 0.70, 0.75, 0.74, 0.71};
    }
    for (auto& header : spec.engine.headers)
        header *= row.headerScale;
    spec.engine.collectors = {row.collectors[0], row.collectors[1]};
    spec.engine.intake = row.intake;
    spec.powerWatts = power * 735.49875;
    spec.massKg = mass;
    spec.inertia = 720.0 * (mass / 580.0) * square(length);
    spec.load = 1.0 + 0.030 * pace;
    spec.dragCoefficient = 0.75 - 0.006 * pace;
    spec.paddles = team == 1;
    spec.gears = spec.paddles ? 7 : 6;
    spec.speeds = spec.paddles ? std::array{0.0, 31.0, 43.0, 54.0, 63.0, 71.0, 78.0, 88.0}
                              : std::array{0.0, 31.0, 43.0, 54.0, 65.0, 75.0, 88.0, 0.0};
    for (auto& speed : spec.speeds)
        speed *= scale;
    spec.shiftSeconds = 0.105 - (spec.paddles ? 0.050 * spread : 0.0);
    return spec;
}

PowertrainSpec historicalPowertrain(int year, EngineFamily family, double powerWatts, bool turbo,
                                    double supplierPower, double supplierWear)
{
    PowertrainSpec spec;
    spec.year = year;
    spec.rules = engineRules(year);
    if ((turbo && !spec.rules.turboAllowed) || (!turbo && spec.rules.turboMandatory))
        throw std::invalid_argument("Induction conflicts with the selected year");
    if (!std::isfinite(powerWatts) || powerWatts <= 0.0 || !std::isfinite(supplierPower)
        || supplierPower <= 0.0 || !std::isfinite(supplierWear) || supplierWear <= 0.0)
        throw std::invalid_argument("Invalid engine output or supplier balance");
    spec.engine = engineGeometry(family);
    spec.supplierWear = supplierWear;
    spec.powerWatts = powerWatts * supplierPower;
    if (turbo) {
        const auto& row = development[year - 1977];
        spec.turbo = TurboSpec{std::min(row.pressure, spec.rules.boostCap.value_or(row.pressure)),
                               row.lag, 119000};
        spec.turboFatigue = row.fatigue;
        spec.powerWatts *= row.power;
        spec.engine.litres = 1.5;
    } else {
        spec.engine.litres = spec.rules.naturalLitres;
        spec.powerWatts *= spec.engine.litres == 3.5 ? 1.055 : 1.0;
        spec.engine.voice1989 = year == 1989;
        if (spec.engine.voice1989) {
            spec.idleRpm = spec.engine.idleRpm;
            spec.redlineRpm = spec.engine.redlineRpm;
        }
    }
    return spec;
}

PowertrainSpec historicalPowertrainFor(int year, int team, bool worksTurbo, double powerWatts)
{
    if (team < 0 || team > 2)
        throw std::invalid_argument("Unknown GP1 constructor");
    const EngineRules rules = engineRules(year);
    if ((worksTurbo && !rules.turboAllowed) || (!worksTurbo && rules.turboMandatory))
        throw std::invalid_argument("Induction conflicts with the selected year");
    const bool turbo = team == 0 ? worksTurbo : team == 1 ? rules.turboAllowed : year >= 1982 && year <= 1986;
    const EngineFamily standard[] = {v12, v8, i6};
    const EngineFamily threePointFive[] = {v8, v10, v8};
    const EngineFamily family = turbo ? (team == 2 ? i4 : v6)
        : (rules.naturalLitres == 3.5 ? threePointFive[team] : standard[team]);
    auto spec = historicalPowertrain(year, family, powerWatts, turbo);
    spec.carNumber = 7 + 2 * team;
    if (year == 1989 && team == 2) {
        for (auto& header : spec.engine.headers)
            header *= 0.92;
        spec.engine.collectors = {0.86, 0.83};
        spec.engine.intake = 0.224;
    }
    return spec;
}

GearSetup GearSetup::factory(int count)
{
    GearSetup setup;
    setup.count = count;
    switch (count) {
    case 4: setup.ratios = {379, 247, 176, 134}; break;
    case 5: break;
    case 6: setup.ratios = {404, 306, 240, 194, 160, 134}; break;
    default: throw std::invalid_argument("Unknown gearbox");
    }
    return setup;
}

std::array<double, 8> GearSetup::speeds() const
{
    if (!stepped(count, 4, 6) || !stepped(finalDrive, 270, 460))
        throw std::invalid_argument("Invalid gearbox");
    constexpr int calibratedRatios[] = {379, 268, 204, 164, 134};
    constexpr double calibratedSpeeds[] = {29, 41, 54, 67, 82};
    constexpr double wheel = 2.0 * std::numbers::pi * 0.33 * 10500.0 / 60.0;
    std::array<double, 8> result{};
    for (int i = 0; i < count; ++i) {
        if (!stepped(ratios[i], 65, 550) || (i > 0 && ratios[i - 1] - ratios[i] < 5))
            throw std::invalid_argument("Use four to six descending gearbox ratios");
        const auto found = std::find(std::begin(calibratedRatios), std::end(calibratedRatios), ratios[i]);
        result[i + 1] = found == std::end(calibratedRatios)
            ? wheel * 10000.0 / (ratios[i] * finalDrive)
            : calibratedSpeeds[found - std::begin(calibratedRatios)] * 330.0 / finalDrive;
    }
    return result;
}

std::string_view faultName(PowertrainFault fault)
{
    using enum PowertrainFault;
    switch (fault) {
    case none: return "";
    case clutch: return "Clutch failure";
    case gearbox: return "Gearbox failure";
    case driveshaft: return "Driveshaft failure";
    case differential: return "Differential failure";
    case overheating: return "Overheating";
    case oilFailure: return "Oil failure";
    case coolantLoss: return "Coolant loss";
    case oilPump: return "Oil pump failure";
    case engineSeizure: return "Engine seizure";
    case block: return "Engine failure";
    case pistons: return "Piston seizure";
    case rings: return "Broken piston ring";
    case rods: return "Thrown rod";
    case crankshaft: return "Crankshaft fracture";
    case valves: return "Dropped valve";
    case headGasket: return "Blown head gasket";
    case plugs: return "No firing cylinders";
    case ignition: return "Ignition failure";
    case fuelPump: return "Fuel pump failure";
    case starvation: return "Fuel starvation";
    case outOfFuel: return "Out of fuel";
    case battery: return "Starter failure";
    case alternator: return "Electrical failure";
    case wiring: return "Wiring fault";
    case hydraulics: return "Hydraulic failure";
    case brakePressure: return "Brake circuit failure";
    }
    return "";
}

double EngineUnitState::severity() const
{
    const double internal = *std::max_element(life.wear.begin(), life.wear.end());
    const double spark = std::max({ignition.coil, ignition.distributor, ignition.wiring,
                                  plugWear(ignition, std::clamp(cylinders, 0, 16))});
    return std::max({internal, bearings, pump, life.block, spark});
}

double EngineUnitState::lifeKm() const
{
    return 340.0 * (1.0 - severity()) / tuneWear(tune);
}

PowertrainFault EngineUnitState::failure() const
{
    using enum PowertrainFault;
    if (const auto failed = internalsFailure(life); failed != none)
        return failed;
    if (pump >= 1.0)
        return oilPump;
    if (bearings >= 1.0)
        return engineSeizure;
    if (life.block >= 1.0)
        return block;
    return ignitionFailure(this->ignition, std::clamp(cylinders, 0, 16));
}

CombustionReading solveCombustion(double rpm, double redline, double load, double boost, double coolant,
                                  int coarse, int mixture, int ignition, int compression)
{
    if (!stepped(coarse, 0, 2) || !stepped(mixture, -4, 4) || !stepped(ignition, -4, 4)
        || !stepped(compression, -2, 2) || !finiteBetween(redline, 1.0, 100000.0)
        || !finiteBetween(rpm, 0.0, 200000.0))
        throw std::invalid_argument("Invalid combustion inputs");
    const double rev = std::clamp(rpm / redline, 0.0, 1.1);
    const double gas = unit(load);
    const double pressure = gas * boost;
    const double hot = std::max(0.0, coolant - 98.0);
    const double delta = 0.03 * mixture;
    const double fuel = 1.0 + delta;
    const double afr = (14.7 - 1.05 * gas - 0.20 * pressure) / (mapFuel[coarse] * fuel);
    const double base = 12.0 + 22.0 * rev + 7.0 * (1.0 - gas) - 2.1 * pressure - 0.6 * compression;
    const double margin = 0.7 + 1.5 * rev;
    const double advance = base - margin + 2.0 * ignition;
    const double target = base + (1 - coarse) * 1.6 - 13.0 * delta;
    const double error = advance - target;
    const double stockError = -margin - (1 - coarse) * 1.6;
    const double limit = 3.7 - 0.55 * pressure - 0.45 * compression - 0.12 * hot;
    const double marginLeft = std::max(0.0, limit - 0.7 * (1 - coarse));
    const double excess = 2.0 * ignition - marginLeft - 18.0 * delta;
    const double knock = std::min(1.0, square(gas) * std::max(0.0, excess) / 4.0);
    const double fill = 1.0 + (0.39 + 0.47 * (1 - coarse) + 0.12 * gas) * delta - 4.8 * square(delta);
    const double phasing = 1.0 - 0.00165 * square(error);
    const double reference = 1.0 - 0.00165 * square(stockError);
    const double baseEfficiency = (0.94 - 0.025 * square(rev)) * mapPower[coarse] / mapFuel[coarse];
    const double efficiency = baseEfficiency * fill / fuel * phasing * (1.0 - 0.09 * knock);
    const double power = mixture || ignition ? fuel * efficiency / (baseEfficiency * reference) : 1.0;
    const double heat = mixture || ignition
        ? 1.0 + gas * (0.002 * (square(error) - square(stockError)) - 1.15 * delta) + 0.24 * knock : 1.0;
    const double wear = 1.0 + gas * (0.04 * std::max(0, ignition) + 0.8 * std::abs(delta))
                        + 2.8 * square(knock);
    return {static_cast<int>(roundEven(rpm)), gas, boost, afr, advance, target, efficiency,
            knock, power, fuel, heat, wear};
}

void TurboState::advance(const TurboSpec& spec, double dt, double rev, double pedal, double damage, double limit)
{
    const auto substeps = std::max(1, static_cast<int>(std::ceil(dt / 0.004)));
    const double seconds = dt / substeps;
    const double turbineFlow = std::pow(std::max(0.0, (rev - 0.08) / 0.92), 0.82);
    const double drive = turbineFlow * std::pow(pedal, 0.76) * (1.0 - 0.58 * damage);
    const double headFactor = std::pow(3.0 / spec.boost, 0.35);
    for (int i = 0; i < substeps; ++i) {
        const double command = unit((pressure / limit - 0.89) * 7.4);
        gate = relax(gate, command, seconds, 0.035);
        const double target = 0.055 + 1.48 * drive * (1.0 - 0.68 * gate);
        const double inertia = target > speed ? spec.lag : 0.15 + spec.lag * 0.47;
        speed = std::min(1.0, relax(speed, target, seconds, inertia));
        const double drop = std::max(0.0, throttle - pedal);
        throttle = pedal;
        flutter *= std::exp(-seconds * (3.25 + 15.0 * pedal));
        flutter = std::min(1.0, flutter + 1.45 * drop * std::max(0.0, pressure - 0.10));
        const double head = std::min(1.0, headFactor * std::max(0.0, (square(speed) - 0.04) / 0.96));
        const double supply = std::min(limit, head) * (0.10 + 0.90 * pedal) * (1.0 - 0.42 * flutter);
        pressure = relax(pressure, supply, seconds, 0.052);
    }
    stress = relax(stress, boost(spec) * pedal, dt, 1.6);
}

const DynoPoint& DynoReport::peakPower() const
{
    return *std::max_element(points.begin(), points.end(),
        [](const DynoPoint& a, const DynoPoint& b) { return a.horsepower < b.horsepower; });
}

const DynoPoint& DynoReport::peakTorque() const
{
    return *std::max_element(points.begin(), points.end(),
        [](const DynoPoint& a, const DynoPoint& b) { return a.newtonMetres < b.newtonMetres; });
}

DynoReport runDyno(const PowertrainSpec& engine, const EngineTune& tune, int mode, double wear)
{
    if (!stepped(mode, 0, 3) || !finiteBetween(wear, 1e-6, 10.0)
        || !finiteBetween(engine.powerWatts, 1.0, 2000.0 * 745.7))
        throw std::invalid_argument("Invalid dynamometer inputs");
    auto testSpec = engine;
    testSpec.turboFatigue = testSpec.supplierWear = 1.0;
    PowertrainSetup setup;
    setup.systems = true;
    setup.fuel = setup.clutch = false;
    setup.tune = tune;
    setup.engineMode = mode;
    Powertrain rig(testSpec, setup);
    PowertrainInput input;
    input.speed = 32.0;
    input.wearFactor = wear;
    DynoReport report;
    const double baseHp = engine.powerWatts / 745.7;
    const int redline = engine.engine.redlineRpm;
    const int start = std::max(engine.engine.idleRpm, static_cast<int>(roundEven(redline * 0.2)));
    for (std::size_t i = 0; i < report.points.size(); ++i) {
        const int rpm = start + static_cast<int>(roundEven((redline - start) * static_cast<double>(i) / 24.0));
        const double rev = static_cast<double>(rpm) / redline;
        rig.state.rpm = rev * 10500.0;
        double boost = 0.0;
        CombustionReading charge;
        for (int sample = 0; sample < 10; ++sample) {
            if (engine.turbo)
                rig.state.turbo.advance(*engine.turbo, thermalStep, rev, 1.0, 0.0);
            boost = rig.boost();
            charge = solveCombustion(rpm, redline, 1.0, boost, rig.state.cooling.coolant, 1,
                                     tune.mixture, tune.ignition, tune.compression);
            rig.state.combustion = charge;
            rig.advanceLife(input, thermalStep, 1, 1.0, false);
            rig.advanceCooling(input, thermalStep, 1, 1.0);
        }
        const double stock = baseHp * (0.45 + 0.635 * std::sin(std::min(rev, 1.0) * 2.09)) * rev;
        const double gain = tuneTorque(tune, rev) * charge.power;
        const double hp = stock * gain * enginePower[mode] * rig.boostFactor() * rig.coolingPower()
                          * internalsPower(rig.state.life);
        const double nm = hp * 745.7 * 60.0 / (2.0 * std::numbers::pi * rpm);
        const double kgKwh = 0.30 + 0.16 * square(rev - 0.75);
        const double fuel = stock * 0.7457 * kgKwh * tuneFuel(tune, 0) * (1.0 + 0.25 * boost);
        const auto& cool = rig.state.cooling;
        report.points[i] = {rpm, hp, nm, fuel, cool.coolant, cool.oil, boost, charge};
        if (report.warning == DynoWarning::none) {
            if (cool.coolant >= 110.0 || cool.oil >= 140.0)
                report.warning = DynoWarning::temperatureLimit;
            else if (charge.knock >= 0.30)
                report.warning = DynoWarning::knockLimit;
            else if (gain * std::max(1.0, enginePower[mode]) > 1.10)
                report.warning = DynoWarning::torqueLimit;
        }
    }
    report.wear = *std::max_element(rig.state.life.wear.begin(), rig.state.life.wear.end());
    return report;
}

Powertrain::Powertrain(PowertrainSpec specification, const PowertrainSetup& settings,
                       std::uint32_t seed, double ambient)
    : spec(specification)
{
    if (!stepped(spec.gears, 4, 7) || !finiteBetween(spec.reverseSpeed, 1.0, 100.0)
        || !finiteBetween(spec.shiftSeconds, 0.001, 1.0) || !stepped(spec.engine.cylinders, 4, 16)
        || !finiteBetween(spec.powerWatts, 1.0, 3e6) || !finiteBetween(spec.massKg, 1.0, 3000.0)
        || !finiteBetween(spec.idleRpm, 1.0, spec.redlineRpm))
        throw std::invalid_argument("Invalid powertrain specification");
    for (int gear = 1; gear <= spec.gears; ++gear) {
        if (!finiteBetween(spec.speeds[gear], spec.speeds[gear - 1] + 0.01, 400.0))
            throw std::invalid_argument("Invalid factory gearbox ratios");
    }
    if (spec.turbo && (!finiteBetween(spec.turbo->boost, 0.4, 3.0)
        || !finiteBetween(spec.turbo->lag, 0.1, 1.2) || !stepped(spec.turbo->maxRpm, 1, 180000)))
        throw std::invalid_argument("Invalid turbocharger specification");
    state.clutch.seed = seed;
    state.clutch.ambient = state.clutch.temperature = ambient;
    state.cooling.coolant = std::max(85.0, ambient);
    state.cooling.oil = std::max(90.0, ambient);
    configure(settings);
    state.fuel = setup_.startingFuel;
    state.oil.litres = setup_.oil.capacity;
    state.oil.pressure = 2.1 * pressurePumps[setup_.oil.pump];
    state.hydraulics.reserve = spec.year >= hydraulicPowerYear ? 1.0 : 0.0;
    state.fuelDuty = spec.turbo ? 1.0 + 0.25 * 0.12 * spec.turbo->boost * (setup_.fuelMap == 0 ? 0.65 : 1.0) : 1.0;
    refreshHydraulics();
    updateFailure();
}

void Powertrain::configure(const PowertrainSetup& settings)
{
    auto speeds = spec.speeds;
    if (settings.gearbox) {
        const auto& gearbox = *settings.gearbox;
        speeds = gearbox.speeds();
        if ((gearbox.count == 6 && spec.year < 1977) || (gearbox.paddles && spec.year < 1989)
            || !stepped(gearbox.power, 0, 100, 5) || !stepped(gearbox.coast, 0, 100, 5)
            || !stepped(gearbox.preload, 0, 200, 10) || !stepped(gearbox.mode, 0, 2)
            || !stepped(gearbox.bite, 30, 70, 5))
            throw std::invalid_argument("Invalid transmission setting for this year");
    }
    const auto& cooling = settings.cooling;
    const auto& oil = settings.oil;
    const auto& tune = settings.tune;
    const auto& launch = settings.launch;
    if (!stepped(cooling.radiator, 0, 2) || !stepped(cooling.oil, 0, 2)
        || !stepped(cooling.opening, 40, 100, 5) || !stepped(oil.grade, 0, 2)
        || !stepped(oil.capacity, 8, 12) || !stepped(oil.pump, 0, 2) || !stepped(oil.scavenge, 0, 2)
        || !stepped(tune.cam, -2, 2) || !stepped(tune.compression, -2, 2) || !stepped(tune.friction, -2, 2)
        || !stepped(tune.mixture, -2, 2) || !stepped(tune.ignition, -2, 2)
        || !stepped(settings.mixtureTrim, -2, 2) || !stepped(settings.ignitionTrim, -2, 2)
        || !stepped(launch.style, 0, 2) || !stepped(launch.rpm, 3000, 8500, 250)
        || !stepped(launch.bite, 30, 70, 5) || !stepped(settings.fuelMap, 0, 2)
        || !stepped(settings.engineMode, 0, 3) || !stepped(settings.tank, 0, 2)
        || !stepped(settings.pumpMode, 0, 2) || !stepped(settings.plugGrade, 0, 2)
        || !stepped(settings.batterySize, 0, 2) || !stepped(settings.electricalMode, 0, 2)
        || !stepped(settings.hydraulicMode, 0, spec.year >= hydraulicPowerYear ? 2 : 1)
        || !finiteBetween(settings.startingFuel, 0.0, fuelCapacity) || !std::isfinite(settings.courseLength)
        || settings.courseLength <= 0.0 || settings.raceLaps < 0 || !finiteBetween(settings.driverSkill, 0.0, 1.0))
        throw std::invalid_argument("Invalid powertrain setup");

    const bool changedGearbox = setup_.gearbox != settings.gearbox;
    const bool pumpChanged = setup_.pumpMode != settings.pumpMode;
    const bool isolate = setup_.electricalMode != settings.electricalMode && settings.electricalMode == 2;
    const bool isolateHydraulics = setup_.hydraulicMode != settings.hydraulicMode && settings.hydraulicMode == 2;
    setup_ = settings;
    gearSpeeds_ = speeds;
    state.gear = std::min(state.gear, gearCount());
    if (changedGearbox)
        state.shift = std::min(state.shift, shiftSeconds());
    if (state.clutch.retry > gearCount())
        state.clutch.retry = 0;
    if (state.clutch.lost > gearCount())
        state.clutch.lost = 0;
    if (pumpChanged) {
        auto& pump = state.delivery;
        pump.delay = 0.0;
        if (setup_.pumpMode != 1)
            pump.backup = setup_.pumpMode == 2;
        pump.running = (pump.backup ? pump.reserveWear : pump.wear) < 1.0;
    }
    if (isolate) {
        auto& electrical = state.electrical;
        electrical.output = 0.0;
        electrical.voltage = std::min(electrical.voltage, batteryOpenVoltage(electrical));
    }
    if (isolateHydraulics)
        state.hydraulics.flow = state.hydraulics.relief = 0.0;
    updateOilWarnings();
}

bool Powertrain::hasSystems() const { return setup_.systems.value_or(!spec.standalone); }
bool Powertrain::hasClutch() const { return setup_.clutch.value_or(!spec.standalone || setup_.gearbox.has_value()); }
bool Powertrain::hasFuel() const { return setup_.fuel.value_or(!spec.standalone); }

int Powertrain::gearCount() const
{
    return setup_.gearbox ? setup_.gearbox->count : spec.gears;
}

bool Powertrain::hasPaddles() const
{
    return setup_.gearbox ? setup_.gearbox->paddles : spec.paddles;
}

double Powertrain::gearSpeed(int gear) const
{
    if (gear == -1)
        return spec.reverseSpeed;
    return gear >= 0 && gear <= gearCount() ? gearSpeeds_[gear] : 0.0;
}

double Powertrain::shiftSeconds() const
{
    if (setup_.gearbox)
        return setup_.gearbox->paddles ? 0.055 : 0.105;
    return spec.shiftSeconds;
}

double Powertrain::displayRpm() const
{
    if (!spec.engine.voice1989 || state.rpm <= 0.0)
        return state.rpm;
    const double fraction = unit((state.rpm - 1800.0) / (10500.0 - 1800.0));
    return spec.idleRpm + fraction * (spec.redlineRpm - spec.idleRpm);
}

double Powertrain::fuelKg() const
{
    return hasFuel() ? fuelMass(spec, state.fuel, setup_.raceLaps) : 0.0;
}

double Powertrain::massDelta() const
{
    const double referenceFuel = hasFuel() && spec.standalone ? fuelMass(spec, fuelCapacity, setup_.raceLaps) : 0.0;
    const double fuel = fuelKg() - referenceFuel;
    if (!hasSystems())
        return fuel;
    constexpr double batteryMass[] = {-2.0, 0.0, 3.0};
    return fuel + 0.85 * (roundEven(2.0 * state.oil.litres) / 2.0 - 10.0)
           + 2.0 * setup_.tank + batteryMass[setup_.batterySize];
}

double Powertrain::coolingDrag() const
{
    if (!hasSystems())
        return 0.0;
    const auto& cooling = setup_.cooling;
    return 0.012 * (cooling.radiator - 1) + 0.005 * (cooling.oil - 1) + 0.0005 * (cooling.opening - 75);
}

double Powertrain::boost() const
{
    return spec.turbo ? state.turbo.boost(*spec.turbo) : 0.0;
}

double Powertrain::boostFactor() const { return 1.0 + 0.30 * boost(); }

double Powertrain::coolingPower() const
{
    const auto& cooling = state.cooling;
    if (cooling.failure != PowertrainFault::none)
        return 0.0;
    if (!cooling.protectedMode)
        return 1.0;
    const double excess = std::max({0.0, cooling.coolant - 110.0, cooling.oil - 140.0});
    return std::max(0.45, 0.86 - 0.012 * excess);
}

double Powertrain::oilPower() const
{
    if (state.oil.failure != PowertrainFault::none)
        return 0.0;
    const double load = state.oil.protectedMode ? 0.70 : setup_.oilSave ? 0.90 : 1.0;
    return load * (1.0 - oilParasitic(setup_.oil, state.oil)
                   - 0.30 * std::max(0.0, state.oil.bearingWear - 0.08));
}

double Powertrain::oilRpmLimit() const
{
    return state.oil.protectedMode ? 0.75 : setup_.oilSave ? 0.85 : 1.0;
}

double Powertrain::alternatorPower(double watts) const
{
    const auto& electrical = state.electrical;
    if (electrical.blackout >= 1.5)
        return 0.0;
    const double extra = std::max(0.0, electrical.output * electrical.voltage / 0.62 - 440.0);
    return (setup_.electricalMode == 1 ? 0.975 : 1.0) * (1.0 - std::min(0.08, extra / std::max(1.0, watts)));
}

double Powertrain::fuelPower() const
{
    return std::max(0.0, 1.0 - state.delivery.starvation * 1.12);
}

void Powertrain::resetMotion()
{
    state.gear = 1;
    state.rpm = state.clutch.stalled ? 0.0 : 1800.0;
    state.shift = state.diffScrub = state.throttle = 0.0;
    state.combustion.reset();
    state.clutch.slip = state.clutch.engagement = state.clutch.bog = state.clutch.sync = 0.0;
    state.clutch.retry = 0;
    state.holding = false;
    state.launch = {};
}

void Powertrain::refuel(double target)
{
    if ((!spec.rules.refuelling && setup_.raceLaps > 0) || !hasFuel() || !std::isfinite(target))
        return;
    state.fuel = std::max(state.fuel, std::clamp(target, 0.0, fuelCapacity));
    updateFailure();
}

void Powertrain::armLaunch(double reaction, double nerves, double grip)
{
    if (!finiteBetween(reaction, -0.125, 0.6) || !finiteBetween(nerves, 0.0, 1.0)
        || !finiteBetween(grip, 0.9, 1.05))
        throw std::invalid_argument("Invalid launch settings");
    state.launch = {};
    state.launch.plan = setup_.launch;
    state.launch.armed = true;
    state.launch.reaction = roundEven(reaction * 120.0) / 120.0;
    state.launch.nerves = nerves;
    state.launch.grip = grip;
}

void Powertrain::parade(double speed,double laps,double ambient,double rain,bool thermalSample)
{
    const int style=state.launch.plan.style;
    state.rpm=std::max(1800.,10500.*std::min(.91,speed/gearSpeed(1)));
    if (hasFuel()) {
        const double rate=std::array{.28,.34,.42}.at(style);
        state.fuel=std::max(0.,state.fuel-laps*rate*fuelScale(spec,setup_.raceLaps));
    }
    if (!thermalSample || !hasSystems()) return;
    PowertrainInput input;
    input.parade=true;input.suspendStint=true;input.dt=thermalStep;
    input.ambient=ambient;input.rain=rain;input.speed=speed;input.raceSeconds=-3;
    const bool failures=setup_.failures;
    setup_.failures=false;
    state.holding=false;
    finishStep(input);
    setup_.failures=failures;
}

void Powertrain::prepareLaunch(const LaunchConditions& conditions)
{
    if (conditions.driverIndex < 0 || !finiteBetween(conditions.water, 0.0, 1.0)
        || !finiteBetween(conditions.aggression, 0.0, 1.0) || !finiteBetween(conditions.scatter, 0.0, 1.0)
        || !finiteBetween(conditions.familiarity, 0.0, 2.0))
        throw std::invalid_argument("Invalid grid launch inputs");
    const double dryGrip = conditions.lane == LaunchLane::clean ? 1.015
                         : conditions.lane == LaunchLane::dirty ? 0.945 : 1.0;
    const double grip = std::lerp(dryGrip, 1.0, unit(conditions.water * 1.35));
    LaunchPlan plan = setup_.launch;
    if (!conditions.explicitPlan) {
        plan.style = 1;
        if (conditions.driverIndex >= 2)
            plan.style = conditions.water > 0.3 || conditions.aggression < 0.45 ? 0
                       : conditions.aggression >= 0.8 ? 2 : 1;
        constexpr int startRevs[] = {4000, 5000, 5750};
        plan.rpm = conditions.water < 0.25 ? startRevs[plan.style] : 4000;
        plan.bite = setup_.gearbox ? setup_.gearbox->bite : 50;
    }

    RandomStream rng("launch/" + std::to_string(conditions.seed) + "/" + std::to_string(conditions.driverIndex));
    const double nerves = unit(rng.uniform(0.0, 0.36) + 0.62 * (1.0 - setup_.driverSkill)
                              + 8.0 * conditions.scatter - 18.0 * (conditions.familiarity - 1.0));
    constexpr double reaction[] = {0.235, 0.145, 0.075};
    double delay = reaction[plan.style] + nerves * rng.uniform(0.06, 0.24);
    if (plan.style == 2 && rng.unit() < 0.012 + 0.065 * square(nerves))
        delay = -(8.0 + rng.below(8)) / 120.0;
    if (conditions.manual)
        delay = 0.0;
    armLaunch(delay, nerves, grip);
    state.launch.plan = plan;
}

EngineUnitState Powertrain::captureEngine() const
{
    EngineUnitState engine{state.life, state.ignition, setup_.tune, state.oil.bearingWear, state.oil.pumpWear,
                           spec.engine.cylinders, setup_.plugGrade};
    if (state.cooling.failure == PowertrainFault::overheating || state.cooling.failure == PowertrainFault::oilFailure)
        engine.life.block = 1.0;
    return engine;
}

void Powertrain::installEngine(const EngineUnitState& engine, bool newOuting)
{
    const auto validWear = [](double wear) { return finiteBetween(wear, 0.0, 1.0); };
    if (!validWear(engine.bearings) || !validWear(engine.pump) || !validWear(engine.life.block)
        || !std::all_of(engine.life.wear.begin(), engine.life.wear.end(), validWear)
        || !std::isfinite(engine.life.kilometres) || engine.life.kilometres < 0.0
        || !std::isfinite(engine.life.seconds) || engine.life.seconds < 0.0)
        throw std::invalid_argument("Invalid engine wear record");
    auto fitted = setup_;
    const bool compatibleSpark = engine.cylinders == spec.engine.cylinders;
    fitted.tune = engine.tune;
    if (compatibleSpark)
        fitted.plugGrade = engine.plugGrade;
    configure(fitted);
    state.life = engine.life;
    state.oil.bearingWear = engine.bearings;
    state.oil.pumpWear = engine.pump;
    state.ignition = compatibleSpark ? engine.ignition : IgnitionState{};
    if (newOuting) {
        state.life.overLimit = false;
        state.ignition.cutMask = 0;
        state.ignition.warning = 0;
        state.ignition.misfire = state.ignition.knock = state.ignition.preignition = 0.0;
        for (auto& plug : state.ignition.plugs) {
            plug.temperature = 280.0;
            plug.knock = plug.preignition = 0.0;
        }
    }
    updateIgnitionPower(state.ignition, spec.engine.cylinders);
    state.oil.failure = engine.pump >= 1.0 ? PowertrainFault::oilPump
                      : engine.bearings >= 1.0 ? PowertrainFault::engineSeizure : PowertrainFault::none;
    if (state.oil.failure == PowertrainFault::oilPump)
        state.oil.pressure = 0.0;
    updateOilWarnings();
    updateFailure();
}

bool Powertrain::selectGear(int target, const PowertrainInput& input)
{
    auto& clutch = state.clutch;
    if (target == state.gear || target < -1 || target > gearCount()
        || (hasClutch() && (clutch.retry || clutch.failure != PowertrainFault::none
                            || (target == clutch.lost && target != 0))))
        return false;
    const double speed = input.speed * (target < 0 ? -1 : 1);
    if (target && (speed < -1.5 || speed > 1.10 * gearSpeed(target)))
        return false;
    const int old = state.gear;
    if (!hasClutch()) {
        state.gear = target;
        state.shift = shiftSeconds();
        return true;
    }

    constexpr double haste[] = {1.24, 1.0, 0.81};
    const int mode = setup_.gearbox ? setup_.gearbox->mode : 1;
    const double skill = setup_.driverSkill;
    const bool paddle = hasPaddles();
    double duration = shiftSeconds() * haste[mode] * (1.0 + (0.75 - skill) * (paddle ? 0.12 : 0.42));
    duration *= 1.0 + input.fatigue * (paddle ? 0.08 : 0.32);
    if (hasSystems()) {
        auto& hydraulics = state.hydraulics;
        const bool gentle = setup_.hydraulicMode == 1;
        hydraulics.actuation = 1.0;
        if (spec.year >= hydraulicPowerYear) {
            const double storage = 1.0 - 0.85 * hydraulics.accumulator;
            hydraulics.reserve = unit(hydraulics.reserve - (paddle ? 0.105 : 0.065)
                                       * (gentle ? 0.65 : 1.0) / storage);
        }
        refreshHydraulics();
        duration *= (gentle ? 1.12 : 1.0) * (1.0 + (1.0 - hydraulics.clutchFactor) * (paddle ? 2.4 : 1.2));
    }
    const bool rushed = state.shift > 0.0;
    state.gear = target;
    state.shift = duration;
    clutch.slip = clutch.engagement = clutch.sync = clutch.bog = 0.0;
    if (old <= 0 || target <= 0 || clutch.stalled)
        return true;

    const double ratio = input.speed / gearSpeed(target);
    const double gap = std::abs(state.rpm / 10500.0 - ratio);
    double accuracy = (paddle ? 0.97 : 0.63 + 0.34 * skill) * (mode == 2 ? 0.90 : 1.0);
    if (hasSystems())
        accuracy *= state.hydraulics.clutchFactor;
    accuracy *= 1.0 - input.fatigue * (paddle ? 0.035 : 0.17);
    clutch.sync = std::min(1.0, gap * (1.0 - accuracy));
    if (!setup_.failures)
        return true;

    const double shock = target < old ? std::max(0.0, ratio - 0.96) : 0.0;
    const double load = clutch.throttle * boostFactor();
    const double abuse = shock * 2.0 + 0.24 * rushed + clutch.sync * load;
    clutch.shaft = std::min(1.0, clutch.shaft + square(abuse) * 0.025 * input.wearFactor);
    state.gearWear = std::min(1.0, state.gearWear + 0.45 * shock);
    if (clutchFailed())
        return true;
    const double wear = std::max(0.0, std::max(clutch.wear, state.gearWear) - 0.35);
    double risk = 0.28 * square(wear) + 0.06 * clutchFade(clutch) + 0.08 * rushed + shock * 0.9;
    if (mode == 2)
        risk += (0.003 + 0.013 * load) * (1.1 - skill) + clutch.sync * 0.025;
    risk += 0.025 * square(input.fatigue) * (1.15 - 0.65 * input.driverExperience);
    constexpr double modeRisk[] = {0.45, 1.0, 1.45};
    risk *= modeRisk[mode] * (1.4 - 0.8 * skill) * (paddle ? 0.17 : 1.0);
    const auto strip = [&] {
        clutch.lost = target;
        clutch.retry = old;
        state.gear = 0;
        clutch.grind = 1.0;
        state.shift = 0.48;
        report(clutch, ClutchEvent::lostGear);
    };
    if (state.gearWear >= 0.72 && !clutch.lost && shock > 0.045) {
        strip();
    } else if (risk > 0.0) {
        clutch.seed = 1664525U * clutch.seed + 1013904223U;
        if (clutch.seed / 4294967296.0 < risk) {
            ++clutch.misses;
            clutch.grind = std::min(1.0, 0.48 + abuse);
            state.gearWear = std::min(1.0, state.gearWear + 0.025 * clutch.grind * input.wearFactor);
            if (clutchFailed())
                return true;
            if (state.gearWear >= 0.72 && !clutch.lost) {
                strip();
            } else {
                clutch.retry = target;
                state.gear = 0;
                state.shift = 0.30 + 0.25 * (1.0 - skill);
                report(clutch, ClutchEvent::falseNeutral, state.shift);
            }
        }
    }
    return true;
}

bool Powertrain::clutchFailed()
{
    auto& clutch = state.clutch;
    const double wear[] = {clutch.wear, state.gearWear, clutch.shaft, clutch.differential};
    const PowertrainFault failures[] = {PowertrainFault::clutch, PowertrainFault::gearbox,
                                      PowertrainFault::driveshaft, PowertrainFault::differential};
    for (std::size_t i = 0; setup_.failures && i < std::size(wear); ++i) {
        if (wear[i] < 1.0)
            continue;
        if (clutch.failure != failures[i])
            report(clutch, ClutchEvent::failure);
        clutch.failure = failures[i];
        clutch.engagement = clutch.slip = 0.0;
        return true;
    }
    clutch.failure = PowertrainFault::none;
    return false;
}

void Powertrain::advanceClutch(const PowertrainInput& input)
{
    auto& clutch = state.clutch;
    clutch.active = true;
    clutch.throttle = input.throttle;
    clutch.ambient = input.ambient;
    clutch.temperature = std::lerp(clutch.temperature, clutch.ambient,
                                   unit(input.dt * (0.024 + 0.0013 * std::abs(input.speed))));
    clutch.grind = std::max(0.0, clutch.grind - input.dt * 3.1);
    clutch.eventTime = std::max(0.0, clutch.eventTime - input.dt);
    if (clutchFailed())
        return;
    if (clutch.stalled) {
        const double speedFactor = hasSystems() ? starterSpeed(state.electrical) : 1.0;
        clutch.restart = std::max(0.0, clutch.restart - input.dt * speedFactor);
        if (clutch.restart == 0.0) {
            clutch.stalled = false;
            state.rpm = 1800.0;
            report(clutch, ClutchEvent::restarted, 0.8);
        }
    }
    if (clutch.retry && state.shift == 0.0) {
        const int target = clutch.retry;
        clutch.retry = 0;
        if (input.speed >= -1.5 && input.speed <= 1.10 * gearSpeed(target)) {
            state.gear = target;
            state.shift = shiftSeconds();
            clutch.sync = std::min(1.0, std::abs(state.rpm / 10500.0 - input.speed / gearSpeed(target)) * 0.28);
            if (clutch.event == ClutchEvent::falseNeutral) {
                clutch.grind = 0.58;
                report(clutch, ClutchEvent::grinding, 0.8);
            }
        }
    }
    if (!state.gear || state.shift > 0.0)
        clutch.engagement = clutch.slip = clutch.bog = 0.0;
}

double Powertrain::clutchEngage(const PowertrainInput& input, double ratio, double startRpm)
{
    auto& clutch = state.clutch;
    const int mode = setup_.gearbox ? setup_.gearbox->mode : 1;
    const int point = state.launch.armed ? state.launch.plan.bite : setup_.gearbox ? setup_.gearbox->bite : 50;
    const double bite = (point - 50) / 20.0;
    const double launch = std::max(startRpm, 1800.0 + input.throttle * (1200.0 - 320.0 * bite)) / 10500.0;
    double rev = std::max(ratio, launch);
    double loss = 0.55 * clutchFade(clutch) + std::max(0.0, clutch.wear - 0.52) * 0.9;
    loss = std::min(0.85, input.throttle * loss * boostFactor());
    const double capacity = (1.0 - loss) * (1.0 - clutch.sync);
    if (ratio < launch) {
        const double fraction = ratio / launch;
        const double pressure = (0.66 + 0.18 * bite) * std::min(1.0, input.throttle * 3.0);
        const double target = pressure + (1.0 - pressure) * fraction;
        constexpr double rates[] = {0.8, 1.0, 1.22};
        double rate = (5.5 + 2.5 * bite) * rates[mode];
        if (hasSystems())
            rate *= state.hydraulics.clutchFactor;
        clutch.engagement = std::min(target * capacity, clutch.engagement + input.dt * rate);
        const bool bog = ratio < 0.07 && input.throttle > 0.03
                         && (state.gear >= 3 || (bite >= 0.75 && input.throttle < 0.22));
        clutch.bog = bog && setup_.failures ? clutch.bog + input.dt : 0.0;
        if (clutch.bog >= 0.44) {
            clutch.bog = clutch.engagement = clutch.slip = 0.0;
            clutch.stalled = true;
            clutch.restart = 1.5;
            report(clutch, ClutchEvent::stalled, clutch.restart);
            return 0.0;
        }
    } else {
        clutch.engagement = capacity;
        clutch.bog = 0.0;
    }
    rev += std::max(0.0, 1.0 - rev) * loss;
    clutch.slip = clutch.engagement ? std::min(1.0, (rev - ratio) / rev + clutch.sync) : 0.0;
    clutch.sync = std::max(0.0, clutch.sync - input.dt * 1.6);
    return rev;
}

double Powertrain::clutchWork(const PowertrainInput& input, double force, double rev)
{
    auto& clutch = state.clutch;
    force *= clutch.engagement;
    if (clutch.slip > 0.0) {
        const double joules = std::abs(force) * gearSpeed(state.gear) * rev * clutch.slip * input.dt;
        const double old = clutch.temperature;
        clutch.temperature = std::min(1000.0, old + joules / 1250.0);
        if (old < 260.0 && clutch.temperature >= 260.0)
            report(clutch, ClutchEvent::hot);
        if (setup_.failures) {
            clutch.wear = std::min(1.0, clutch.wear + joules / 23e6 * input.wearFactor
                                          * (1.0 + 10.0 * square(clutchFade(clutch))));
        }
    }
    if (setup_.failures && force != 0.0) {
        const double strain = input.dt * input.wearFactor * square(force / 10000.0);
        clutch.shaft = std::min(1.0, clutch.shaft + strain * (0.00008 + 0.0004 * input.wheelspin));
        clutch.differential = std::min(1.0, clutch.differential + strain * (0.00006 + 0.003 * state.diffScrub));
    }
    return clutchFailed() ? 0.0 : force;
}

void Powertrain::compressor(const PowertrainInput& input, double throttle)
{
    if (!spec.turbo)
        return;
    if (state.shift > 0.0 || (hasFuel() && state.fuel <= 0.0) || state.gear <= 0)
        throttle = 0.0;
    if (hasSystems())
        throttle *= fuelPower();
    const double flow = throttle * (2.0 - throttle);
    const double limit = hasSystems() && (state.cooling.protectedMode || state.oil.protectedMode)
        ? 0.55 : setup_.fuelMap == 0 ? 0.65 : 1.0;
    state.turbo.advance(*spec.turbo, input.dt, state.rpm / 10500.0, flow, 1.0 - unit(input.driveFactor), limit);
}

double Powertrain::shaftDrive(const PowertrainInput& input, double startRpm)
{
    state.shift = std::max(0.0, state.shift - input.dt);
    state.combustion.reset();
    const bool clutch = hasClutch();
    if (clutch)
        advanceClutch(input);
    if (clutch && (state.clutch.stalled || state.clutch.failure != PowertrainFault::none)) {
        state.rpm = 0.0;
        compressor(input, 0.0);
        return 0.0;
    }

    const double ceiling = hasSystems() ? oilRpmLimit() : 1.0;
    const double throttle = input.throttle;
    if (!state.gear) {
        const double freeRev = 1800.0 + throttle * (ceiling * 10500.0 - 1800.0);
        state.rpm = approach(state.rpm, freeRev, 17000.0 * input.dt);
        compressor(input, 0.0);
        return 0.0;
    }

    const double direction = state.gear > 0 ? 1.0 : -1.0;
    const double top = gearSpeed(state.gear);
    const double ratio = std::max(input.speed * direction, 0.0) / top;
    if (clutch && state.shift > 0.0) {
        const double matched = std::max(1800.0, ratio * 10500.0);
        const double rate = (28.0 + 20.0 * setup_.driverSkill) * (1.0 - 0.5 * state.clutch.sync);
        state.rpm += (matched - state.rpm) * std::min(1.0, rate * input.dt);
        compressor(input, 0.0);
        return 0.0;
    }

    double rev = clutch ? clutchEngage(input, ratio, startRpm) : std::max(ratio, (1800.0 + 1200.0 * throttle) / 10500.0);
    if (clutch && state.clutch.stalled) {
        state.rpm = 0.0;
        compressor(input, 0.0);
        return 0.0;
    }
    rev += input.wheelspin * 0.17 * std::max(0.0, 1.0 - rev);
    state.rpm += (rev * 10500.0 - state.rpm) * std::min(1.0, 23.0 * input.dt);
    const double limiter = unit((ceiling - ratio) * 60.0);
    compressor(input, throttle * limiter);
    if (state.shift > 0.0)
        return 0.0;

    double torque = (0.45 + 0.635 * std::sin(std::min(rev, 1.0) * 2.09)) * tuneTorque(setup_.tune, rev);
    const int mixture = setup_.tune.mixture + setup_.mixtureTrim;
    const int ignition = setup_.tune.ignition + setup_.ignitionTrim;
    if (mixture || ignition) {
        state.combustion = solveCombustion(rev * 10500.0, 10500.0, throttle * limiter, boost(),
            hasSystems() ? state.cooling.coolant : 90.0, setup_.fuelMap, mixture, ignition, setup_.tune.compression);
        torque *= state.combustion->power;
    }
    const double watts = (hasFuel() && state.fuel <= 0.0) ? 0.0 : spec.powerWatts * mapPower[setup_.fuelMap];
    double force = watts * 0.92 * torque / top;
    if (hasSystems()) {
        force *= coolingPower() * oilPower() * internalsPower(state.life) * enginePower[setup_.engineMode];
        force *= state.ignition.power * fuelPower() * alternatorPower(watts);
        force *= state.life.block >= 1.0 ? 0.0 : 1.0 - 0.52 * std::max(0.0, state.life.block - 0.16);
    }
    if (direction < 0.0) {
        force *= 0.30;
    } else {
        force *= boostFactor();
        if ((!spec.standalone || clutch) && setup_.failures && ratio > 1.0)
            state.gearWear = std::min(1.0, state.gearWear + input.dt * 0.55 * (ratio - 1.0));
        force *= 1.0 - 0.12 * state.gearWear;
    }
    const double overrun = 39000.0 / top * ratio * (1.0 - throttle);
    force = direction * (throttle * force * limiter - overrun);
    return clutch ? clutchWork(input, force, rev) : force;
}

std::array<double, 2> Powertrain::differential(double drive, double speed, double leftGrip,
                                              double rightGrip, double yawRate, double halfTrack)
{
    const double half = 0.5 * drive;
    state.diffScrub = 0.0;
    if (!setup_.gearbox || state.gear <= 0)
        return {half, half};
    const auto& gearbox = *setup_.gearbox;
    const int ramp = drive > 0.0 ? gearbox.power : gearbox.coast;
    const int stock = drive > 0.0 ? 30 : 15;
    double change = std::abs(half) * (ramp - stock) * 0.01 + (gearbox.preload - 40) / 0.33;
    const double weak = std::max(0.0, std::min(leftGrip, rightGrip));
    double left = half;
    double right = half;
    if (half > weak && leftGrip != rightGrip && leftGrip + rightGrip > 0.0) {
        const double imbalance = std::min(half - weak, half * std::abs(leftGrip - rightGrip) / (leftGrip + rightGrip));
        double transfer = 0.0;
        if (change < 0.0) {
            const double base = half * stock * 0.01 + 40.0 / 0.33;
            transfer = imbalance * change / base;
        } else {
            transfer = std::min(imbalance, change);
            change -= transfer;
        }
        const double signedTransfer = leftGrip < rightGrip ? transfer : -transfer;
        left -= signedTransfer;
        right += signedTransfer;
    }
    if (weak == 0.0 || halfTrack <= 0.0)
        return {left, right};
    const double difference = 2.0 * halfTrack * yawRate;
    const double slip = std::clamp(10.0 * difference / std::max(4.0, std::abs(speed)), -1.0, 1.0);
    double bind = slip * change * weak / (std::abs(change) + weak);
    if (change < 0.0) {
        const double rolling = unit(1.0 - half / weak);
        const double bound = rolling * std::abs(yawRate) * (115.0 + 8.0 * std::abs(speed)) / (4.0 * halfTrack);
        bind = std::clamp(bind, -bound, bound);
    }
    state.diffScrub = unit(bind * difference / 1100.0);
    return {left - bind, right + bind};
}

PowertrainOutput Powertrain::advance(const PowertrainInput& raw)
{
    PowertrainInput input = raw;
    if (!finiteBetween(input.dt, 0.0, 1.0) || !std::isfinite(input.speed)
        || !std::isfinite(input.ambient))
        throw std::invalid_argument("Invalid powertrain clock or motion");
    input.throttle = unit(input.throttle);
    input.brake = unit(input.brake);
    input.wheelspin = std::max(0.0, input.wheelspin);
    input.fatigue = unit(input.fatigue);
    input.driverExperience = unit(input.driverExperience);
    auto& launch = state.launch;
    auto& clutch = state.clutch;
    const double age = input.raceSeconds - launch.reaction;
    double startRpm = 0.0;
    double startGrip = 1.0;
    double drive = 0.0;
    state.holding = launch.armed && age < -1e-9;
    if (input.inPit || input.pitLane) {
        input.throttle = 0.0;
        compressor(input, 0.0);
        clutch.temperature = std::lerp(clutch.temperature, input.ambient, unit(input.dt * 0.024));
        clutch.grind = std::max(0.0, clutch.grind - input.dt * 3.1);
        clutch.eventTime = std::max(0.0, clutch.eventTime - input.dt);
    } else if (state.holding) {
        // The starter signal uses time zero. Hold the bearing open while the
        // engine runs up to the driver or engineer's launch target.
        const double countdown = -input.raceSeconds * 120.0;
        const double tremor = 1.0 + launch.nerves * 0.023 * std::sin(countdown * 0.11 + 1.3 * (spec.carNumber - 7));
        const double target = input.manualLaunch ? 1800.0 + (10500.0 - 1800.0) * input.throttle
                                                : launch.plan.rpm * tremor;
        state.rpm += std::clamp(target - state.rpm, -12000.0 * input.dt, 17000.0 * input.dt);
        clutch.active = true;
        clutch.engagement = clutch.slip = 0.0;
        input.throttle = clutch.throttle = std::max(0.0, (state.rpm - 1800.0) / (10500.0 - 1800.0));
        clutch.temperature = std::lerp(clutch.temperature, input.ambient, unit(input.dt * 0.024));
        clutch.grind = std::max(0.0, clutch.grind - input.dt * 3.1);
        clutch.eventTime = std::max(0.0, clutch.eventTime - input.dt);
        compressor(input, 0.55 * input.throttle);
    } else {
        if (launch.armed && input.raceSeconds < 0.0)
            launch.jump = true;
        if (launch.armed && age < 2.5 && state.gear == 1 && !launch.stalled) {
            constexpr double styleSpin[] = {0.03, 0.10, 0.24};
            constexpr double stylePedal[] = {0.62, 0.76, 0.94};
            constexpr double styleRelief[] = {0.55, 0.40, 0.20};
            const int style = launch.plan.style;
            const double revs = launch.plan.rpm;
            const double bite = (launch.plan.bite - 50) / 20.0;
            startRpm = revs * unit(1.15 - age * (1.04 + 0.31 * bite));
            const double excess = std::max(0.0, input.wheelspin - styleSpin[style]);
            startGrip = (1.0 + (launch.grip - 1.0) * std::max(0.0, 1.0 - age / 2.5)) * (1.0 - 0.22 * excess);
            const double deficit = std::max(0.0, bite) * unit((4250.0 - revs) / 1250.0);
            if (deficit >= 0.50 && age < 0.15 + 0.42 * deficit) {
                launch.bogged = true;
                input.throttle = std::max(0.13, 0.53 - deficit * 0.42);
                startRpm = 0.0;
            } else {
                double pedal = stylePedal[style] + (revs - 5000.0) / 14500.0;
                pedal -= excess * styleRelief[style] * setup_.driverSkill;
                pedal *= (1.0 - unit(input.driverRisk)) * (1.0 - input.brake);
                input.throttle = std::lerp(input.throttle, unit(pedal), unit((2.25 - age) / 0.85));
            }
        }

        if (input.requestedGear) {
            if (selectGear(*input.requestedGear, input))
                input.wheelspin = 0.0;
        } else {
            int change = (input.shift > 0) - (input.shift < 0);
            if (!change && input.autoGearbox && state.shift == 0.0) {
                if (state.gear < 1 || (state.gear < gearCount() && input.speed > 0.96 * gearSpeed(state.gear)))
                    change = 1;
                else if (state.gear > 1 && input.speed < 0.82 * gearSpeed(state.gear - 1))
                    change = -1;
            }
            if (change) {
                int target = state.gear + change;
                if (hasClutch() && clutch.lost && target == clutch.lost)
                    target += change;
                if (selectGear(target, input))
                    input.wheelspin = 0.0;
            }
        }
        drive = shaftDrive(input, startRpm) * unit(input.driveFactor) * std::max(0.0, input.buildDrive);
        if (launch.armed)
            launch.stalled |= clutch.stalled;
    }

    state.throttle = input.throttle;
    if (!input.deferSampling)
        finishStep(input);
    else
        updateFailure();
    const bool assisted = hasSystems() && setup_.steeringAssist && spec.year >= steeringAssistYear;
    const double assist = assisted ? unit((state.hydraulics.pressure - 12.0) / 92.0) : 1.0;
    return {state.gear, drive, displayRpm(), state.rpm, fuelKg(), state.fuel, massDelta(),
            coolingDrag(), boost(), state.throttle, startGrip, assist,
            hasSystems() ? state.hydraulics.brakeFactor : std::array{1.0, 1.0},
            state.holding, clutch.stalled, state.failure};
}

void Powertrain::finishStep(const PowertrainInput& input)
{
    if (input.dt <= 0.0)
        return;
    const double dt = input.dt;
    const auto& clutch = state.clutch;
    const double speed = std::max(0.0, input.groundSpeed.value_or(std::abs(input.speed)));
    const bool parked = input.inPit || input.pitLane;
    if (state.launch.armed && input.raceSeconds >= 0.0 && input.raceSeconds <= 12.0 && state.launch.time100 == 0.0) {
        state.launch.spin = std::max(state.launch.spin, unit(input.wheelspin));
        if (input.speed >= 100.0 / 3.6)
            state.launch.time100 = input.raceSeconds;
    }
    const double throttle = state.throttle;
    const bool running = state.rpm >= 900.0 && !clutch.stalled;
    const auto& delivery = state.delivery;
    const int mixture = setup_.fuelMap;
    const double specFuel = fuelCalibration(setup_);
    const double laps = parked || state.holding ? 0.0 : speed * dt / setup_.courseLength;
    const int pace = std::clamp(input.pace, 0, 2);
    if (hasSystems() && !state.holding) {
        ++state.delivery.tick;
        state.deliveryTime += dt;
        while (state.deliveryTime >= deliveryStep - 1e-10) {
            state.deliveryTime = std::max(0.0, state.deliveryTime - deliveryStep);
            advanceDelivery(input, deliveryStep, throttle);
        }
    }
    if (hasFuel() && !input.suspendStint) {
        const double idleRpm = parked ? 1800.0 : state.rpm;
        const double idleBurn = running && state.fuel > 0.0
            ? dt * 0.00045 * (idleRpm / 1800.0) * (1.0 + throttle) * mapFuel[mixture] : 0.0;
        constexpr double rates[] = {0.90, 1.0, 1.065};
        double load = 1.0 + 0.25 * (throttle - 0.22) + 0.12 * (state.rpm / 10000.0 - 0.735);
        if (spec.turbo)
            load *= 1.0 + 0.25 * boost() * state.turbo.throttle;
        double burn = laps * rates[pace] * mapFuel[mixture] * load * fuelScale(spec, setup_.raceLaps);
        if (speed < 4.0 || parked || state.holding)
            burn = std::max(burn, idleBurn);
        if (hasSystems())
            burn *= 1.0 - delivery.starvation;
        state.fuel = std::max(0.0, state.fuel - burn * specFuel);
        state.fuelDuty += std::min(1.0, 2.0 * laps) * (load - state.fuelDuty);
    }

    if (hasSystems()) {
        state.hydraulics.pedal = std::clamp(input.brake, 0.0, 1.5);
        if (!state.holding) {
            state.thermalTime += dt;
            state.steeringDraw += std::max(0.0, input.steeringFlow) * dt;
        }
        while (state.thermalTime >= thermalStep - 1e-10) {
            const double sampledFlow = state.steeringDraw / state.thermalTime;
            state.steeringDraw = std::max(0.0, state.steeringDraw - thermalStep * sampledFlow);
            state.thermalTime = std::max(0.0, state.thermalTime - thermalStep);
            const int enginePace = state.cooling.protectedMode || state.oil.protectedMode || setup_.oilSave ? 0 : pace;
            const double load = input.parade ? 0.36 : throttle;
            PowertrainInput hydraulicInput = input;
            hydraulicInput.steeringFlow = sampledFlow;
            advanceHydraulics(hydraulicInput, thermalStep);
            advanceElectrical(input, thermalStep, load);
            if (setup_.failures)
                advanceIgnition(input, thermalStep, load);
            advanceLife(input, thermalStep, enginePace, load);
            advanceOil(input, thermalStep, enginePace, load);
            advanceCooling(input, thermalStep, enginePace, load);
            if (running) {
                auto& life = state.life;
                life.seconds += thermalStep;
                life.kilometres += std::abs(input.speed) * thermalStep / 1000.0;
                const bool above = state.rpm > 10500.0 * 1.01;
                if (above && !life.overLimit)
                    ++life.overrevs;
                life.overLimit = above;
                if (setup_.failures && !parked) {
                    constexpr double paceLoad[] = {0.64, 1.0, 1.44};
                    const double stress = paceLoad[enginePace] * input.wearFactor
                                          * spec.supplierWear * tuneWear(setup_.tune);
                    const double hot = std::max({0.0, (state.cooling.coolant - 96.0) / 12.0,
                                                (state.cooling.oil - 115.0) / 18.0});
                    const double rate = 0.0065 + 0.015 * square(hot) + 0.04 * square(state.oil.bearingWear);
                    const double lapFraction = thermalStep * std::abs(input.speed) / setup_.courseLength;
                    life.block = unit(life.block + lapFraction * rate * stress * engineWear[setup_.engineMode]);
                }
            } else {
                state.life.overLimit = false;
            }
        }
    } else {
        const double load = throttle * std::min(1.0, state.rpm / 10500.0);
        const double target = 88.0 + 38.0 * load - 12.0 * std::min(1.0, std::abs(input.speed) / 60.0);
        state.cooling.coolant += (target - state.cooling.coolant) * dt / 45.0;
    }
    updateFailure();
}

void Powertrain::updateFailure()
{
    using enum PowertrainFault;
    state.failure = none;
    if (hasClutch() && state.clutch.failure != none)
        state.failure = state.clutch.failure;
    else if (hasFuel() && state.fuel <= 0.0)
        state.failure = outOfFuel;
    else if (hasSystems()) {
        const auto failedPart = internalsFailure(state.life);
        const auto failedIgnition = ignitionFailure(state.ignition, spec.engine.cylinders);
        if (state.cooling.failure != none)
            state.failure = state.cooling.failure;
        else if (state.oil.failure != none)
            state.failure = state.oil.failure;
        else if (failedPart != none)
            state.failure = failedPart;
        else if (state.life.block >= 1.0)
            state.failure = block;
        else if (failedIgnition != none)
            state.failure = failedIgnition;
        else if (state.delivery.wear >= 1.0 && state.delivery.reserveWear >= 1.0)
            state.failure = fuelPump;
        else if (state.electrical.blackout >= 1.5)
            state.failure = state.electrical.cranking ? battery : alternator;
        else if (state.hydraulics.lost >= 1.5)
            state.failure = std::max(state.hydraulics.brakeFactor[0], state.hydraulics.brakeFactor[1]) < 0.10
                ? brakePressure : hydraulics;
    }
}

void Powertrain::service(PowertrainService part, double ambient)
{
    auto& clutchState = state.clutch;
    auto& fluids = state.cooling;
    auto& oilState = state.oil;
    auto& life = state.life;
    auto& spark = state.ignition;
    auto& electrical = state.electrical;
    auto& hydraulics = state.hydraulics;
    const auto clearPart = [&](EnginePart name) {
        life.wear[partIndex(name)] = 0.0;
        life.cause[partIndex(name)] = WearCause::none;
    };
    using enum PowertrainService;
    switch (part) {
    case clutch:
        clutchState.ambient = clutchState.temperature = ambient;
        clutchState.wear = clutchState.slip = clutchState.engagement = clutchState.bog = clutchState.restart = 0.0;
        clutchState.stalled = false;
        break;
    case gearbox:
        clutchState.lost = clutchState.retry = 0;
        clutchState.grind = clutchState.sync = state.gearWear = 0.0;
        break;
    case driveshaft: clutchState.shaft = 0.0; break;
    case differential: clutchState.differential = 0.0; break;
    case cooling:
        fluids.damage = fluids.blockage = fluids.exposure = 0.0;
        fluids.level = 1.0;
        fluids.coolant -= 0.46 * std::max(0.0, fluids.coolant - std::max(ambient, 68.0));
        fluids.oil -= 0.22 * std::max(0.0, fluids.oil - std::max(ambient, 78.0));
        fluids.failure = PowertrainFault::none;
        updateCoolingWarnings();
        break;
    case oil:
        oilState.litres = setup_.oil.capacity;
        oilState.leak = 0.0;
        break;
    case oilPump:
        oilState.pumpWear = 0.0;
        if (oilState.failure == PowertrainFault::oilPump)
            oilState.failure = PowertrainFault::none;
        break;
    case bearings:
        oilState.bearingWear = 0.0;
        if (oilState.failure == PowertrainFault::engineSeizure)
            oilState.failure = PowertrainFault::none;
        break;
    case block: life.block = 0.0; break;
    case pistons:
        clearPart(EnginePart::pistons);
        for (auto& plug : spark.plugs)
            plug.damage = 0.0;
        break;
    case rings: clearPart(EnginePart::rings); break;
    case rods: clearPart(EnginePart::rods); break;
    case crankshaft: clearPart(EnginePart::crankshaft); break;
    case valves: clearPart(EnginePart::valves); break;
    case headGasket: clearPart(EnginePart::headGasket); break;
    case engine:
        life.block = 0.0;
        life.wear.fill(0.0);
        life.cause.fill(WearCause::none);
        oilState.bearingWear = oilState.pumpWear = 0.0;
        oilState.failure = PowertrainFault::none;
        spark = {};
        break;
    case plugs:
        for (auto& plug : spark.plugs) {
            const double damage = plug.damage;
            plug = {};
            plug.damage = damage;
        }
        break;
    case ignition:
        spark.coil = spark.distributor = spark.wiring = 0.0;
        break;
    case fuelPump:
        state.delivery.wear = state.delivery.reserveWear = state.delivery.delay = 0.0;
        state.delivery.backup = setup_.pumpMode == 2;
        state.delivery.running = true;
        break;
    case battery:
        electrical.charge = electrical.health = 1.0;
        electrical.temperature = 22.0;
        electrical.blackout = 0.0;
        electrical.voltage = batteryOpenVoltage(electrical);
        break;
    case alternator:
        electrical.wear = electrical.belt = electrical.regulator = electrical.wiring = electrical.slip = 0.0;
        electrical.alternatorTemp = 30.0;
        if (setup_.electricalMode == 2)
            setup_.electricalMode = 0;
        electrical.voltage = batteryOpenVoltage(electrical);
        break;
    case hydraulicFluid:
    case hydraulicLines:
    case hydraulicPump:
        if (part == hydraulicLines) {
            hydraulics.leak = 0.0;
            hydraulics.brakeLeak = {};
        }
        if (part == hydraulicPump && spec.year >= hydraulicPowerYear) {
            hydraulics.wear = hydraulics.accumulator = 0.0;
            hydraulics.reserve = 1.0;
            if (setup_.hydraulicMode == 2)
                setup_.hydraulicMode = 0;
        }
        hydraulics.fluid = 1.0;
        hydraulics.brakeFluid = {1.0, 1.0};
        hydraulics.brakeRate = hydraulics.brakePressure = {};
        hydraulics.temperature = 25.0;
        hydraulics.contamination = hydraulics.lost = hydraulics.quiet = hydraulics.rate = 0.0;
        hydraulics.warning = HydraulicWarning::none;
        refreshHydraulics();
        break;
    }
    if (part == PowertrainService::clutch || part == gearbox || part == driveshaft || part == differential) {
        clutchState.event = ClutchEvent::none;
        clutchState.eventTime = 0.0;
        (void)clutchFailed();
    } else if (part == plugs || part == ignition || part == pistons) {
        spark.cutMask = 0;
        spark.warning = 0;
        updateIgnitionPower(spark, spec.engine.cylinders);
    } else if (part == PowertrainService::battery || part == alternator) {
        electrical.warning = ElectricalWarning::none;
        electrical.quiet = 0.0;
    }
    updateOilWarnings();
    updateFailure();
}

void Powertrain::updateCoolingWarnings()
{
    auto& cooling = state.cooling;
    if (cooling.coolant >= 110.0 || cooling.oil >= 140.0)
        cooling.protectedMode = true;
    else if (cooling.coolant <= 94.0 && cooling.oil <= 115.0)
        cooling.protectedMode = false;
    if (cooling.coolant >= 103.0 || cooling.oil >= 125.0)
        cooling.warning = true;
    else if (cooling.coolant < 96.0 && cooling.oil <= 115.0)
        cooling.warning = false;
}

void Powertrain::advanceCooling(const PowertrainInput& input, double dt, int pace, double throttle)
{
    auto& cooling = state.cooling;
    if (cooling.failure != PowertrainFault::none)
        return;
    const bool parked = input.inPit || input.pitLane;
    const double speed = parked ? 0.0 : std::max(0.0, input.speed);
    cooling.wake = parked ? 0.0 : unit(input.wake);
    const auto& setup = setup_.cooling;
    const double ram = speed / (speed + 27.0);
    cooling.airflow = ram * (setup.opening / 100.0) * (1.0 - cooling.wake) * (1.0 - cooling.blockage);
    const double flow = cooling.airflow * (1.0 + 0.18 * unit(input.rain));
    if (cooling.damage > 0.35)
        cooling.level = std::max(0.0, cooling.level - dt * (cooling.damage - 0.35) * 0.012);
    double rpm = std::min(1.2, state.rpm / 10500.0);
    double gas = unit(throttle);
    if (parked) {
        rpm = std::min(rpm, 0.30);
        gas = std::min(gas, 0.15);
    }
    constexpr double loads[] = {0.73, 1.0, 1.42};
    const double boost = state.turbo.stress;
    const double load = loads[cooling.protectedMode || parked ? 0 : pace] * mixtureHeat[setup_.fuelMap]
                        * coolingPower() * tuneHeat(setup_.tune);
    double combustion = load * (0.225 + 0.85 * rpm + 0.72 * gas + 0.25 * boost);
    if (!parked) {
        if (state.combustion)
            combustion *= state.combustion->heat;
        combustion *= (1.0 - state.delivery.starvation) * (1.0 + 1.48 * state.delivery.starvation);
    }
    double friction = load * (0.145 + 0.82 * square(rpm) + 0.30 * gas + 0.14 * boost);
    friction += 4.0 * oilParasitic(setup_.oil, state.oil) + 0.55 * std::max(0.0, state.oil.bearingWear - 0.08)
                + 0.65 * state.oil.starvation + 0.30 * std::max(0.0, 0.95 - state.oil.litres / setup_.oil.capacity);
    constexpr double radiators[] = {0.84, 1.0, 1.16};
    constexpr double coolers[] = {0.82, 1.0, 1.18};
    const double radiator = radiators[setup.radiator] * (1.0 - 0.72 * cooling.damage);
    const double waterFlow = flow * radiator * unit((cooling.coolant - 70.0) / 12.0);
    const double oilFlow = flow * coolers[setup.oil] * unit((cooling.oil - 75.0) / 14.0);
    const double rejection = (cooling.coolant - input.ambient) * (0.0018 + 0.033 * waterFlow)
                             * (0.15 + 0.85 * cooling.level);
    const double oilLoss = (cooling.oil - input.ambient) * (0.0011 + 0.0162 * oilFlow);
    const double exchange = 0.0032 * (cooling.oil - cooling.coolant);
    cooling.coolant = std::min(180.0, cooling.coolant + dt * (combustion + exchange - rejection));
    cooling.oil = std::min(220.0, cooling.oil + dt * (friction - 0.5 * exchange - oilLoss));
    updateCoolingWarnings();
    if (setup_.failures) {
        const std::array hazards = {(cooling.coolant - 120.0) / 12.0, (cooling.oil - 150.0) / 12.0,
                                    (0.15 - cooling.level) / 0.15};
        const auto peak = std::max_element(hazards.begin(), hazards.end());
        cooling.exposure = unit(cooling.exposure + dt * (*peak > 0.0 ? *peak : -0.5) / 12.0);
        if (cooling.exposure >= 1.0) {
            constexpr PowertrainFault faults[] = {PowertrainFault::overheating, PowertrainFault::oilFailure,
                                                   PowertrainFault::coolantLoss};
            cooling.failure = faults[peak - hazards.begin()];
        }
    }
}

void Powertrain::updateOilWarnings()
{
    auto& oil = state.oil;
    if (oil.starvation >= 0.35)
        oil.protectedMode = true;
    else if (oil.starvation <= 0.08)
        oil.protectedMode = false;
    oil.warning = oil.protectedMode || oil.starvation >= 0.12 || oil.litres / setup_.oil.capacity < 0.60
                  || oil.leak >= 0.05 || std::max(oil.pumpWear, oil.bearingWear) >= 0.65;
}

void Powertrain::advanceOil(const PowertrainInput& input, double dt, int pace, double throttle)
{
    auto& oil = state.oil;
    if (oil.failure != PowertrainFault::none)
        return;
    if (state.rpm < 900.0 || state.clutch.stalled) {
        oil.pressure *= std::exp(-dt / 0.20);
        oil.required = 0.0;
        oil.surge *= std::exp(-dt / 0.35);
        return;
    }
    const bool parked = input.inPit || input.pitLane;
    const double rev = std::min(1.2, (parked ? 1800.0 : state.rpm) / 10500.0);
    const double gas = parked ? 0.0 : unit(throttle);
    const double temperature = state.cooling.oil;
    const double progress = unit((spec.year - 1967) / 32.0);
    const auto& setup = setup_.oil;
    constexpr double grades[] = {0.82, 1.0, 1.18};
    const double viscosity = grades[setup.grade] * std::exp((100.0 - temperature) * (0.011 - 0.003 * progress));
    oil.cold = unit((70.0 - temperature) / 45.0);
    constexpr double loads[] = {0.78, 1.0, 1.22};
    const double duty = rev * (0.42 + 0.58 * gas) * loads[pace];
    const double burn = 0.00042 * duty * (1.0 + std::max(0.0, temperature - 110.0) / 25.0 + oil.bearingWear);
    const double spill = 0.08 * oil.leak * (0.25 + 0.75 * rev);
    oil.litres = std::max(0.0, oil.litres - dt * (burn + spill));

    const double g = parked ? 0.0 : std::hypot(input.lateralG, 1.15 * std::min(0.0, input.longitudinalG));
    constexpr double returns[] = {0.75, 1.0, 1.30};
    const double recovery = returns[setup.scavenge] * (1.0 + 0.33 * progress);
    const double margin = (0.45 + 0.065 * oil.litres) * recovery;
    const double pooling = unit((g - margin) * 0.35 / recovery);
    oil.surge = relax(oil.surge, pooling, dt, pooling > oil.surge ? 1.0 : 0.35 / recovery);
    const double pickup = unit(oil.litres / 6.5 - oil.surge * 1.60);
    const double pump = pressurePumps[setup.pump] * (1.0 - square(oil.pumpWear));
    const double seal = (1.0 - 0.32 * oil.leak) * (1.0 - 0.38 * oil.bearingWear);
    const double target = std::min(7.2, (0.55 + 8.2 * rev) * viscosity * pickup * pump * seal);
    oil.pressure = relax(oil.pressure, target, dt, 0.12);
    oil.required = 0.5 + rev * (3.25 + 0.60 * gas);
    const double deficit = unit(1.0 - oil.pressure / oil.required);
    oil.starvation = unit(oil.starvation + dt * (deficit > 0.0 ? deficit : -0.22));
    if (setup_.failures) {
        const double coldLoad = oil.cold * unit((rev - 0.55) / 0.45);
        const double endurance = input.wearFactor * (1.0 - 0.28 * progress) * engineWear[setup_.engineMode]
                                 * spec.supplierWear * tuneWear(setup_.tune);
        const double pumpLoad = 0.000025 * duty + 0.003 * square(coldLoad) + 0.006 * square(1.0 - pickup);
        oil.pumpWear = unit(oil.pumpWear + dt * endurance * pumpLoad);
        const double damage = 0.11 * square(deficit) * oil.starvation * (0.15 + duty);
        const double wear = 0.000012 * duty + 0.018 * square(coldLoad) + damage;
        oil.bearingWear = unit(oil.bearingWear + dt * endurance * wear);
        if (oil.pumpWear >= 1.0) {
            oil.failure = PowertrainFault::oilPump;
            oil.pressure = 0.0;
        } else if (oil.bearingWear >= 1.0) {
            oil.failure = PowertrainFault::engineSeizure;
        }
    }
    updateOilWarnings();
}

void Powertrain::advanceLife(const PowertrainInput& input, double dt, int pace, double throttle, bool fluidFeedback)
{
    auto& life = state.life;
    if (!setup_.failures || state.rpm < 900.0 || state.clutch.stalled)
        return;
    auto& cooling = state.cooling;
    auto& oil = state.oil;
    if (*std::max_element(life.wear.begin(), life.wear.end()) < 1.0) {
        const bool parked = input.inPit || input.pitLane;
        const double rpm = std::min(1.30, (parked ? 1800.0 : state.rpm) / 10500.0);
        const double gas = parked ? 0.0 : unit(throttle);
        const double compressorLoad = parked ? 0.0 : state.turbo.stress * spec.turboFatigue / 3.0;
        constexpr double loads[] = {0.78, 1.0, 1.22};
        const double load = gas * loads[pace] * mixtureHeat[setup_.fuelMap];
        const double pressure = load * (1.0 + 0.65 * compressorLoad);
        const double duty = rpm * (0.30 + 0.70 * pressure);
        const auto* charge = !parked && state.combustion ? &*state.combustion : nullptr;
        const double seconds = dt * engineWear[setup_.engineMode] * input.wearFactor
                               * spec.supplierWear * tuneWear(setup_.tune) * (charge ? charge->wear : 1.0);
        const double dry = square(oil.starvation);
        const double play = partExcess(oil.bearingWear);
        const double water = std::max(0.0, (cooling.coolant - 100.0) / 20.0);
        const double hotOil = std::max(0.0, (cooling.oil - 115.0) / 30.0);
        const double scuff = dry + 0.25 * square(hotOil) + 0.08 * square(oil.cold * gas);
        const double lean = setup_.fuelMap == 0 ? 1.45 : 1.0;
        const double wash = setup_.fuelMap == 2 ? 1.65 : 1.0;
        const double knockStress = charge ? 0.002 * pressure * square(charge->knock) : 0.0;
        const double pistonStress = 0.013 * pressure * square(water) * lean;
        const double sustained = square(std::max(0.0, (rpm - 0.90) / 0.10));
        const double overspeed = square(std::max(0.0, (rpm - 1.01) / 0.09));
        using enum WearCause;
        const auto wearPart = [&](EnginePart name, double normal, double first, WearCause firstCause,
                                  double second, WearCause secondCause) {
            const int i = partIndex(name);
            const double before = life.wear[i];
            const double after = std::min(1.0, before + seconds * (normal + first + second));
            life.wear[i] = after;
            if (before < 0.30 || (before < 0.65 && after >= 0.65) || after == 1.0) {
                if (first > normal && first >= second)
                    life.cause[i] = firstCause;
                else if (second > normal)
                    life.cause[i] = secondCause;
                else if (life.cause[i] == none)
                    life.cause[i] = mileage;
            }
        };
        wearPart(EnginePart::pistons, 0.00027 * duty, 0.032 * rpm * scuff, boreScuff,
                 pistonStress + knockStress, knockStress > pistonStress ? knock : pistonHeat);
        wearPart(EnginePart::rings, 0.00021 * duty * wash, 0.021 * duty * scuff * wash,
                 oilFilmLoss, 0.00028 * rpm * square(load) * compressorLoad, blowBy);
        wearPart(EnginePart::rods, 0.000285 * cube(rpm), 0.00042 * sustained + 0.048 * overspeed,
                 overspeed > 0.0 ? overrev : highRevs, 0.00032 * rpm * square(pressure) * compressorLoad, boostLoad);
        wearPart(EnginePart::crankshaft, 0.00021 * duty, 0.042 * rpm * dry + 0.0025 * duty * square(play),
                 journalWear, 0.00020 * rpm * square(pressure) * compressorLoad, torqueFatigue);
        wearPart(EnginePart::valves, 0.00033 * cube(rpm), 0.00065 * sustained + 0.18 * overspeed,
                 overspeed > 0.0 ? valveFloat : highRevs, 0.005 * pressure * square(water) * lean, exhaustHeat);
        wearPart(EnginePart::headGasket, 0.000165 * duty, 0.020 * duty * square(water) * lean,
                 coolantHeat, 0.00055 * rpm * square(pressure) * compressorLoad, boostLoad);
    }

    if (!fluidFeedback)
        return;
    const double pistons = partExcess(life.wear[partIndex(EnginePart::pistons)]);
    const double rings = partExcess(life.wear[partIndex(EnginePart::rings)]);
    const double crankshaft = partExcess(life.wear[partIndex(EnginePart::crankshaft)]);
    const double gasket = partExcess(life.wear[partIndex(EnginePart::headGasket)]);
    oil.litres = std::max(0.0, oil.litres - dt * (0.040 * rings + 0.010 * pistons));
    cooling.level = std::max(0.0, cooling.level - dt * 0.010 * gasket);
    cooling.coolant = std::min(180.0, cooling.coolant + dt * (0.30 * pistons + 0.15 * crankshaft + 0.40 * gasket));
}

void Powertrain::advanceIgnition(const PowertrainInput& input, double dt, double throttle)
{
    if (state.rpm < 900.0 || state.clutch.stalled)
        return;
    auto& ignition = state.ignition;
    ++ignition.tick;
    const bool parked = input.inPit || input.pitLane;
    const double rev = parked ? 0.20 : std::min(1.15, state.rpm / 10500.0);
    const double gas = parked ? 0.0 : unit(throttle);
    const double pressure = boost() * gas;
    const double heat = std::max(0.0, state.cooling.coolant - 94.0);
    double knock = !parked && state.combustion ? state.combustion->knock : 0.0;
    const auto& delivery = state.delivery;
    if (!parked && delivery.starvation > 0.0)
        knock = unit((knock + gas * 1.6 * delivery.starvation) * (1.0 - delivery.starvation));
    const int trim = setup_.tune.mixture + setup_.mixtureTrim;
    const double rich = mapFuel[setup_.fuelMap] * (1.0 + 0.03 * trim) - 1.0;
    const double load = 0.30 + 0.40 * rev + 0.30 * gas;
    const double stress = dt * load * input.wearFactor * spec.supplierWear * tuneWear(setup_.tune);
    ignition.coil = std::min(1.0, ignition.coil + stress * (0.000091 + 0.000004 * heat + 0.000042 * pressure));
    ignition.distributor = std::min(1.0, ignition.distributor + stress * (0.000038 + 0.000098 * square(rev)));
    ignition.wiring = std::min(1.0, ignition.wiring + stress * (0.000071 + 0.000005 * heat));
    const double weak = std::max(0.0, ignition.coil - 0.55) * (0.45 + 1.1 * gas + 0.55 * pressure)
                        + std::pow(unit((11.2 - state.electrical.voltage) / 3.4), 1.5);
    const double scatter = std::max(0.0, ignition.distributor - 0.6) * 1.75 * square(rev);
    const double lead = std::max(0.0, ignition.wiring - 0.48) * 2.0;
    const double target = 310.0 + 183.0 * rev + 256.0 * gas + 38.0 * pressure + 3.2 * heat
                          + 116.0 * (setup_.plugGrade - 1) - 460.0 * rich + 88.0 * knock;
    const auto old = ignition.cutMask;
    ignition.cutMask = 0;
    ignition.knock = ignition.preignition = 0.0;
    const auto cylinders = spec.engine.cylinders;
    const int seed = spec.carNumber;
    for (int i = 0; i < cylinders; ++i) {
        auto& plug = ignition.plugs[i];
        const auto bit = std::uint32_t{1} << i;
        const double spread = ((7 * i + 3 * seed) % 17 - 8) / 8.0;
        const bool firing = !(old & bit) && (parked || !(delivery.cutMask & bit));
        const double aim = firing ? target + 22.0 * spread : 245.0 + 90.0 * rev;
        plug.temperature += (aim - plug.temperature) * std::min(1.0, dt / (3.4 + 0.5 * spread));
        const double cold = unit((430.0 - plug.temperature) / 155.0);
        const double hot = unit((plug.temperature - 850.0) / 155.0);
        const double soot = cold * (0.002 + 0.040 * std::max(0.0, rich)) * (1.15 - 0.65 * gas);
        const double cleaning = unit((plug.temperature - 470.0) / 170.0) * 0.009;
        plug.fouling = unit(plug.fouling + dt * (soot - cleaning));
        plug.knock = firing ? unit(knock * (1.0 + 0.15 * spread)) : 0.0;
        plug.preignition = firing ? unit((plug.temperature - 900.0) / 105.0) * gas : 0.0;
        ignition.knock = std::max(ignition.knock, plug.knock);
        ignition.preignition = std::max(ignition.preignition, plug.preignition);
        plug.wear = std::min(1.0, plug.wear + stress * (1.0 + 0.12 * spread)
                            * (0.00024 + 0.0026 * square(hot) + 0.004 * plug.preignition));
        plug.damage = std::min(1.0, plug.damage + dt * (0.006 * square(plug.knock) + 0.035 * square(plug.preignition)));
        double risk = weak + scatter + ((i + seed) % (cylinders / 2) == 0 ? lead : 0.0);
        risk += 2.2 * std::max(0.0, plug.fouling - 0.50) + 1.85 * std::max(0.0, plug.wear - 0.62);
        risk += 0.5 * plug.preignition + 0.55 * std::max(0.0, plug.damage - 0.45);
        std::uint32_t draw = ignition.tick * 1664525U + static_cast<std::uint32_t>(i) * 1013904223U
                             + static_cast<std::uint32_t>(seed) * 22695477U;
        draw = (draw ^ (draw >> 16U)) * 0x45d9f3bU;
        const double random = (draw ^ (draw >> 16U)) / 4294967296.0;
        if (plug.wear >= 1.0 || plug.damage >= 1.0 || ignition.coil >= 1.0 || ignition.distributor >= 1.0
            || random < risk) {
            ignition.cutMask |= bit;
            plug.misses += static_cast<unsigned>(std::max(1.0, roundEven(state.rpm * dt / 120.0)));
        }
    }
    updateIgnitionPower(ignition, cylinders);
    if ((ignition.knock > 0.0 || ignition.preignition > 0.0)
        && *std::max_element(state.life.wear.begin(), state.life.wear.end()) < 1.0) {
        const double rate = dt * (square(ignition.knock) + 5.0 * square(ignition.preignition));
        const WearCause cause = ignition.preignition > ignition.knock * 0.45
            ? WearCause::plugPreignition : WearCause::plugDetonation;
        const auto damage = [&](EnginePart part, double factor) {
            const int index = partIndex(part);
            state.life.wear[index] = std::min(1.0, state.life.wear[index] + rate * factor);
            state.life.cause[index] = cause;
        };
        damage(EnginePart::pistons, 0.003);
        damage(EnginePart::rings, 0.004);
        damage(EnginePart::headGasket, 0.002);
    }
    const int warning = ignition.preignition > 0.1 ? 3 : ignition.knock >= 0.30 ? 2 : ignition.cutMask ? 1 : 0;
    ignition.misfire = 1.0 - static_cast<double>(cylinders - std::popcount(ignition.cutMask)) / cylinders;
    if (warning || (plugWear(ignition, cylinders) < 0.5
                    && std::max({ignition.coil, ignition.distributor, ignition.wiring}) < 0.48))
        ignition.warning = warning;
}

void Powertrain::advanceDelivery(const PowertrainInput& input, double dt, double throttle)
{
    auto& pump = state.delivery;
    const bool lane = input.pitLane || input.inPit;
    const double gas = lane ? 0.0 : unit(throttle);
    const double rev = lane ? 0.17 : unit(state.rpm / 10500.0);
    const double pressure = boost() * gas;
    const double mixture = lane ? 1.0 : mapFuel[setup_.fuelMap] * fuelCalibration(setup_);
    const double demand = std::min(1.15, (0.22 + 0.36 * rev + 0.42 * gas) * mixture * (1.0 + 0.09 * pressure));
    const double previous = pump.pressure / pump.target;
    pump.target = std::min(6.0, 2.5 + 1.25 * demand + 0.62 * pressure);
    const double fraction = unit(state.fuel / fuelCapacity);
    const int tank = setup_.tank;
    pump.temperature += dt * (input.ambient + 6.0 + 11.0 * demand + 0.12 * std::max(0.0, state.cooling.coolant - 80.0)
                              + 13.0 * pump.cavitation - pump.temperature) / (28.0 + 75.0 * fraction);
    constexpr double ranges[] = {0.60, 0.31, 0.38};
    constexpr double damping[] = {5.6, 12.0, 10.5};
    const double scale = ranges[tank] * (1.0 - fraction);
    const double ax = lane ? 0.0 : input.longitudinalG;
    const double ay = lane ? 0.0 : input.lateralG;
    const auto slosh = [&](double& position, double& velocity, double acceleration) {
        velocity += dt * (47.0 * (-acceleration * scale - position) - damping[tank] * velocity);
        position += dt * velocity;
        if (std::abs(position) > 1.0) {
            position = std::copysign(1.0, position);
            velocity = 0.0;
        }
    };
    slosh(pump.side, pump.lateralSpeed, ay);
    slosh(pump.fore, pump.foreSpeed, ax);
    const double exposure = 0.060 * std::abs(pump.side) + 0.048 * pump.fore;
    pump.pickup = fraction > 0.0 ? unit((fraction - exposure) / std::min(0.013, fraction)) : 0.0;
    constexpr double collector[] = {0.22, 0.55, 2.85};
    const double balance = pump.pickup * 1.55 - demand;
    pump.collector = fraction > 0.0 ? unit(pump.collector + dt * balance / collector[tank]) : 0.0;
    const double wet = std::max(pump.pickup, unit(pump.collector * 5.0));
    pump.cavitation = unit(1.0 - wet + std::max(0.0, pump.temperature - 53.0) * 0.028 * demand);

    const auto capacity = [](double wear) { return 1.23 * (1.0 - square(unit((wear - 0.52) / 0.48))); };
    if (setup_.pumpMode == 1) {
        const double source = pump.backup ? pump.reserveWear : pump.wear;
        const double spare = pump.backup ? pump.wear : pump.reserveWear;
        if (capacity(source) < demand && spare < source) {
            pump.delay = std::min(0.25, pump.delay + dt);
            if (pump.delay >= 0.25) {
                pump.backup = !pump.backup;
                pump.delay = 0.0;
            }
        } else {
            pump.delay = 0.0;
        }
    }
    if (setup_.failures && !lane) {
        double& selected = pump.backup ? pump.reserveWear : pump.wear;
        selected = unit(selected + dt * (0.000044 * (0.5 + demand) + square(pump.cavitation) * 0.0026));
    }
    const double available = capacity(pump.backup ? pump.reserveWear : pump.wear)
                             * unit((state.electrical.voltage - 7.6) / 3.9);
    pump.running = available > 0.0;
    const double supply = unit(available * (1.0 - pump.cavitation) / demand);
    double ratio = previous + (supply - previous) * (supply < previous ? 0.46 : 0.32);
    if (std::abs(ratio - supply) < 0.001)
        ratio = supply;
    pump.pressure = pump.target * ratio;
    pump.starvation = unit((0.985 - ratio) / 0.985);
    pump.peak = std::max(pump.peak, pump.starvation);
    pump.cutMask = 0;
    const auto count = static_cast<std::uint32_t>(spec.engine.cylinders);
    const auto cuts = static_cast<std::uint32_t>(roundEven(pump.starvation * count));
    for (std::uint32_t i = 0; i < cuts; ++i)
        pump.cutMask |= std::uint32_t{1} << ((pump.tick / 6 + i * count / cuts) % count);
    pump.quiet = std::max(0.0, pump.quiet - dt);
    int warning = pump.warning;
    if (!pump.running)
        warning = 3;
    else if (pump.starvation > 0.10)
        warning = pump.cavitation > 0.15 ? 1 : 2;
    else if (pump.starvation < 0.02)
        warning = pump.backup && setup_.pumpMode == 1 ? 4 : 0;
    if (warning != pump.warning && (pump.quiet == 0.0 || warning >= 3)) {
        pump.warning = warning;
        if (warning)
            pump.quiet = 6.0;
    }
}

void Powertrain::advanceElectrical(const PowertrainInput& input, double dt, double throttle)
{
    auto& electrical = state.electrical;
    ++electrical.tick;
    const bool parked = input.inPit || input.pitLane;
    electrical.cranking = state.clutch.stalled && !parked;
    electrical.rpm = electrical.cranking ? 0.0 : parked ? 1800.0 : std::max(0.0, state.rpm);
    const double rev = unit(electrical.rpm / 10500.0);
    const double gas = parked || electrical.cranking ? 0.0 : unit(throttle);
    const double era = unit((spec.year - 1967) / 32.0);
    const double pump = state.delivery.running ? 5.0 + 2.0 * gas : 0.0;
    const double ignition = 2.8 + 3.2 * rev + 1.5 * era;
    const bool economy = setup_.electricalMode == 1;
    const bool isolated = setup_.electricalMode == 2;
    const double auxiliary = economy ? 1.2 : 6.6 + 4.2 * era;
    electrical.load = pump + ignition + auxiliary + (electrical.cranking ? 128.0 : 0.0);
    electrical.slip = electrical.belt >= 1.0 ? 1.0
        : unit((electrical.belt - 0.56) / 0.44) * (0.52 + 0.48 * rev);
    const double drive = unit((electrical.rpm * (1.0 - electrical.slip) - 650.0) / 3250.0);
    const double efficiency = 1.0 - square(unit((electrical.wear - 0.5) * 2.0));
    const double heat = unit((electrical.alternatorTemp - 105.0) / 55.0);
    double available = isolated ? 0.0 : (33.0 + 15.0 * era) * drive * efficiency * (1.0 - 0.65 * heat);
    const double bad = unit((electrical.wiring - 0.5) * 2.0);
    if (bad > 0.0 && electrical.tick % 37U < static_cast<unsigned>(bad * 11.0))
        available = 0.0;
    const double over = unit((electrical.regulator - 0.66) / 0.34);
    const double regulated = 14.15 + 3.45 * over;
    const double acceptance = std::min(1.0, 8.0 * (1.0 - electrical.charge));
    constexpr double capacities[] = {8.0, 14.0, 20.0};
    const double capacity = capacities[setup_.batterySize];
    electrical.output = std::min(available, electrical.load + capacity * (acceptance + 0.5 * over));
    const double current = electrical.output - electrical.load;
    const double cold = unit((15.0 - electrical.temperature) / 55.0);
    const double usable = capacity * std::max(0.1, electrical.health) * (1.0 - 0.52 * cold);
    electrical.charge = unit(electrical.charge + dt * current * (current > 0.0 ? 0.88 : 1.0) / (3600.0 * usable));
    if (!setup_.failures)
        electrical.charge = std::max(electrical.charge, 0.12);
    const double resistance = 0.014 * std::sqrt(14.0 / capacity) * (2.0 - electrical.health);
    const double batteryV = batteryOpenVoltage(electrical) + std::min(0.0, current) * resistance;
    const double support = current < 0.0 ? unit(1.0 + current / std::max(1.0, electrical.load)) : 1.0;
    electrical.voltage = std::max(0.0, batteryV + (regulated - batteryV) * std::pow(support, 5) - 1.6 * bad);
    electrical.temperature += dt * (input.ambient + 4.0 + std::abs(current) * 0.44 + 30.0 * over * support
                                     - electrical.temperature) / 82.0;
    const double soak = std::max(0.0, state.cooling.coolant - 100.0);
    electrical.alternatorTemp += dt * (input.ambient + 12.0 + 1.65 * electrical.output + 22.0 * rev + 1.4 * soak
        + 41.0 * electrical.slip * (1.0 - electrical.slip) - electrical.alternatorTemp) / 36.0;
    if (setup_.failures) {
        const double excess = std::max(0.0, electrical.voltage - 14.9);
        electrical.health = unit(electrical.health - dt * (0.000003 + 0.00004 * std::max(0.0, electrical.temperature - 54.0)
                                 + 0.0015 * square(excess)));
        electrical.wear = unit(electrical.wear + dt * electrical.output * (0.0000018 + 0.000045 * square(heat)));
        if (electrical.slip < 1.0)
            electrical.belt = unit(electrical.belt + dt * rev * (0.000053 + 0.00092 * square(electrical.slip)));
        electrical.regulator = unit(electrical.regulator + dt * electrical.output * (0.0000011 + 0.00024 * square(heat)));
        electrical.wiring = unit(electrical.wiring + dt * (0.000009 + 0.00054 * square(excess)));
    }
    const bool lost = electrical.cranking ? starterSpeed(electrical) == 0.0 : electrical.voltage < 8.0;
    electrical.blackout = lost && setup_.failures && !parked ? std::min(1.5, electrical.blackout + dt) : 0.0;
    electrical.quiet = std::max(0.0, electrical.quiet - dt);
    if (electrical.cranking || parked)
        return;
    using enum ElectricalWarning;
    auto fault = none;
    if (electrical.blackout >= 1.5 || (electrical.charge <= 0.001 && electrical.voltage < 8.5))
        fault = flatBattery;
    else if (electrical.voltage > 14.9)
        fault = overvoltage;
    else if (electrical.voltage < 11.5)
        fault = lowVoltage;
    else if (electrical.belt >= 1.0)
        fault = brokenBelt;
    else if (electrical.wear >= 1.0)
        fault = alternator;
    else if (electrical.wiring > 0.65)
        fault = wiring;
    else if (electrical.slip > 0.12)
        fault = beltSlip;
    else if (electrical.rpm > 2500.0 && electrical.output < 0.1 && !isolated)
        fault = noCharge;
    const bool urgent = fault == lowVoltage || fault == overvoltage || fault == flatBattery;
    if (fault != electrical.warning && (electrical.quiet == 0.0 || urgent)) {
        electrical.warning = fault;
        electrical.quiet = fault == none ? 0.0 : 12.0;
    }
}

void Powertrain::refreshHydraulics()
{
    auto& hydraulics = state.hydraulics;
    for (std::size_t i = 0; i < hydraulics.brakeFactor.size(); ++i)
        hydraulics.brakeFactor[i] = unit(hydraulics.brakeFluid[i] / 0.22) * (1.0 - square(hydraulics.brakeLeak[i]));
    const double heat = unit((hydraulics.temperature - 105.0) / 55.0);
    const double seals = (1.0 - 0.45 * heat) * (1.0 - 0.40 * unit((hydraulics.contamination - 0.45) / 0.55));
    if (spec.year >= hydraulicPowerYear) {
        hydraulics.pressure = 140.0 * hydraulics.reserve;
        hydraulics.clutchFactor = unit(hydraulics.reserve / 0.68) * seals;
    } else {
        hydraulics.clutchFactor = unit(hydraulics.fluid / 0.25) * (1.0 - 0.65 * square(hydraulics.leak)) * seals;
        hydraulics.pressure = 38.0 * hydraulics.actuation * hydraulics.clutchFactor;
    }
}

void Powertrain::hydraulicImpact(HydraulicImpact end, double severity)
{
    if (!hasSystems())
        return;
    auto& hydraulics = state.hydraulics;
    severity = unit(severity);
    if (end == HydraulicImpact::side)
        hydraulics.leak = unit(hydraulics.leak + 0.94 * severity);
    else if (end == HydraulicImpact::rear && spec.year >= hydraulicPowerYear) {
        hydraulics.wear = unit(hydraulics.wear + 1.30 * severity);
        hydraulics.accumulator = unit(hydraulics.accumulator + severity);
    } else {
        const auto i = end == HydraulicImpact::front ? 0 : 1;
        hydraulics.brakeLeak[i] = unit(hydraulics.brakeLeak[i] + 0.83 * severity);
    }
    refreshHydraulics();
}

void Powertrain::advanceHydraulics(const PowertrainInput& input, double dt)
{
    auto& hydraulics = state.hydraulics;
    ++hydraulics.tick;
    const bool parked = input.inPit || input.pitLane;
    hydraulics.rpm = parked ? 1800.0 : state.clutch.stalled ? 0.0 : std::max(0.0, state.rpm);
    const double rev = unit(hydraulics.rpm / 10500.0);
    const bool powered = spec.year >= hydraulicPowerYear;
    const bool gentle = setup_.hydraulicMode == 1;
    const double duty = hydraulics.actuation * (gentle ? 0.65 : 1.0);
    const double pedal = parked ? 0.0 : hydraulics.pedal;
    const double bias = unit(input.brakeBias);
    const double peak = 100.0 * pedal;
    for (std::size_t i = 0; i < hydraulics.brakeFluid.size(); ++i) {
        hydraulics.brakeRate[i] = hydraulics.brakeFluid[i] > 0.0
            ? hydraulics.brakeLeak[i] * (0.22 + 4.2 * pedal) : 0.0;
        if (setup_.failures)
            hydraulics.brakeFluid[i] = unit(hydraulics.brakeFluid[i] - dt * hydraulics.brakeRate[i] / 300.0);
    }
    const double stress = powered ? hydraulics.reserve : duty;
    hydraulics.rate = hydraulics.fluid > 0.0 ? hydraulics.leak * (0.60 + 3.6 * stress) * (gentle ? 0.60 : 1.0) : 0.0;
    if (setup_.failures)
        hydraulics.fluid = unit(hydraulics.fluid - dt * hydraulics.rate / (powered ? 1200.0 : 420.0));
    const double heat = unit((hydraulics.temperature - 92.0) / 52.0);
    double vent = 0.0;
    if (powered) {
        const double pickup = unit(hydraulics.fluid / 0.25);
        const double pump = setup_.hydraulicMode == 2 ? 0.0
            : std::min(10.0, rev * 18.0) * pickup * (1.0 - square(hydraulics.wear)) * (1.0 - 0.54 * heat);
        const double ceiling = gentle ? 0.84 : 1.0;
        double draw = (0.54 + 0.66 * duty + 0.70 * hydraulics.accumulator) * (gentle ? 0.62 : 1.0);
        draw += hydraulics.rate * 0.06;
        if (spec.year >= steeringAssistYear)
            draw += std::max(0.0, input.steeringFlow);
        const double volume = 0.065 * (1.0 - 0.85 * hydraulics.accumulator);
        const double headroom = std::max(0.0, ceiling - hydraulics.reserve) * volume * 60.0 / dt;
        hydraulics.flow = std::min(pump, draw + headroom);
        hydraulics.reserve = unit(hydraulics.reserve + (hydraulics.flow - draw) * dt / (60.0 * volume));
        if (!setup_.failures)
            hydraulics.reserve = std::max(0.68, hydraulics.reserve);
        vent = unit((pump - hydraulics.flow) / 10.0) * hydraulics.reserve;
    }
    hydraulics.relief = vent;
    const double oilHeat = std::max(0.0, state.cooling.oil - 90.0);
    const double goal = input.ambient + 14.0 + duty * 30.0 + 0.55 * oilHeat + 28.0 * vent
                        + 4.0 * hydraulics.flow + 35.0 * hydraulics.wear;
    hydraulics.temperature += (goal - hydraulics.temperature) * std::min(1.0, dt / 35.0);
    if (setup_.failures) {
        const double age = spec.year < 1977 ? 1.0 : spec.year < 1994 ? 0.76 : 0.58;
        hydraulics.contamination = unit(hydraulics.contamination
            + dt * age * (0.000012 + 0.00045 * heat + 0.00033 * hydraulics.leak));
        if (powered) {
            const double cavitation = unit(1.0 - hydraulics.fluid / 0.25);
            const double wear = 0.000035 + 0.002 * square(heat) + 0.008 * cavitation + 0.00036 * hydraulics.contamination;
            hydraulics.wear = unit(hydraulics.wear + dt * age * rev * wear * (setup_.hydraulicMode != 2));
            hydraulics.accumulator = unit(hydraulics.accumulator
                                         + dt * age * (hydraulics.flow * 0.000009 + 0.00075 * heat));
        }
        if (hydraulics.temperature > 115.0)
            hydraulics.leak = unit(hydraulics.leak + dt * (hydraulics.temperature - 115.0) * 0.000075);
    }
    refreshHydraulics();
    hydraulics.brakePressure = {peak * bias * hydraulics.brakeFactor[0],
                                peak * (1.0 - bias) * hydraulics.brakeFactor[1]};
    const bool dead = std::max(hydraulics.brakeFactor[0], hydraulics.brakeFactor[1]) < 0.10
                      || hydraulics.clutchFactor < 0.035;
    hydraulics.lost = dead && setup_.failures && !parked ? std::min(1.5, hydraulics.lost + dt) : 0.0;
    hydraulics.quiet = std::max(0.0, hydraulics.quiet - dt);
    hydraulics.actuation = std::max(0.0, hydraulics.actuation - dt * 3.5);
    if (parked)
        return;
    using enum HydraulicWarning;
    auto fault = none;
    if (hydraulics.lost >= 1.5)
        fault = pressureLost;
    else if (hydraulics.brakeFactor[0] < 0.65)
        fault = frontPressure;
    else if (hydraulics.brakeFactor[1] < 0.65)
        fault = rearPressure;
    else if (hydraulics.wear >= 1.0)
        fault = HydraulicWarning::pump;
    else if (hydraulics.fluid < 0.25)
        fault = fluidLow;
    else if (hydraulics.clutchFactor < 0.72 || (powered && hydraulics.reserve < 0.48))
        fault = lowPressure;
    else if (hydraulics.brakeLeak[0] > 0.01)
        fault = frontLeak;
    else if (hydraulics.brakeLeak[1] > 0.01)
        fault = rearLeak;
    else if (hydraulics.leak > 0.01)
        fault = powered ? supplyLeak : clutchLeak;
    else if (hydraulics.temperature > 105.0)
        fault = hot;
    else if (hydraulics.wear > 0.70)
        fault = pumpWear;
    else if (hydraulics.accumulator > 0.65)
        fault = accumulatorWear;
    else if (hydraulics.contamination > 0.65)
        fault = contamination;
    const bool urgent = std::min(hydraulics.brakeFactor[0], hydraulics.brakeFactor[1]) < 0.65
                        || hydraulics.clutchFactor < 0.60 || hydraulics.fluid < 0.18 || hydraulics.wear >= 1.0;
    if (fault != hydraulics.warning && (hydraulics.quiet == 0.0 || urgent)) {
        hydraulics.warning = fault;
        hydraulics.quiet = fault == none ? 0.0 : 12.0;
    }
}

} // namespace df
