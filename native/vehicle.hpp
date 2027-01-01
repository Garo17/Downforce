#pragma once

#include "chassis.hpp"
#include "powertrain.hpp"
#include "wheels.hpp"

namespace df {

struct VehicleSetup {
    PowertrainSpec spec;
    PowertrainSetup engine;
    WheelSetup wheels;
    RackSetup rack;
    Wings wing;
    Floor floor;
    std::optional<Shell> shell;
    double grip=1, brakeFactor=1, cgHeight=.32, steeringRate=1;
    double buildGrip=1, buildDrive=1, buildBraking=1, wearFactor=1;
    bool df89=false;
    static VehicleSetup adelaide(int number, bool fullGrid=true);
    static VehicleSetup club();
    static VehicleSetup grandPrix(int year, int team, bool turbo, bool tunnels);
    void validate() const;
};

// Powertrain, steering and tyres read a single time sample. The caller supplies
// road probes and controls. The resulting velocities are passed to collisions.
struct VehicleStep {
    PowertrainInput power;
    WheelInput contact;
    double steering=0, heading=0, lateral=0, podBump=0;
    double frontWing=1, rearWing=1, drag=0;
    std::optional<double> armFatigue;
};

class Vehicle {
public:
    explicit Vehicle(VehicleSetup fitted, unsigned seed=1989, double ambient=20);
    VehicleSetup setup;
    Powertrain engine;
    Steering rack;
    WheelSystem wheels;
    std::optional<Flex> flex;
    FloorReading tunnel;
    WingLoads loads;
    WheelForces forces;
    PowertrainOutput power;
    bool grounded=false;
    double mass() const { return engine.spec.massKg+engine.massDelta(); }
    double inertia() const { return engine.spec.inertia+.45*engine.massDelta(); }
    void resetMotion();
    void advance(VehicleStep& step, double& vx, double& vy, double& yaw);
    double reserve(std::size_t axle) const;
    double stintPace() const;
    FloorReading sampleFloor(double forward, double lateral, double bump) const;
};

} // namespace df
