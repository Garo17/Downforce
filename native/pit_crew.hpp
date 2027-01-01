#pragma once

#include "json.hpp"
#include <array>
#include <optional>

namespace df {

inline constexpr std::array<std::string_view,15> crewJobs{
    "FL gun","FL remover","FL fitter","FR gun","FR remover","FR fitter",
    "RL gun","RL remover","RL fitter","RR gun","RR remover","RR fitter","Front jack","Rear jack","Chief"};

struct Correction {
    std::string_view action;
    double start,end,point,reset;
};

struct ServiceSchedule {
    static double liftFraction(double phase);
    std::array<double,2> jack{};
    std::array<std::array<double,6>,4> corner{};
    std::array<double,15> finished{};
    std::array<std::optional<Correction>,15> retries{};
    double raised=0,secured=0,lowered=0,duration=0;
    unsigned ticks=0;
    double phase(double elapsed) const;
    double cornerPhase(int index,double elapsed) const;
    double chiefPhase(double elapsed) const;
    double cue(double phase,std::optional<unsigned> index={}) const;
    bool complete(double elapsed) const { return elapsed+1e-9>=duration; }
    Json jobs() const;
    Json corrections() const;
private:
    double motion(int job,double time,double start,double end,double first,double last) const;
};

struct PitCrew {
    std::array<double,15> speed{};
    double ready=0,returnTime=0,carrierSpeed=0;
    unsigned seed=0;
    PitCrew()=default;
    PitCrew(unsigned seed,int team);
    double outbound(unsigned job,double elapsed) const;
    double homeward(unsigned job,double elapsed) const;
    double deployed(unsigned job,double elapsed,bool returning) const;
    ServiceSchedule schedule(int carNumber=0,int visit=0,double baseline=7,double errorChance=.01) const;
};

} // namespace df
