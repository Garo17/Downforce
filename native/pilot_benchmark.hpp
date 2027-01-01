#pragma once

#include "pilot.hpp"
#include "weekend.hpp"

namespace df::pilot {

struct BenchmarkContacts {
    unsigned episodes = 0, ticks = 0;
};

struct BenchmarkLaps {
    std::vector<double> times;
    BenchmarkContacts walls;
    unsigned clean = 0, invalid = 0, offroad = 0, recoveries = 0, decisions = 0, ticks = 0;
    double peakSpeed = 0, elapsed = 0;
};

struct BenchmarkRecovery {
    BenchmarkContacts walls;
    bool started = false, recovered = false;
    unsigned ticks = 0, attempts = 0;
};

struct BenchmarkDriver {
    BenchmarkLaps laps;
    BenchmarkRecovery wall;
};

struct BenchmarkReport {
    Venue practice;
    double practiceSeconds = 0, learningSeconds = 0;
    BenchmarkDriver reference, imitation, prepared;
};

BenchmarkReport benchmark(const Course& course, DriverModel model, unsigned laps = 3);
void printBenchmark(std::ostream& output, const BenchmarkReport& report, unsigned laps, bool selectedPolicy);

} // namespace df::pilot
