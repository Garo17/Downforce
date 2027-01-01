#pragma once

#include "factory.hpp"
#include "career_internal.hpp"

namespace df::factory::detail {

using career::detail::add;
using career::detail::array;
using career::detail::count;
using career::detail::flag;
using career::detail::in;
using career::detail::integer;
using career::detail::item;
using career::detail::note;
using career::detail::optional;
using career::detail::present;
using career::detail::require;
using career::detail::reserves;
using career::detail::roundEven;
using career::detail::season;
using career::detail::str;
using career::detail::toArray;
using career::detail::toFixed;
using career::detail::year;

inline constexpr std::array<std::string_view,3> designs{"engine","chassis","reliability"};
inline constexpr std::array<std::string_view,5> studies{"study-0","study-1","study-2","study-3","study-4"};
inline constexpr std::array<std::string_view,4> production{"gear-sets","uprights","discs","wing-sets"};
inline constexpr std::array<std::string_view,2> cars{"07","08"}, boxes{"Box 07","Box 08"};
inline constexpr std::string_view tubJob="monocoque";
inline constexpr int totalRounds=career::detail::seasonRounds;
inline constexpr int units=100;

inline int rounds(const Json& data) {return count(season(data)["records"]);}
inline bool preseason(const Json& data) {return !flag(data["market"],"locked");}
inline bool lowWing(const Json& data) {return career::periodRules(year(data),rounds(data)).lowWingMounts;}
inline int era(const Json& data) {return std::min(year(data),career::lastHistoricalYear);}
inline const Json& design(const Json& data) {return item(data["designs"],0);}
inline const Json& office(const Json& data) {return item(season(data)["technical"],0);}
inline Json& office(Json& data) {return item(season(data)["technical"],0);}
inline const Json& crew(const Json& data,int group) {return item(data["factory"]["teams"],group);}
inline Json& crew(Json& data,int group) {return item(data["factory"]["teams"],group);}
inline int level(const Json& data,int facility) {return item(data["factory"]["levels"],facility).get<int>();}
inline int available(const Json& data) {return integer(data,"funds")-reserves(data);}
inline bool open(const Json& data) {return rounds(data)<totalRounds && !career::detail::lockActive(data);}
inline std::string serial(std::string_view prefix,int i) {return std::string(prefix)+(i<10?"0":"")+std::to_string(i);}
inline std::uint64_t seed(const Json& data) {return data["seed"].as_unsigned();}
inline std::string edition(const Json& data) {return std::to_string(seed(data))+"/"+std::to_string(year(data));}
inline std::string period(int round) {return serial("R",round);}
inline std::string roundLabel(const Json& data) {return period(rounds(data)+1);}
inline std::string bill(int amount) {return "   -£"+std::to_string(amount)+"k";}
inline int floorDivide(int value,int divisor) {return value>=0 ? value/divisor : (value+1)/divisor-1;}
inline void charge(Json& data,int cost) {
    require(cost>=0 && cost<=available(data),"Insufficient funds after reserves.");
    add(data,"funds",-cost);
}
inline void requireOpen(const Json& data) {
    require(data.contains("market"),"Open a constructor career first.");
    require(open(data),"Complete the weekend or open the next winter to change the car.");
}
inline void bounds(int v,int lo,int hi,std::string_view message) {require(in(v,lo,hi),message);}
inline void numeric(double v,double lo,double hi,std::string_view message) {require(v>=lo && v<=hi,message);}
inline void stepped(int v,int lo,int hi,int step) {
    require(in(v,lo,hi) && (v-lo)%step==0,"Invalid garage setup.");
}
inline void fields(const Json& object,std::initializer_list<std::string_view> required,std::string_view message) {
    require(object.is_object() && object.size()==required.size(),message);
    for (auto key:required) require(object.contains(key),message);
}
inline void size(const Json& data,std::size_t rows,std::string_view message) {
    require(data.is_array() && data.size()==rows,message);
}
template<class Set>
int indexOf(const Set& set,std::string_view name) {
    const auto k=std::ranges::find(set,name);
    return k==set.end()?-1:static_cast<int>(k-set.begin());
}
inline const Json& rowOrNull(const Json& data,std::size_t index) {
    static const Json none;
    return data.is_array() && index<data.size() ? data.at(index) : none;
}

int planning(const Json& office);
int designSkill(const Json& office,int department);
void completeOffice(Json& office);
int output(const Json& data,int department);
void learn(Json& data,int department,int gain);
void completeJob(Json& data,std::string_view part);
Json* jobFor(Json& data,std::string_view part);
const Json* jobFor(const Json& data,std::string_view part);
int duration(const Json& data,std::string_view part,int work);
std::string projectIssue(const Json& data,std::string_view part,int work);
void schedule(Json& data,std::string_view part,int work,Json quote={},Json office={});
void synchronizeJobs(Json& data);
int wingStage(const Json& data);
Wings readWing(const Json& value);
Json wingJson(const Wings& wing);
bool hasWing(const Wings& wing);
void applyDrawing(VehicleSetup& fitted,const Json& drawing);
void applyGarage(VehicleSetup& car,const Json& setup,std::size_t seat);
void validateGarage(const Json& setup,int year);
career::SessionSpec worksSession(const career::Career& book);
void validateTrial(const Trial& result,bool fullTrace=false);

Json newParts(bool wings);
Json newMaterials();
Json newResearch();
void issueWings(Json& data);
void validateParts(const Json& data);
void validateMaterials(const Json& data);
void validateResearch(const Json& data);
void validateTunnel(const Json& data);
void validateEngines(const Json& data);
void validateBriefs(const Json& data);
void validateInnovation(const Json& data);
void deliverProduction(Json& data,int family);
void deliverTub(Json& data);
void deliverResearch(Json& data,int department);
void deliverBriefs(Json& data);
void classifyBrief(Json& data,const career::SessionSpec& session,const career::Classification& result,
                   const Json& hardware);
void classifyInnovation(Json& data,const career::SessionSpec& session,const career::Classification& result);
void finishParts(Json& data,const Json& grid,const Json& hardware);
void finishMaterials(Json& data,const Json& grid,const Json& hardware);
void finishResearch(Json& data,const career::SessionSpec& session,const career::Classification& result);
void finishEngines(Json& data,const career::SessionSpec& session,const Json& hardware);
Json partLineup(const Json& data,std::size_t seat);
Json buildModification(const Json& data,std::size_t seat,bool prototype=true);
Json prototypeModification(const Json& data,int department);
Json activeDrawing(const Json& data);
void fitModification(VehicleSetup& car,const Json& mod);
void fitParts(VehicleSetup& car,const Json& parts,std::optional<Health*> health,std::optional<int> replacement={});
void resetEngines(Json& data);
void motorWinter(Json& data);
void motorRound(Json& data,const career::SessionSpec&,const career::Classification&);
std::optional<Supplier> contracted(const Json& data,int team);
Json engineAllocation(const Json& data,const career::SessionSpec& session);
Json engineTelemetry(const EngineUnitState& unit);
EngineUnitState readUnit(const Json& unit);
std::string engineFailure(const Json& unit);
Json pickUnit(const Json& allocation,std::size_t entry,SessionRole role);
int runningMode(const Json& allocation,std::size_t entry,SessionRole role);
void captureEngineRun(Json& allocation,const Json& report,int round,SessionRole role);
PowertrainSpec powertrain(int year,int team,double hp,bool turbo,const Json& supply);

} // namespace df::factory::detail
