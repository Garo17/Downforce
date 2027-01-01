#pragma once
#include "race.hpp"
#include "json.hpp"
namespace df {
struct DriverCondition {
    struct Profile {
        double strength=.6,endurance=.6,heat=.6,concentration=.6,recovery=.6,experience=.6;
    };
    std::string name;
    int year=1967,size=1;
    bool automatic=true;
    double arms=0,legs=0,neck=0,fatigue=0,core=37,deficit=0,heart=84,cockpit=26;
    double lateral=0,braking=0,strain=0,sweat=0,swallowed=0,absorbing=0,cooldown=0;
    int pace=1,tick=0;
    std::string warning;
    double quiet=0,impairment=0;
    Profile profile;
    DriverCondition()=default;
    DriverCondition(std::string name,int year);
    double bottle() const;
    double drink();
    std::string fault() const;
    void focus();
    void advance(const Race& race,std::size_t index,int setting,bool inPit=false,bool parade=false);
    Input response(unsigned ticks,Input input) const;
    DriverCondition recovered() const;
    Json save() const;
    static DriverCondition load(const Json& value,std::string_view expected,int year);
};
} // namespace df
