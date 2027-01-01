#pragma once

#include "career.hpp"

namespace df { class Race; struct Strike; }

namespace df::federation {

inline constexpr std::array<std::string_view,7> measures{
    "Crash protection","Limit engine power","Permit fuel stops","Ban fuel stops",
    "Extra test permits","Restrict testing","Review a device"
};
inline constexpr std::array<std::string_view,4> grounds{
    "Bodywork","Engine output","Materials","Copied drawings"
};
inline constexpr std::array<std::string_view,4> stages{
    "Provisional entry","Hearing due","Appeal possible","Final"
};
inline constexpr std::array<std::string_view,6> medical{
    "Cleared","Observation","Serious injury","Permanent disability","Career-ending injury","Fatal injury"
};
inline constexpr std::array absence{0,1,4,8,-1,-1};
inline constexpr int adaptedMassKg=2;

// Indices refer to the persisted ledgers, including entries from prior seasons.
std::vector<std::size_t> activeMotions(const career::Career& book);
std::vector<std::string_view> availableMeasures(const Json& document);
std::vector<int> votes(const Json& document,const Json& motion);
std::size_t propose(career::Career& book,std::string_view rule);
std::string persuade(career::Career& book,int nation);
std::string cast(career::Career& book,std::size_t motion,int direction);
std::string lobby(career::Career& book,std::size_t motion,int team);
int lobbyCost(const Json& document,int team);

bool pending(const Json& document,int year,int round);
std::size_t lodge(career::Career& book,int team,std::string_view ground,bool previous=false);
std::string hear(career::Career& book,std::size_t docket);
std::string appeal(career::Career& book,std::size_t docket);
std::string confirm(career::Career& book,std::size_t docket);

std::string sponsorSafety(career::Career& book);
std::string medicalSummary(const Json& document,int driver);
void nominateReserve(career::Career& book,int seat,int driver);

// Career hooks participate in its owning transaction.
void validate(const Json& document);
std::size_t tableMotion(Json& document,std::string rule,std::string cause,int club,std::string device={});
std::string leadingDevice(const Json& document,int team);
std::size_t investigate(Json& document,int team,int evidence,std::string note,std::string device={});
void finishDocket(Json& document);
void settleDocket(Json& document);
void finishSafety(Json& document,const career::Classification& classification);
void replenishSafety(Json& document);

Json safetySetup(const Json& document,const career::SessionSpec& session);
Json assess(std::size_t driver,double seconds,const Strike& strike,std::uint32_t roundSeed,int protection,int facilities);

} // namespace df::federation
