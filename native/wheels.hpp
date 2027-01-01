#pragma once

#include <array>
#include <cstddef>
#include <optional>

namespace df {

struct Flex;

// Corner order throughout is front left, front right, rear left, rear right.
// Coordinates are car-relative metres, with +x forward and +y to the right.
inline constexpr std::array<double, 4> wheelLongitudinal{1.42, 1.42, -1.03, -1.03};
inline constexpr std::array<double, 4> wheelLateral{-0.72, 0.72, -0.72, 0.72};
inline constexpr double wheelRadius = 0.33;

struct AxleSuspension {
    int spring;      // N/mm
    int bump;        // N s/m
    int rebound;     // N s/m
    int bar;         // N/mm
    int height;      // mm
};

struct WheelGeometry {
    int frontCamber = 0, rearCamber = 0, caster = 0, frontToe = 0, rearToe = 0;
    // All five settings are hundredths of one degree. Positive toe points in.
};

struct WheelSuspension {
    AxleSuspension front{65, 2200, 3200, 20, 50};
    AxleSuspension rear{80, 2400, 3600, 15, 56};
    std::optional<WheelGeometry> geometry;
    double cgHeight = 0.32; // suspension transfer reference height, in metres
    bool active = true;
};

enum class BrakeMode { fixed, standalone, assembly };
enum class BrakeMaterial { iron, steel, carbon };

constexpr BrakeMaterial brakeMaterialFor(int year, int reliability)
{
    if (year >= 1977 && year + reliability >= 1984) return BrakeMaterial::carbon;
    if (year >= 1968 && year + reliability >= 1971) return BrakeMaterial::steel;
    return BrakeMaterial::iron;
}

struct WheelBrakeSetup {
    BrakeMode mode = BrakeMode::assembly;
    BrakeMaterial material = BrakeMaterial::iron;
    int bias = 60;      // front share in percent
    int pressure = 100; // bar at full pedal
    int frontDuct = 3, rearDuct = 3;
};

enum class TyreMode { fixed, standalone, stint };
enum class TyreCompound { hard, soft, supersoft, wet };
constexpr std::array<double,2> treadWindow(TyreCompound compound) {
    return compound==TyreCompound::wet?std::array{57.,80.}:std::array{82.,98.};
}
enum class TyrePace { save, normal, push };

inline constexpr std::array<double, 4> lowTyrePressure{16, 16, 15, 15};
inline constexpr std::array<double, 4> standardTyrePressure{18, 18, 17, 17};
inline constexpr std::array<double, 4> highTyrePressure{20, 20, 19, 19};

struct WheelTyreSetup {
    TyreMode mode = TyreMode::stint;
    TyreCompound compound = TyreCompound::soft;
    std::array<double, 4> coldPressure = standardTyrePressure; // gauge PSI at 20 C
    double dryGrip = 0, wetGrip = 0; // supplier deltas to base grip
    double dryWear = 1, wetWear = 1, evacuation = 1; // supplier scales
};

struct WheelSetup {
    WheelSuspension suspension;
    WheelBrakeSetup brakes;
    WheelTyreSetup tyres;
};

enum class DrivingSurface { runoff = 0, road = 1, barrier = 2 };

struct WheelRoad {
    double height = 0;      // m of road elevation at this corner
    double bump = 0;        // m of local suspension displacement
    double surfaceGrip = 1; // static track grip multiplier
    double water = 0, rain = 0; // local water film and rain strength in [0, 1]
    double roadTemperature = 30; // degrees Celsius
    double rubber = 0, marbles = 0, pickup = 0; // concentration in [0, 1]
    DrivingSurface surface = DrivingSurface::road;
};

struct WheelDamage {
    bool missing = false;
    bool punctured = false;
    double grip = 1;      // multiplier at this corner
    double steer = 0;     // additive radians, e.g. a bent track rod
    double camber = 0;    // additive radians
};

struct WheelInput {
    double dt = 1.0 / 120.0; // seconds
    double mass = 600; // kg, including consumables
    double u = 0, v = 0; // chassis forward and right velocity in m/s
    double yawRate = 0; // rad/s, clockwise positive
    double cgHeight = 0.32; // vehicle CG for quasi-static transfer, in metres
    double steer = 0;   // centre angle for caster, and front angle if no pair is supplied
    std::optional<std::array<double, 2>> frontAngles;
    double throttle = 0, brake = 0; // pedal positions in [0, 1]
    double drive = 0;               // total rear shaft thrust, expressed as N at the road
    double brakeFactor = 1, brakeWear = 1;
    std::array<double, 2> hydraulicFactor{1, 1};
    double chassisGrip = 1, surfaceGrip = 1, buildGrip = 1, startGrip = 1;
    std::array<double, 2> axleGrip{1, 1};
    std::array<double, 2> aeroLoad{}; // actual front and rear wing loads in N
    double floorLoad = 0;            // tunnel load at the centre of mass in N
    bool slidingSkirts1981 = false;  // 1981 hydraulic ride-height settling
    Flex* flex = nullptr;           // optional manufactured chassis shared with the floor solver
    std::array<WheelRoad, 4> road;
    std::array<WheelDamage, 4> corner;
    double ambient = 20, brakeWater = -1; // C, and centre film plus spray; -1 takes corner mean
    bool useLocalClimate = false; // use ambient and four road temperatures for the tyres
    bool brakeFailures = false, tyreFailures = false, inPitLane = false;
    TyrePace pace = TyrePace::normal;
    double fuel = 0; // legacy tank divisions in [0, 30], used for tyre grip calibration
    double circuitLength = 0; // metres, required to accrue stint lap-based wear
};

struct SuspensionMotion {
    double front = 0, rear = 0, roll = 0; // metres of compression
    double frontSpeed = 0, rearSpeed = 0, rollSpeed = 0; // m/s
    double settle = 0; // m of ride-height settling under the 1981 rule
    std::array<double, 4> bump{};
    std::array<double, 4> travel{};    // mm
    std::array<double, 4> clearance{}; // mm
    double frontHeight = 50, rearHeight = 56; // mm at the axle centres
    double pitch = 0, rollAngle = 0;          // radians
    double twist = 0;                        // front minus rear roll, in radians
    bool bottomed = false;
};

struct WheelBrakeState {
    double temperature = 20, rim = 20; // C
    double discWear = 0, padWear = 0, crack = 0;
    double fade = 0, efficiency = 1, glow = 0;
};

struct WheelTread {
    double temperature = 58; // C
    double wear = 0, grain = 0, blister = 0;
};

struct WheelTyreState {
    std::array<WheelTread, 3> tread; // inner shoulder, middle, outer shoulder
    double cold = 18, pressure = 18, targetPressure = 18, leak = 0; // PSI, leak in PSI/s
    double carcass = 40, air = 20; // C
    double shape = 0, abrasion = 1, pressureGrip = 0, rolling = 0;
    double spot = 0, risk = 0, sustainedLock = 0; // lock duration in seconds
    double grip = 1, lift = 0; // absolute grip scale, water lift loss
    double flatDistance = 0;   // metres travelled on the failed tyre
    bool punctured = false;
};

struct WheelState {
    SuspensionMotion suspension;
    std::array<WheelBrakeState, 4> brakes;
    std::array<WheelTyreState, 4> tyres;
    double longitudinalG = 0, lateralG = 0;
    double pitch = 0, roll = 0; // body angles including road grade and bank, in radians
    double slip = 0, spin = 0, wheelSpin = 0; // last value is rolling phase in radians
    std::array<double, 4> wheelLock{}, spinOffset{}, previousBump{}, bumpStrike{};
    double brakeCompensation = 1, brakeMargin = 0, brakeCoast = 0;
    bool brakeFailed = false, aquaplaning = false;
    double tyreAge = 0, tyreDistance = 0; // laps and metres
    double tyreStress=1;
    int tyrePace=1;
    unsigned heatCycles = 0;
    bool heated = false;
    std::array<double, 4> roughness{1, 1, 1, 1};
    std::array<double, 4> film{}; // tyre water samples held between the 10 Hz readings
    unsigned tyreTicks = 0;
    bool needsWaterSample = true;
};

struct WheelContact {
    double load = 0;             // normal force in N
    double limit = 1;            // combined-slip friction limit in N (minimum 1 for division)
    double speed = 0;            // signed longitudinal contact speed in m/s
    double longitudinalDemand = 0, lateralDemand = 0; // normalized by local grip
    double forceX = 0, forceY = 0;  // resolved forces in chassis axes, N
    double brakePower = 0;         // W dissipated in hardware, excluding sliding losses
    double bump = 0, bumpStrike = 0; // m, including accumulated vertical edge travel
    double steer = 0, camber = 0, toe = 0; // relative angles in radians
    double lock = 0, rotation = 0; // visual lock and wheel phase, in radians for the phase
    DrivingSurface surface = DrivingSurface::road;
    bool flat = false, missing = false;
};

struct WheelForces {
    std::array<WheelContact, 4> contacts;
    double forceX = 0, forceY = 0, yawMoment = 0; // N, N, Nm, excluding body drag/gravity/yaw damping
    double grade = 0, bank = 0; // slopes in m/m as used by the original equations
    double longitudinalG = 0, lateralG = 0, pitch = 0, roll = 0;
    double slip = 0, spin = 0, brake = 0; // applied line pressure in units of 100 bar
    double brakeDuctDrag = 0; // add to the air resistance coefficient before multiplying by u*|u|
    double bumpStep = 0; // signed sum of changes across the four bumps, m
    bool bottomed = false;
};

struct PreparedWheel {
    double load = 0, limit = 1;
    double yawVelocity = 0, speed = 0, side = 0; // chassis x, wheel x (m/s), lateral demand
    double cosSteer = 1, sinSteer = 0;
    double steer = 0, camber = 0, toe = 0; // radians
    bool aligned = false, flat = false;
};

struct PreparedWheels {
    std::array<PreparedWheel, 4> patches;
    double grade = 0, bank = 0;
};

class WheelSystem {
public:
    explicit WheelSystem(WheelSetup fitted = {});
    WheelSetup setup;
    WheelState state;

    void reset(double ambient = 20);
    void fitTyres(const WheelTyreSetup& tyres);
    void primeTyres(double fuel,double standingWater);
    void warmTyres(const WheelInput& in,int style);
    [[nodiscard]] double life() const;
    void replaceBrakes(double ambient = 20);
    void puncture(std::size_t corner);

    // For LSD integration, prepare once, split rear drive using patches[2:4].limit,
    // solve once, integrate chassis motion, then advance the stint using its new speed.
    [[nodiscard]] PreparedWheels prepare(const WheelInput& in);
    [[nodiscard]] WheelForces solve(const WheelInput& in, const PreparedWheels& prepared,
                                    std::array<double, 2> rearDrive);
    void advanceTyres(const WheelInput& in, const WheelForces& forces,
                      double postIntegrationSpeed, double differentialScrub = 0);
    void advanceTyres(const WheelInput& in, const WheelForces& forces,
                      double postIntegrationSpeed, double differentialScrub,int formationStyle);
    [[nodiscard]] WheelForces step(const WheelInput& in);

private:
    void refreshBrakes();
    void advanceBrakes(const WheelInput& in, const WheelForces& forces);
};

} // namespace df
