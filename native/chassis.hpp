#pragma once

#include "structure.hpp"
#include <optional>
#include <string_view>

namespace df {

struct WingLoads {
    double front=0, rear=0, drag=0;
};

struct Wings {
    int stage=0, front=0, rear=0, quality=100;
    void validate() const;
    WingLoads forces(double speed) const;
    double cornerSpeed(double speed, double mass, double ceiling,
                       double frontFactor=1, double rearFactor=1) const;
};

struct FloorReading {
    double load=0, drag=0, seal=0, gap=0;
    bool bottomed=false;
};

struct Floor {
    int year=1967;
    bool active=false;
    int ride=1;
    void validate() const;
    int height() const;
    std::string_view skirt() const;
    FloorReading sample(double speed, double pitch=0, double roll=0, double bump=0,
                        double slip=0, std::optional<double> clearance={}) const;
};

// All angles at the tyres are radians. At the rim the workshop reads degrees.
// A positive command turns right, with the right front on the inside radius.
struct SteeringInput {
    double dt=1./120, speed=0, command=0, slew=1;
    double caster=0, mass=600, longG=0, latG=0, frontLift=0;
    double pressure=0, hydraulicTemperature=20;
    std::optional<double> armFatigue;
    bool failures=false, puncture=false;
};

struct RackSetup {
    int year=1967, index=1, mode=0;
    double wear=0, servo=0, bent=0;
    void validate() const;
};

struct Steering : RackSetup {
    double demand=0, rim=0, left=0, right=0, travel=0, velocity=0, effort=0;
    double assist=0, pressure=0, flow=0, volume=0, fatigue=0, kick=0;
    unsigned ticks=0;
    explicit Steering(RackSetup initial={});
    static double lock(double speed);
    double ratio() const;
    double angle() const { return (left+right)*.5; }
    double play() const;
    bool failed() const { return wear>=1 || std::abs(bent)>=1; }
    std::string_view fault() const;
    void select(int assistMode);
    void strike(bool leftHand, double severity);
    void service(bool rack, bool servoUnit);
    double draw(double dt);
    std::array<double,2> advance(const SteeringInput& input);
};

} // namespace df
