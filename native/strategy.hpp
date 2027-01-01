#pragma once
namespace df::legacy {struct Anchor;}
#include "allocation.hpp"
#include "live.hpp"
#include "mechanics.hpp"
#include "weather.hpp"

namespace df {

struct PitStop {
    int lap=0;
    std::optional<TyreCompound> compound;
    int fuel=0;
    Pressure pressure=standardTyrePressure;
    Repairs repairs;
    int set=-1;
    Json save() const;
    static PitStop load(const Json&);
};
using Strategy=std::vector<PitStop>;

int fuelLoad(int laps,double boost=0,int map=1,double multiplier=1);
Strategy basicStrategy(int laps,int kind,double boost=0);
Strategy rainStrategy(int laps,const Forecast& weather,int car,double boost=0);
Strategy suggestion(int laps,const Forecast& weather,int car,const PowertrainSpec& spec);
std::vector<int> resolveSets(const Allocation&,std::size_t i,std::span<const PitStop> stops,int laps,bool strict);
int otherTyres(const Allocation&,std::size_t i,TyreCompound preferred,int distance,bool wet);
int timedSet(const Allocation&,std::size_t i,TyreCompound preferred,Run session,int id,int laps);
Repairs repairList(const Vehicle&,const Health&,int lapsLeft);
bool tyreWarning(const Vehicle&,bool failures);

struct Transfer {
    int id=-1;
    bool returning=false,wrong=false;
    double start=0,end=0,initial=0;
    double progress(double now) const;
};
struct Preparation {
    int lap=0,order=-1;
    std::vector<Transfer> moves;
    bool wrongCar=false,reported=false;
    double ready() const {return moves.empty() ? 0 : moves.back().end;}
    int delivered() const {return moves.empty() || moves.back().returning ? -1 : moves.back().id;}
    const Transfer* current(double now) const;
};
struct PitVisit {
    enum class Phase { approach,queue,service,leave,merge };
    PitStop stop;
    double arrived=0,entry=4,wait=0,service=0,added=0,wear=0,oldFuel=0,tyreWait=0,repairs=0;
    Phase phase=Phase::approach;
    double progress=0,remaining=4,releaseSpeed=0;
    double vx=0,vy=0,yaw=0;
    int previous=-1,intended=-1;
    bool fitted=false,wrongCar=false;
    Jam jam;
};
struct PitReceipt {
    PitStop stop;
    double added,wait,loss,fuel,wear,repairSeconds,tyreWait;
    bool wrongCar;
    int intended;
    Jam jam;
};
struct StrategySettings {
    std::array<Strategy,2> plans;
    std::array<int,2> mixtures{1,1};
    std::optional<Mechanics> crew;
    bool delegate=false;
};
class PitLane {
    friend struct df::legacy::Anchor;
    std::array<double,3> free_{};
    std::array<double,6> before_{};
    std::array<int,6> completed_{},loose_{-1,-1,-1,-1,-1,-1};
    CircuitPoint center_{},axis_{};
    bool mapped_=false,staffed_=false,suzuka_=false;
    std::shared_ptr<const PeriodCourse> branch_;
    std::optional<std::size_t> human_;
    void crossing(Race&,Allocation&,std::size_t,int);
    void arrive(Race&,Allocation&,std::size_t,PitStop,bool wrong=false);
    void stage(Race&,const Allocation&);
    void prepare(Race&,const Allocation&,std::size_t,const PitStop&,bool advance,bool check=false);
    void cancel(std::size_t,double now);
    bool safe(const Race&,std::size_t) const;
    bool safeTyres(const Race&,std::size_t) const;
    void guide(Race&,std::size_t,double station,double offset);
    void approach(Race&,std::size_t,PitVisit&,double age);
    void depart(Race&,std::size_t,PitVisit&);
    bool clear(const Race&,std::size_t,double station,double speed) const;
    CircuitPoint project(const Car&) const;
    bool service(Race&,Allocation&,std::size_t,PitVisit&,double& age);
    void visit(Race&,Allocation&,std::size_t);
    int resolve(const Allocation&,std::size_t,const PitStop&,std::span<const PitStop>,int laps) const;
    void finish(Race&,std::size_t);
public:
    std::optional<CircuitPoint> boxPosition(std::size_t driver) const;
    CircuitPoint boxDirection(std::size_t driver) const;
    int pitSide() const;
    std::array<Strategy,6> plans;
    std::array<std::optional<PitVisit>,6> visits;
    std::array<std::optional<Preparation>,6> staging;
    std::array<std::vector<PitReceipt>,6> history;
    std::array<int,6> mismatch{-1,-1,-1,-1,-1,-1};
    std::array<Mechanics,3> crew;
    bool delegate=false,mandatoryStop=false;
    bool owesStop(std::size_t i) const {return mandatoryStop && history.at(i).empty();}
    std::function<void(std::size_t,Vehicle&,Health&)> afterRepair;
    PitLane()=default;
    // Prepare starting fuel before Race construction. Fit stock immediately afterwards.
    std::array<int,6> grid(const StrategySettings&,const Allocation&,const Forecast&,int laps,
                           unsigned seed,std::vector<VehicleSetup>& cars);
    void start(Race&,Allocation&,const std::array<int,6>& grid);
    bool mapped() const {return mapped_;}
    double entryDuration(std::size_t i) const;
    bool staffed() const {return staffed_;}
    bool automated(std::size_t i) const {return i>=2 || delegate;}
    bool fuelShort(const Race&,std::size_t) const;
    int target(std::size_t i,int laps) const {return plans.at(i).empty() ? laps : plans[i].front().lap;}
    double eta(const Race&,std::size_t) const;
    bool decideJam(Race&,std::size_t,bool keep);
    void decideMismatch(Race&,const Allocation&,std::size_t,bool box);
    int nextLap(std::size_t i) const {return completed_.at(i)+1;}
    void validateStops(const Race&,const Allocation&,std::size_t,const Strategy& plan) const;
    void schedule(Race&,const Allocation&,std::size_t,Strategy plan);
    void before(Race&,Allocation&,std::optional<std::size_t> human);
    void after(Race&,Allocation&);
};

} // namespace df
