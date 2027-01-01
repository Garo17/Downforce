#pragma once

#include "json.hpp"
#include <array>
#include <functional>
#include <optional>

namespace df { enum class Drill; }
namespace df::career {

inline constexpr std::size_t gridSize=6;
inline constexpr int firstYear=1967, lastHistoricalYear=1999, firstHeatYear=1947;
inline constexpr std::array distances{1,3,5,10,20,30,50};
inline constexpr std::array<std::string_view,4> weatherModes{"dry","showers","rain","random"};
inline constexpr std::array<std::string_view,2> reliabilityModes{"normal","off"};
inline constexpr std::array<std::string_view,3> origins{"Privateer","Coachbuilder","Engine works"};
inline constexpr std::array<std::string_view,4> paints{"Racing green","Royal plum","Burnt orange","Graphite"};
inline constexpr std::array<std::string_view,7> ambitions{
    "Independent champion","Win with our own engine","Junior to world champion","Safety pioneer",
    "Stay independent","Grand Prix victories","Engineering firsts"
};

using Positions=std::array<int,gridSize>;
using Times=std::array<std::optional<double>,gridSize>;
using Colours=std::array<int,3>;
inline constexpr Positions carOrder{0,1,2,3,4,5};
inline constexpr Positions standardPoints{9,6,4,3,2,1};

enum class Mode { Championship, Quick, GP1 };
enum class SessionKind { Championship, Historical, Junior };
enum class EntryKind { Regular, Guest, Customer, Local, Factory };

struct Founding {
    Mode mode=Mode::GP1;
    std::uint32_t seed=0;
    std::string name="Meridian";
    int paint=0, origin=0, laps=3;
    std::string weather="random", reliability="normal";
    int base=0, ambition=0;
    bool ironman=false;
};

Founding defaultsFor(Mode mode);

inline constexpr int firstChampionshipEra=1977, lastChampionshipEra=1989;

struct ChampionshipEntry {
    int year=firstYear;
    bool turbo=false, tunnels=false;
    std::array<int,2> ride{1,1};
    Json setup=Json::object();
};

class Config {
public:
    Config();
    explicit Config(Json complete);
    static Config load(const std::filesystem::path& home);
    const Json& document() const { return data_; }
    int nation(std::uint32_t seed,int driver) const;
    int host(std::string_view circuit) const;
    int distance(int first,int second) const;
private:
    Json data_;
};

// Local circuit edits shadow bundled assets. The resolver also supports packed
// assets by leaving SessionSpec::path empty when no source folders were supplied.
std::filesystem::path circuitPath(const std::filesystem::path& assets,std::string_view stem,
                                  const std::filesystem::path& home={});

struct EraRules {
    int year=firstYear; // Physical formula used beyond 1999 remains the 1999 formula.
    bool turboAllowed=false, turboRequired=false, refuelling=true;
    double naturallyAspiratedLitres=3.0;
    std::optional<int> fuelLitres;
    std::optional<double> manifoldBar;
    bool tunnelsAllowed=false, lowWingMounts=false;
    int minimumRideMm=0, safety=1, testingLimit=4, powerLimit=0;
    Positions points=standardPoints;
    int drop=2;
    std::optional<int> tank(bool turbo) const;
    friend bool operator==(const EraRules&,const EraRules&)=default;
};

EraRules periodRules(int year,int completedRounds=0);

struct GridDriver {
    int uid=-1;              // Driver market ID, or cup ID for a support heat.
    int carNumber=0, team=0, nation=-1, modelSlot=0;
    std::string name, teamName;
    Colours paint{};
    double pace=1.0, scatter=0.0, attack=0.5, powerScale=1.0;
    bool nominated=true, turbo=false, tunnels=false;
    int ride=1;
    Json design, learning;
};

struct SessionSpec {
    SessionKind kind=SessionKind::Championship;
    int year=firstYear, round=0, laps=0, layout=0;
    std::uint32_t seed=0;
    std::string track, weather, reliability;
    std::filesystem::path path;
    bool qualifyingRequired=false, ironman=false;
    EraRules rules;
    std::array<GridDriver,gridSize> grid;
    Json entry, setup, checkpoint;
};

// Positions contain indices into the six-car entry. Timing, laps, reasons and
// learning are in entry order. A missing finish time represents a retirement.
struct Classification {
    Positions grid=carOrder, order=carOrder, laps{};
    Times qualifying{}, finish{};
    std::array<std::string,gridSize> reasons{};
    std::optional<std::pair<int,double>> fastest;
    std::string weather="DRY";
    bool completed=true, qualified=false;
    std::uint64_t clocks=0;
    int contacts=0;
    std::array<Json,gridSize> learning{};
    Json archive; // Optional session-supplied engine names and photo exposures.
    Json hardware; // Run distances, condition and component tallies from the fitted race cars.
    Json mechanics;
};

struct Standing {
    int index=0, points=0, gross=0, starts=0, wins=0, podiums=0, poles=0, fastest=0, retirements=0;
    bool excluded=false;
    std::string name;
    std::vector<int> scores, dropped; // Round indices are zero-based.
};

struct Driver {
    int id=0, age=0, asking=0, nation=-1;
    int starts=0, wins=0, podiums=0, poles=0, fastest=0, retirements=0, points=0, titles=0;
    std::optional<int> seat;
    bool retired=false;
    std::string name;
    double pace=1, scatter=0, attack=.5;
};

struct Quote {
    bool accepted=false;
    int counter=0, buyout=0, severance=0, reserve=0;
    std::string message;
    int fee() const { return buyout+severance; }
};

struct Invitation {
    EntryKind kind=EntryKind::Regular;
    int driver=-1, omitted=5;
    std::string privateer;
    bool supported=false;
};

struct Start {
    SessionKind kind=SessionKind::Championship;
    int year=firstYear, round=0, carNumber=0, position=0, laps=0;
    std::string track, driver, team, reason;
    std::optional<double> finish;
    std::optional<int> frame; // Stable index into the campaign chassis register.
};

struct Retrospective {
    int rounds=0, seasons=0, wins=0, podiums=0, poles=0, engineWins=0;
    int independentTitles=0, bestIndependentRun=0, patents=0, firsts=0, winningDesigns=0;
    int protection=0, support=0, injuries=0, cash=0, pendingCases=0;
    std::vector<int> positions, constructorTitles;
    std::vector<std::string> driverTitles, graduates;
    std::optional<Start> firstWin;
    std::array<int,7> progress() const;
};

class Career {
public:
    using Mutation=std::function<void(Json&)>;

