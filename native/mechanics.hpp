#pragma once
#include "json.hpp"
#include <array>
#include <span>

namespace df {

inline constexpr std::array<std::string_view,8> mechanicRoles{
    "Chief","Front wheels","Rear wheels","Jacks","Fuel","Release","Reserve A","Reserve B"
};
inline constexpr std::array<std::string_view,3> serviceModes{"careful","normal","attack"};
inline constexpr std::array<std::string_view,6> serviceErrors{
    "Repair recheck","Front wheel nut","Rear wheel nut","Jack reset","Fuel coupling","Release check"
};
enum class Drill { drill,checks,rest };
inline constexpr std::array drillCost{4,3,0};

struct Mechanic {
    std::string name;
    int specialty=0,speed=0,precision=0,composure=0,fitness=0,fatigue=0,experience=0,morale=70;
    int stops=0,errors=0;
    int ability(int role) const;
    Json save() const;
    static Mechanic load(const Json&);
};
struct ServiceQuote {
    double clean=0,risk=0;
    std::vector<double> weights;
};
struct StopReport {
    int car=0,lap=0,mode=1;
    double start=0,wait=0,base=0,service=0,risk=0;
    std::vector<int> roles;
    double delay=0,trigger=0,skipped=0;
    int error=-1;
    std::string mechanic;
    bool revealed=false,done=false;
    double progress(double age) const;
    bool delayed(double now) const {return revealed && start+trigger<=now && now<start+trigger+delay;}
    Json save() const;
    static StopReport load(const Json&,int team);
};
struct Jam {
    enum class Decision { retry,backup,release };
    int corner=-1;
    bool needsBackup=false,pending=false;
    Decision decision=Decision::retry;
};
struct Mechanics {
    std::array<Mechanic,8> members;
    int cohesion=64,mode=1;
    bool trained=false;
    std::vector<StopReport> history;
    static Mechanics build(unsigned seed,int team=0);
    void change(int i,int j);
    void train(Drill job);
    void between(bool winter=false);
    StopReport* latest(int car);
    ServiceQuote estimate(double base,std::span<const int> roles,bool wet,bool rushed) const;
    StopReport& book(unsigned seed,int car,int lap,double start,double wait,bool tyres,double added,int repairs,bool wet);
    Jam wheelJam(unsigned seed,StopReport& report,double added,int repairs) const;
    int missedWheel(unsigned seed,const StopReport& report) const;
    void complete(StopReport& report);
    Json save() const;
    static Mechanics load(const Json&,int team=0,bool live=false);
};

double serviceTime(bool tyres,double added);
double wheelTime(bool tyres,bool refuelling);

} // namespace df
