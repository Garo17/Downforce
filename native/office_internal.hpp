#pragma once

#include "office.hpp"
#include "career_internal.hpp"

namespace df::office::detail {
using namespace career::detail;

template<class Document> auto& world(Document& data) { return data["campaign"]; }
template<class Document> auto& treasury(Document& data) { return world(data)["treasury"]; }
template<class Document> auto& sponsors(Document& data) { return world(data)["sponsors"]; }
template<class Document> auto& contracts(Document& data) { return world(data)["contracts"]; }
template<class Document> auto& profiles(Document& data) { return world(data)["profiles"]; }
template<class Document> auto& press(Document& data) { return world(data)["press"]; }
template<class Document> auto& market(Document& data) { return data["market"]; }
template<class Document> auto& driver(Document& data,int uid) { return item(market(data)["drivers"],uid); }
template<class Document> auto& deal(Document& data,int seat) { return item(market(data)["seats"],seat); }
template<class Document> auto& staff(Document& data) { return season(data)["staff"]; }

inline int rounds(const Json& data) { return count(season(data)["records"]); }
inline int available(const Json& data) { return integer(data,"funds")-reserves(data); }
inline bool isFounded(const Json& data) { return data.contains("campaign") && flag(world(data),"founded"); }
inline void gp1(const Json& data) { require(isFounded(data),"Complete the GP1 historical seasons first."); }
inline void unlocked(const Json& data) { require(!lockActive(data),"Finish the current weekend first."); }
inline void editable(const Json& data) {
    require(data.contains("market") && rounds(data)<seasonRounds,"The team office reopens in winter.");
    unlocked(data);
}
inline bool started(const career::Classification& result,std::size_t car) {
    const auto& reason=result.reasons[car];
    return result.finish[car] || result.laps[car] || (reason!="Boycott" && reason!="Withdrawn" && reason!="No start" && reason!="DNS");
}
inline int rank(const career::Classification& result,int car) {
    return static_cast<int>(std::ranges::find(result.order,car)-result.order.begin());
}
inline int divFloor(int a,int b) { return a/b-(a<0 && a%b!=0); }
inline double unit(double x) { return std::clamp(x,0.,1.); }
inline void rating(Json& row,std::string_view key,int amount) { row[key]=std::clamp(integer(row,key)+amount,0,100); }
inline std::array<std::string_view,8> funds{"Motor Union","National Bank","Club Holdings"};

void draw(Json& data,int amount,std::string reason,bool mandatory=false);
void credit(Json& data,int amount,std::string reason,bool revenue=true);
void goodwill(Json& data,int amount);
void reputation(Json& data,std::string_view sponsor,int amount);
std::string display(std::string track);
std::string roundTag(int round);

void validateCommercial(const Json& data);
void winterCommercial(Json& data);
void prepareCommercial(const Json& data,career::SessionSpec& session);
void classifyCommercial(Json& data,const career::SessionSpec& session,const career::Classification& result);

void validateContracts(const Json& data);
void winterContracts(Json& data);
void registerContracts(Json& data);
void classifyContracts(Json& data,const career::SessionSpec& session,const career::Classification& result);
void settleContracts(Json& data);

void validatePress(const Json& data);
void openPress(Json& data);
void roundPress(Json& data,const career::SessionSpec& session,const career::Classification& result);

void initializeStaff(Json& data);
Json initialStrategist(std::uint64_t seed,int team=0);
void validateStaff(const Json& data);
void winterStaff(Json& data);
void registerStaff(Json& data);
void prepareStaff(const Json& data,career::SessionSpec& session);
void classifyStaff(Json& data,const career::SessionSpec& session,const career::Classification& result);

void validateProfiles(const Json& data);
void validateSessionForm(const Json& data);
void winterProfiles(Json& data);
void prepareProfiles(const Json& data,career::SessionSpec& session);
void classifyProfiles(Json& data,const career::SessionSpec& session,const career::Classification& result);
void changeTrust(Json& data,int uid,double amount);
int temperament(const Json& data,std::string_view name);

} // namespace df::office::detail
