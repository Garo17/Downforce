#pragma once

#include "track_probe.hpp"

#include <iosfwd>

namespace df::pilot {

using Path = std::filesystem::path;
using Features = std::array<float, 6>;
using Targets = std::array<float, 3>;

struct Policy {
    drivers::Dense network;
    std::string fingerprint;

    static Policy load(const Path& path);
    DriverModel apply(DriverModel base) const;
    Path profile(const Path& home) const;
};

struct Layout {
    Path path;
    std::optional<CircuitPoint> start;
    bool reverse = false;

    Course load() const;
};

struct LapReport {
    unsigned laps = 0, decisions = 0, contacts = 0, offroad = 0, recoveries = 0, invalid = 0;
    double best = 0, last = 0;
};

struct Demonstration {
    LapReport lap;
    std::vector<Features> observations;
};

struct Example {
    Features observation;
    Targets target;
};

struct TrainingOptions {
    Path circuits;
    std::optional<Layout> player;
    Path output;
    unsigned epochs = 100;
    unsigned seed = 1967;
};

enum class TrainingDevice { cpu, automatic, cuda };

// The original conventional driver labels in steer, gas / .6, brake / .5 order.
std::array<double, 3> labels(const drivers::Vision& observation);
Demonstration demonstrate(const Course& course, double pace);
std::vector<LapReport> verify(const Course& course, DriverModel model, unsigned cars, unsigned laps);
Policy train(const TrainingOptions& options, std::ostream& progress);
Policy train(const TrainingOptions& options, std::ostream& progress, TrainingDevice device);
void saveNewPolicy(const Path& path, const drivers::Dense& weights);

} // namespace df::pilot
