#pragma once

#include "career.hpp"
#include "random_stream.hpp"
#include <algorithm>
#include <cmath>
#include <limits>
#include <set>

namespace df::career::detail {

inline constexpr int seasonRounds=12;
inline constexpr std::array juniorRounds{2,6,10};
inline constexpr std::array<std::string_view,seasonRounds> stockCalendar{
    "Goldstone","Aleph_Park","Farang","Villa","Clementine","Sandwort","Mozarelli","Marin_Beach",
    "Azelia","Del_Lago","Mizuki","Jasmine"
};
inline constexpr std::array<std::string_view,3> stockTeams{"Wren Racing","Vela Corse","Ecurie Nord"};
inline constexpr std::array<Colours,4> playerPaint{{{15,84,76},{93,48,112},{157,77,12},{54,65,73}}};
inline constexpr std::array<std::string_view,3> departments{"engine","chassis","reliability"};
inline constexpr std::array<std::string_view,5> entryKinds{"Regular","Guest","Customer","Local","Factory"};

inline void require(bool condition,std::string_view message) {
    if (!condition) throw std::runtime_error(std::string(message));
}
inline const Json& optional(const Json& row,std::string_view key) {
    static const Json null;
    const auto value=row.find(key);
    return value ? *value : null;
}
inline int integer(const Json& row,std::string_view key) { return row[key].get<int>(); }
inline int count(const Json& rows) { return static_cast<int>(rows.size()); }
inline bool in(int value,int low,int high) { return value>=low && value<=high; }
inline int integer(RandomStream& rng,int low,int high) {
    return low+static_cast<int>(rng.below(static_cast<unsigned>(high-low+1)));
}
inline void add(Json& row,std::string_view key,int delta) { row[key]=row.value(key,0)+delta; }
inline const Json& item(const Json& rows,int i) { return rows.at(static_cast<std::size_t>(i)); }
inline Json& item(Json& rows,int i) { return rows.at(static_cast<std::size_t>(i)); }
inline const Json::Array& array(const Json& row,std::string_view key) { return row[key].as_array(); }
inline std::string str(const Json& row,std::string_view key) { return row[key].get<std::string>(); }
inline bool flag(const Json& row,std::string_view key) { return row[key].get<bool>(); }
inline bool present(const Json& row,std::string_view key) { return !optional(row,key).is_null(); }
inline bool has(const Json& rows,const Json& value) {
    return std::ranges::find(rows.as_array(),value)!=rows.as_array().end();
}
inline std::uint32_t roundSeed(std::uint32_t seed,int round) {
    return seed+1009u*static_cast<unsigned>(round);
}
inline int roundEven(double x) {
    // Python's round chooses the even integer at an exact half.
    const auto floor=static_cast<int>(std::floor(x));
    const auto fraction=x-floor;
    return fraction>0.5 || (fraction==0.5 && floor%2!=0) ? floor+1 : floor;
}

template<class Range> Json toArray(const Range& values) {
    Json::Array out;
    for (const auto& value:values) out.emplace_back(value);
    return Json::array(std::move(out));
}
template<class T,std::size_t N=gridSize> std::array<T,N> toFixed(const Json& data) {
    const auto& raw=data.as_array();
    require(raw.size()==N,"Invalid array size in career data.");
    std::array<T,N> result;
    std::ranges::transform(raw,result.begin(),[](const Json& value) { return value.get<T>(); });
    return result;
}

inline Json stockDesign(int engine=0,int chassis=0,int reliability=0) {
    return Json::object({{"engine",engine},{"chassis",chassis},{"reliability",reliability}});
}
inline Json& season(Json& data) { return data.contains("market") ? data["season"] : data; }
inline const Json& season(const Json& data) { return data.contains("market") ? data["season"] : data; }
inline bool lockActive(const Json& data) {
    return present(season(data),"checkpoint") || present(optional(data,"campaign"),"interruption");
}
inline void note(Json& data,std::string text) { data["journal"].push_back(std::move(text)); }
inline int year(const Json& data) {
    if (const auto* market=data.find("market")) return integer(*market,"year");
    return optional(data,"formula").value("year",firstYear);
}

bool label(std::string_view value,std::size_t max=32);
bool teamName(std::string_view value);
bool circuitStem(std::string_view value);
std::vector<std::string> strings(const Json& data);
std::vector<std::string> calendar(const Json& season);
Json newSeason(const Founding& options,std::uint32_t seed);
void validateDocument(const Json& data);
void upgradeDocument(Json& data);

const std::vector<std::string>& firstNames();
const std::vector<std::string>& lastNames();
std::string surname(std::string_view name);
Json newMarket(std::uint32_t seed);
Json newDriver(int id,std::string name,int age,int ask,double pace,double scatter,double attack);
Json newDeal(int driver,int salary,int bonus,int years);
int existingSeat(const Json& market,int driver);
void recruitTrainee(Json& market,RandomStream& rng,const Json& world);
int asking(const Json& driver);
int reserves(const Json& data);
int payroll(const Json& data);
void fillRivals(Json& market,RandomStream& rng,const std::set<int>& priority={});
void bankStandings(Json& data);
void advanceMarket(Json& data);
Quote makeQuote(const Json& data,int seat,int driver,int salary,int bonus,int years);

struct RaceRecord {
    std::string track;
    std::uint32_t seed=0;
    Classification result;
    Json entry;
    static RaceRecord load(const Json& row);
    Json save() const;
    void validate(std::string_view track,std::uint32_t seed,int distance) const;
    std::optional<int> winner() const;
    std::optional<int> pole() const;
    int position(int car) const;
    int points(int car) const;
};

void validateEntry(const Json& reg,const Json& entry);
std::vector<Standing> standings(const Json& season,bool constructors,int through,
                                const std::vector<std::string>& teams,const std::vector<std::string>& names);
Json timesJson(const Times& times);
Times readTimes(const Json& column);
Json& memories(Json& data);
const Json& memories(const Json& data);

Json newAero();
Json technicalOffices(std::uint32_t seed);
void developRivals(Json& data,RandomStream& rng);
void finishAeroRound(Json& data);
void newAeroYear(Json& data);
void updateGround(Json& data,int oldYear);
void setFloor(Json& data,bool tunnels,std::array<int,2> ride);
EraRules currentRules(const Json& data);
void prepareMainGrid(const Json& data,SessionSpec& spec);
std::vector<std::string> activeNames(const Json& data);

Json newWorld(Json& data,const Founding& options,const Config& config);
void openWorldSeason(Json& data,const std::filesystem::path& assets={},const std::filesystem::path& home={});
void closeWorldSeason(Json& data,bool retiring);
void defaultInvitation(Json& data);
void fileInvitation(Json& data,const Invitation& invitation);
void finishWorldRound(Json& data,const RaceRecord& result,const Classification& classification);
int nationality(const Json& data,int driver);
std::optional<SessionSpec> supportSession(const Json& data);
void finishSupport(Json& data,const SessionSpec& spec,const Classification& classification);
void promoteChampion(Json& data);
Json makeCup(const Json& data,const Config& config,bool junior,const Json& other);
int cupYear(const Json& cup);
void validateCup(const Json& cup,int countries,std::uint32_t seed,bool junior);
void signWorldAgreement(Json& data,int seat);
void registerWorldContracts(Json& data);
void worldAccountsRound(Json& data,const RaceRecord& result,const Classification& classification);
void worldAccountsWinter(Json& data);
void openVenues(Json& data,const std::filesystem::path& assets,const std::filesystem::path& home);
void openCongress(Json& data);
void closeCongress(Json& data,bool retiring);
void congressRound(Json& data,const RaceRecord& result,const Classification& classification);
void sponsorAcademy(Json& data,int club);
bool medicallyFit(const Json& data,int driver);
void openChassisArchive(Json& data);
void recordChassis(Json& data,const RaceRecord& result,const Classification& classification,Json& archive);
void archivedChassisSetup(const Json& data,SessionSpec& spec);

} // namespace df::career::detail
