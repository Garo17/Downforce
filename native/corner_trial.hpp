#pragma once

#include "corner_plan.hpp"
#include "json.hpp"
#include "track_probe.hpp"

namespace df::adelaide {

inline constexpr std::array<std::size_t,7> cornerGates{4,9,14,19,24,26,0};
inline constexpr std::array<std::size_t,7> cornerEnds{3,6,9,10,11,13,16};

struct CornerTrial {
    std::vector<double> laps,sections;
    std::vector<std::size_t> faults;
    double kmh=0,rpm=0,station=0,elapsed=0;
    std::string failure;
    bool clean() const {return failure.empty() && faults.empty();}
    Json json() const;
};

CornerTrial driveCornerPlan(const Course& course,const DriverModel& model,CornerModel kind,
                          const CornerPlan* plan,unsigned laps=2,double offset=0);
std::array<double,cornerGates.size()> cornerScores(const CornerTrial& record);
double slowestFlyingLap(const CornerTrial& record);

} // namespace df::adelaide