    static Career create(const Founding& options,const Config& config={});
    static Career enterChampionship(const Founding& options,const ChampionshipEntry& entry);
    static Career load(Json document);
    static Career open(const std::filesystem::path& path);
    void save(const std::filesystem::path& path) const;
    const Json& document() const { return data_; }
    const Json& season(int year=0) const;
    const Json& campaign() const;
    void mutate(const Mutation& mutation);

    Mode mode() const;
    int year() const;
    int rounds() const;
    int raceDistance() const;
    bool winter() const;
    bool founded() const;
    bool complete() const;
    bool retired() const;
    bool decisionDue() const;
    bool ironman() const;
    int funds() const;
    int reserved() const;
    int due() const;
    int available() const { return funds()-reserved(); }
    std::vector<std::string> teams(int year=0) const;
    std::vector<std::string> names(int year=0) const;
    std::vector<std::string> calendar(int year=0) const;
    std::string currentTrack() const;
    std::vector<Driver> roster(bool includeRetired=false) const;
    std::vector<Standing> standings(bool constructors=false,std::optional<int> through={},int year=0) const;
    std::optional<Start> lastStart(int driver) const;
    Retrospective retrospective() const;
    EraRules rules() const;

    Quote quote(int seat,int driver,int salary,int bonus,int years) const;
    Quote sign(int seat,int driver,int salary,int bonus,int years,const Mutation& specialist={});
    void registerSeason(const Mutation& specialist={});
    void fileEntries(const Invitation& invitation);
    void sponsorJunior(int club);
    void setTurbo(bool turbo);
    void trainCrew(Drill job);
    void swapMechanics(int first,int second);
    void setGround(bool tunnels,std::array<int,2> ride={1,1});

    std::optional<SessionSpec> nextSession(const std::filesystem::path& assets={},
                                           const std::filesystem::path& home={}) const;
    // Use one transition transaction for the classification and specialist
    // data to leave the entire career unchanged if either fails validation.
    void submit(const SessionSpec& session,const Classification& result,const Mutation& specialist={});
    void advance(const Mutation& specialist={});
    void advance(const std::filesystem::path& assets,const std::filesystem::path& home,const Mutation& specialist={});
    void retire(const Mutation& specialist={});

private:
    explicit Career(Json data) : data_(std::move(data)) {}
    Json data_;
};

} // namespace df::career
