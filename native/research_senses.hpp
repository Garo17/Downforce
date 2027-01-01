#pragma once

#include "research.hpp"
#include <cmath>
#include <numbers>

namespace df::research::sensing {

inline constexpr double tau = 2. * std::numbers::pi;
inline constexpr double bodyLength = 4.6, bodyWidth = 1.95;

inline double unit(double x) { return std::clamp(x, 0., 1.); }
inline double bound(double x) { return std::clamp(x, -1., 1.); }

struct Motion {
    double offset = 0, forward = 0, lateral = 0;
};

struct Frame {
    Actor::Grid cars{};
    Actor::PitBoard pits{};
    Actor::Order ahead{}, behind{}, ranks{};
    bool excludeRemoved = true;
    void sort();
};

struct Context {
    std::array<double, 151> progress{};
    double start = 0., marker = 0., wheel = 0.;
    unsigned movedAt = 0;
    int stationarySince = -1, contactTick = -1, previousSource = -1;
    int threat = -1;
    bool motionStarted = false;
    std::array<float, 2> grip{1., 1.};
};

struct Course {
    const drivers::Road& road;
    Actor::Barrier barrier;
    std::vector<double> curvature, cornerDirection, cornerLength;
    std::vector<std::array<double, 2>> cornerWall;
    Course(const drivers::Road&, Actor::Barrier);
    int wrap(double distance) const;
    double positive(double distance) const;
    Motion motion(const Observation&) const;
};

std::array<double, 124> memoryFeatures(const Course&, const Frame&, Context&, int driver,
                                       unsigned source, unsigned delay, double offset, double check, double queue,
                                       MemoryTraffic* trafficInputs = nullptr);

std::array<float, 52> racecraftFeatures(const Course&, const Frame&, Context&, int driver,
                                       unsigned source, unsigned age, double brakeRate, int rank,
                                       RacecraftTraffic* trafficInputs = nullptr);

struct Targets { double lateral = 0., pace = 0., following = 0.; };
Targets racecraftTargets(const std::array<float, 52>&, const std::array<float, 6>&, bool& launched);

struct PitSample {
    double along = 0., offset = 0., speed = 0., side = 0., heading = 0., yaw = 0., accel = 0., age = 0.;
    double box = 0., laneGap = 150., mergeGap = 150., progress = 0.;
    double wear = 0., temperature = 84., life = 15., remainingLaps = 0.;
    int gear = 1, compound = 1;
    bool away = false, hold = false, busy = false, damage = false, mate = false, due = false, done = false;
};

std::array<float, 35> pitFeatures(const PitSample&);

} // namespace df::research::sensing
