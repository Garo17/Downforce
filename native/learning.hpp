#pragma once

#include "grid_networks.hpp"
#include "json.hpp"
#include <array>

namespace df::drivers {

using Vision=std::array<double,6>;
using Features=std::array<double,32>;
inline constexpr unsigned windowTicks=240;
inline constexpr int sectors=6;
inline constexpr int arms=3;

Vision adapt(Vision observation, int arm);
double reward(double progress,int contacts,int offroad,int recoveries,int positionGain);
Features drivingFeatures(const Dense& network,const Vision& input);
std::array<float,6> floats(const Vision& x);

struct RoutePolicy {
    std::string circuit;
    std::array<int,sectors> clear{},traffic{};
    int action(int index,int n,bool inTraffic) const;
    Json save() const;
    static RoutePolicy load(const Json& document);
};

struct Experience {
    int arm=0;
    unsigned ticks=0;
    double progress=0;
    int contacts=0, offroad=0, recoveries=0, passes=0;
    bool touching=false;
    std::optional<Features> features;
};

class Learning {
public:
    using Scores=std::array<std::array<double,arms>,2>;
    using Visits=std::array<std::array<unsigned,arms>,2>;
    using Heads=std::array<std::array<Features,arms>,2>;

    unsigned long long windows() const;
    bool needsDecision(bool inTraffic) const { return !pending_[inTraffic].ticks; }
    int select(bool inTraffic,int preferred,std::optional<Features> features={});
    void record(double progress,bool contact,bool offroad,bool recovery,int positionGain);
    void newSession();
    void resetExperience() { pending_={}; context_=0; }
    const Scores& scores() const { return scores_; }
    const Visits& visits() const { return visits_; }
    const Heads& heads() const { return heads_; }
    const Experience& pending(bool inTraffic) const { return pending_[inTraffic]; }

    Json save() const;
    static Learning load(const Json& document);
private:
    Scores scores_{};
    Visits visits_{};
    int context_=0;
    std::array<Experience,2> pending_{};
    Heads heads_{};
};

} // namespace df::drivers
