#pragma once
#include "circuit.hpp"

namespace df {

// Metres from the original timing line, in driving order, with right positive.
// Banking and crown are gradients. Rails are offsets from the road centre.
struct RoadSection {
    double halfWidth, leftRail, rightRail, bank, crown;
    double rail(int side) const { return side>0 ? rightRail:leftRail; }
};

struct PeriodCourse {
    int round=0,side=1;
    double entry=0, exit=0, length=0, line=0, centreBox=0, width=0;
    std::vector<CircuitPoint> lane;
    std::vector<RoadSection> road;
    std::vector<double> bends;
    std::vector<int> turnIn;
    double box(std::size_t team) const { return centreBox+(double(team)-1)*36; }
    double stall() const { return side*(width*.5-1.65); }
    double through() const { return -side*(width*.5-1.65); }
    CircuitPoint point(double s,double across=0) const;
    CircuitPoint axis(double s) const;
    CircuitPoint nearest(CircuitPoint p) const;
    double station(double laneDistance) const;
    double laneDistance(double station) const;
    void prepare(const Circuit& c);
};
} // namespace df
