#pragma once

#include "career.hpp"
#include "damage.hpp"
#include "race.hpp"
#include <stop_token>

namespace df {
class Race;

namespace factory {

inline constexpr std::array<std::string_view,5> departments{
    "Aerodynamics","Chassis","Powertrain","Suspension","Reliability"
};
inline constexpr std::array<std::string_view,7> facilities{
    "Design office","Machine shop","Fabrication","Materials lab","Wind tunnel","Engine dyno","Suspension rig"
};
inline constexpr std::array<std::string_view,4> families{"Gearbox","Suspension","Brakes","Wing assembly"};
inline constexpr std::array<std::string_view,4> methods{"Standard","Precision","Rush","Rework"};

struct Plan {
    std::string title, detail, issue, forecast;
    int cost=0, annual=0;
};
enum class Workforce { hire, dismiss, move, upgrade };
enum class SessionRole { practice, qualifying, race };

// Career integration hooks run within the owning career transaction. The
// classification hook runs after appending the classified Grand Prix.
void initialize(Json& document);
void validate(const Json& document);
void winter(Json& document);
void classify(Json& document,const career::SessionSpec& session,const career::Classification& result);
void openInnovation(Json& document);
void amendInnovation(Json& document);
Json sessionHardware(const Json& document,const career::SessionSpec& session);
VehicleSetup fit(const career::SessionSpec& session,std::size_t entry,SessionRole role=SessionRole::race);
Health startingHealth(const career::SessionSpec& session,std::size_t entry,SessionRole role=SessionRole::race);
std::optional<EngineUnitState> startingEngine(const career::SessionSpec& session,std::size_t entry,
                                               SessionRole role=SessionRole::race);
int revision(const career::SessionSpec& session,std::size_t entry,SessionRole role=SessionRole::race);
Json captureHardware(const Race& race,SessionRole role=SessionRole::race);
Json betweenRuns(career::SessionSpec& working,const Race& race,SessionRole completed);
Json buildArchive(const career::SessionSpec& session,const Race& race);
void applyService(const career::SessionSpec& session,std::size_t entry,Vehicle& vehicle,Health& health);

int rate(const career::Career& book,int department);
int readyRound(const career::Career& book,std::string_view part);
Plan workforcePlan(const career::Career& book,Workforce kind,int index,int grade=0,int target=0);
void manage(career::Career& book,Workforce kind,int index,int grade=0,int target=0);
Plan developmentPlan(const career::Career& book,std::string_view part,std::string_view method);
void develop(career::Career& book,std::string_view part,std::string_view method="standard");
void commissionWings(career::Career& book,bool rig=false);
void trimWings(career::Career& book,std::size_t seat,int front,int rear);
void setSuspension(career::Career& book,Json pair);
void setBrakes(career::Career& book,Json pair);
void applyWeekendSetup(Json& season,const Json& changes,int year);
void setGearbox(career::Career& book,Json pair);

struct Modification {
    int hp=0,kg=0,grip=0,wear=0;
    friend bool operator==(const Modification&,const Modification&)=default;
};
struct ResearchPlan {
    std::string_view name, aim;
    int department, method, skill, cost, rounds, risk, upside;
    Modification target;
    friend bool operator==(const ResearchPlan&,const ResearchPlan&)=default;
};
ResearchPlan researchPlan(const career::Career& book,int department,int method);
void fundResearch(career::Career& book,const ResearchPlan& plan);
void fitResearch(career::Career& book,int seat,std::optional<int> department);

struct TrialLap {
    double seconds=0,topSpeed=0,cornerSpeed=0;
    std::array<double,3> sectors{};
    std::array<double,120> speeds{};
};
struct Trial {
    TrialLap reference, candidate;
};
using Stopwatch=std::function<Trial(const career::SessionSpec&,std::size_t,const VehicleSetup&,const VehicleSetup&)>;
Trial testResearch(career::Career& book,int department,const Stopwatch& drive);
Stopwatch trackTrials(const std::filesystem::path& assets,const std::filesystem::path& home,DriverModel model,
                      std::stop_token cancel={});

void fileBrief(career::Career& book,int target);
void decideDrawing(career::Career& book,int issueYear,int drawing,bool approve);
Json compareDrawings(career::Career& book,int issueYear,int seat,const std::array<int,2>& circuits,const Stopwatch& drive);
void releaseDrawing(career::Career& book,int issueYear,int drawing);
void orderDrawingSpare(career::Career& book,int issueYear);
void assignDrawing(career::Career& book,int issueYear,int seat);

inline constexpr std::array<std::string_view,6> knowledgeRoutes{
    "Study on track","Hire chief designer","Supplier briefing","Pay informant","Bribe inspector","Stolen blueprints"
};
void innovationBrief(career::Career& book,int target,int funding);
void discardConcept(career::Career& book,std::string_view conceptName);
Json innovationQuote(const career::Career& book,std::string_view conceptName,std::optional<int> route={},int donor=-1);
void startInnovation(career::Career& book,std::string_view conceptName,std::optional<int> route={},int donor=-1);
void testInnovation(career::Career& book);
void installPatent(career::Career& book,int patent);

struct Sample {
    int material, layup, quality;
    int cost() const;
    int rounds() const;
    int mass() const;
    int stiffness() const;
    int transfer() const;
    int life() const;
    double peakLoad() const;
    double bendLoad(double mm) const;
};
Sample previewSample(const career::Career& book,int material,int layup);
Sample testSample(career::Career& book,int material,int layup);
void buildTub(career::Career& book,int seat,int material,int layup);
void repairTub(career::Career& book,int seat);

struct ProductionOrder {
    int family, method, number, spec, skill;
    int work() const;
    int cost() const;
    std::pair<int,int> tolerance() const;
    int rejectRate() const;
    friend bool operator==(const ProductionOrder&,const ProductionOrder&)=default;
};
ProductionOrder productionOrder(const career::Career& book,int family,int method,int number=0);
void manufacture(career::Career& book,const ProductionOrder& order);
void storePart(career::Career& book,int family,int number,std::string_view destination);
int partIndex(const Json& part);

struct TunnelBalance {
    int front, rear, drag;
    int load() const {return front+rear;}
    std::optional<double> bias() const;
    std::optional<double> efficiency() const;
};
TunnelBalance measure(const Wings& wings,int kmh,std::optional<Floor> floor={},int resolution=1);
int tunnelSlots(const career::Career& book);
std::size_t recordTunnel(career::Career& book,int seat,std::string_view track,int frontA,int rearA,int frontB,int rearB);
Trial testTunnel(career::Career& book,std::size_t run,const Stopwatch& drive);

struct Supplier {
    std::string key;
    std::string_view name, layout;
    EngineFamily family;
    bool turbo, works;
    int fee;
    double power, wear;
    int price, days;
};
std::vector<Supplier> suppliers(int year,bool turbo);
Supplier supplier(int year,std::string_view key);
void signSupplier(career::Career& book,std::string_view key);
int motorPrice(const career::Career& book,std::string_view mode,std::string_view key={},bool rights=false);
void commissionMotor(career::Career& book,std::string_view mode,std::string_view key={},bool rights=false);
void developMotor(career::Career& book);
void supplyMotor(career::Career& book,int team);
void orderEngine(career::Career& book,int seat,int slot,std::string_view kind);
void exchangeEngines(career::Career& book,int seat,int slot,int otherSlot);
void workshopOrder(Json& allocation,int seat,int slot,std::string_view work);
enum class IgnitionWork { cold, standard, hot, plugs, electrics };
struct IgnitionWorkshop {
    std::string serial;
    EngineUnitState engine;
    int funds=0,minutes=0;
    std::array<bool,5> allowed{};
};
std::optional<IgnitionWorkshop> inspectIgnitionWorkshop(const career::SessionSpec& session,std::size_t seat,const Race* previous=nullptr);
void serviceIgnitionWorkshop(career::SessionSpec& session,std::size_t seat,IgnitionWork work,const Race* previous=nullptr);
int dayAt(int rounds);

DynoReport referenceDyno(const career::Career& book,int mode=1);
std::pair<std::size_t,DynoReport> testEngine(career::Career& book,const EngineTune& tune,int mode=1);
void commissionEngine(career::Career& book,std::size_t test);
void fitRevision(career::Career& book,int seat,int slot,int revision);

} // namespace factory
} // namespace df
