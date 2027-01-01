#pragma once

#include "circuit.hpp"

namespace df::collision {

struct Body {
    Car& car;
    double& vx;
    double& vy;
    double& yaw;
    double mass,inertia;
};

struct Hit {
    double depth;
    CircuitPoint normal,arm;
};

using WallCells=std::span<const CircuitPoint>;
std::optional<Hit> overlap(double x,double y,double heading,WallCells walls);
bool clear(const Circuit& circuit,const Car& car,double clearance=.5);
void move(const Circuit& circuit,Body body,double dt=tickSeconds);
bool resolve(const Circuit* circuit,Body a,Body b);

} // namespace df::collision
