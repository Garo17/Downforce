#pragma once
#include "career.hpp"
#include "random_stream.hpp"
#include "strategy.hpp"
#include "driver_condition.hpp"
#include "office_driver.hpp"
#include "office_strategy.hpp"
#include "federation_control.hpp"
#include <deque>
#include <memory>
#include <stop_token>

namespace df {
namespace equipment { enum class Setting; }
namespace factory {enum class IgnitionWork;}

struct ReferenceLap {
    double pace=0,lap=0;
    int offroad=0,contacts=0;
    bool clean() const {return lap && !offroad && !contacts;}
};
struct PreparedTrack {
    Course course;
    drivers::RoutePolicy policy;
    std::shared_ptr<const drivers::Plan> plan;
    std::vector<ReferenceLap> trials;
    double scale=.76,nominal=0;
};
using Venue=std::shared_ptr<const PreparedTrack>;
class TrainingGround {
    struct Layout {
        std::filesystem::path path;
        std::string revision;
        int level=0;
        Venue venue;
    };
    PracticeCache practice_;
    std::deque<Layout> layouts_;
    DriverModel model_;
public:
    explicit TrainingGround(DriverModel model):model_(std::move(model)) {}
    Venue train(Course course,std::stop_token stop={});
    Venue train(Course course,std::stop_token stop,double* learningSeconds);
    Venue survey(const career::SessionSpec& spec,std::stop_token stop={});
    DriverModel drivers() const {return model_;}
    void clear() {layouts_.clear();practice_.clear();}
};

enum class ClockState { wait,out,fly,done,stop };
inline constexpr std::array<std::string_view,5> clockNames{"WAIT","OUT","FLY","DONE","STOP"};
struct Timing {
    ClockState state=ClockState::wait;
    double lastLine=0,released=-1;
    std::vector<std::optional<double>> laps;
    std::array<std::optional<double>,3> sectors{},bestSectors{};
    std::optional<double> best;
    std::string reason;
    int valid() const;
};
struct DriverOrder {
    int pace=1,mixture=1;
    drivers::Tactic tactic=drivers::Tactic::race;
    bool saveOil=false;
    bool operator==(const DriverOrder&) const=default;
};
enum class OrderField {pace,mixture,tactic,oil};
struct SessionChoice {
    Run run=Run::race;
    int laps=3,hour=-1;
    std::optional<std::size_t> seat;
    std::optional<Sky> sky;
    std::array<int,2> release{},tyre{-1,-1},set{-1,-1},pace{-1,-1};
    std::array<Pressure,2> pressure{standardTyrePressure,standardTyrePressure};
    StrategySettings strategy;
    bool safetyCar=false;
    bool formation=false,gridSequence=true,periodTiming=true,forwardBoardCrossings=true;
    bool marshalRecovery=true;
    std::array<std::optional<LaunchPlan>,2> launch{};
};
struct RunReport {
    Run run;
    unsigned ticks=0;
    career::Positions grid=career::carOrder;
    std::array<Timing,6> timing;
    std::array<DriverOrder,6> orders;
    career::Positions order=career::carOrder;
    std::optional<int> winner;
    double lastFlag=0;
    bool finished=false;
};
career::Positions startingOrder(unsigned seed);
career::Positions timingOrder(const std::array<Timing,6>& times,unsigned seed);

class Weekend {
    friend struct legacy::Anchor;
    career::SessionSpec spec_;
    career::SessionSpec physical_;
    DriverModel model_;
    Venue venue_;
    std::unique_ptr<Race> race_;
    std::unique_ptr<office::DriverSession> mind_;
    std::unique_ptr<office::StrategistSession> strategist_;
    std::optional<federation::RaceControl> control_;
    std::array<int,2> revisions_{};
    Allocation stock_;
    PitLane lane_;
    std::array<std::optional<drivers::Learning>,6> learning_;
    std::array<std::optional<RandomStream>,6> offsets_;
    std::array<double,6> scatter_{},lastGate_{};
    std::array<std::size_t,6> gate_{},completed_{};
    std::array<int,6> learned_{};
    std::array<DriverCondition,6> bodies_;
    std::array<int,6> fit_{};
    RandomStream rng_;
    std::deque<int> queue_;
    double next_=0,deadline_=0,limit_=0,grace_=0;
    bool banked_=false;
    unsigned countdown_=0;
    career::Classification result_;
    SessionChoice choice_;
    struct BoardOrder {
        static constexpr unsigned all=15;
        DriverOrder order;
        bool loan=false;
        unsigned fields=all;
        DriverOrder appliedTo(DriverOrder current) const;
    };
    std::array<std::optional<BoardOrder>,2> boardOrders_{};
    bool applyOrder(std::size_t,const DriverOrder&,bool);
    bool canPostBoard(std::size_t) const;
    void readBoards(const std::array<bool,2>& previouslyTimed);
    RunReport report_{};
    std::vector<RunReport> preceding_;
    std::uint64_t clocks_=0;
    std::optional<unsigned> legacyTimedSeed_;
    unsigned sessionSeed_=0;
    struct Warmup {
        struct Box {
            int slot=0,origin=0;
            double x=0,y=0,z=0,heading=0,station=0;
        };
        std::array<Box,6> boxes{};
        int tick=-1,travel=0,end=0;
        double length=0,duration=0,cruise=0;
    } warmup_;
    void prepareFormation(int tick);
    void advanceFormation();
    void prepareStarts();
    void prepareStart(int slot);
    void startLights(Input input);
    Json surface_;
    bool equipmentCarry_=false;
    DriverRng driverRng_;
    void release();
    void timedStep();
    void raceStep();
    void orders();
    void lean(std::size_t i);
    void splits(std::size_t i);
    void line(std::size_t i,bool valid);
    void bank();
    void storePracticeSetups();
    void setupRace(RaceSettings&,const Forecast&);
    void setupTimed(RaceSettings&,const Forecast&);
    bool active(std::size_t i) const;
    void applyEquipment();
public:
    bool periodWall() const {return started() && choice_.periodTiming && choice_.run==Run::race &&
        spec_.kind==career::SessionKind::Championship && spec_.setup.contains("safety");}
    bool paperTiming() const {return periodWall() && spec_.year<1984;}
    bool teamRadio() const {return !periodWall() || spec_.year>=1977;}
    bool liveTelemetry() const {return !periodWall() || spec_.year>=1991;}
    bool boardPending(std::size_t i) const {return i<boardOrders_.size() && boardOrders_[i].has_value();}
    DriverOrder requestedOrder(std::size_t i) const {
        const auto current=report_.orders.at(i);
        return boardPending(i)?boardOrders_[i]->appliedTo(current):current;
    }
    const auto& boardOrders() const {return boardOrders_;}
    career::Positions timingPositions() const;
    Weekend(career::SessionSpec spec,Venue venue,DriverModel model);
    Weekend(career::SessionSpec spec,Venue venue,DriverModel model,bool carryEquipment,DriverRng rng=DriverRng::lehmer);
    Weekend(const Weekend&)=delete;
    Weekend& operator=(const Weekend&)=delete;
    static ReferenceLap trial(const Course& course,DriverModel model,double pace,std::stop_token stop={});
    void start(const SessionChoice& choice);
    void step(Input input={});
    void endPractice();
    bool order(std::size_t driver,const DriverOrder& order,bool loan=false);
    bool order(std::size_t driver,OrderField field,int value,bool loan=false);
    office::DriverSession& team() {return *mind_;}
    const office::DriverSession& team() const {return *mind_;}
    int revision(std::size_t seat) const {return revisions_.at(seat);}
    void drive(std::stop_token stop={});
    void delegate(std::stop_token stop={});
    void strategy(std::size_t driver,Strategy plan);
    std::optional<office::StrategyAdvice> advice(std::size_t driver) const;
    std::span<const office::StrategyReview> strategyHistory() const {
        if (!strategist_) return {};
        return strategist_->history();
    }
    bool acceptAdvice(std::size_t driver);
    const federation::RaceControl* federationControl() const {return control_ ? &*control_ : nullptr;}
    bool raceControl(federation::RaceAction action);
    void setSeat(std::optional<std::size_t> seat);
    bool setLaunch(std::size_t seat,LaunchPlan plan);
    unsigned countdown() const {return countdown_;}
    int formationTick() const {return warmup_.tick;}
    int formationEnd() const {return warmup_.end;}
    bool forming() const {return warmup_.tick>=0 && warmup_.tick<warmup_.end;}
    unsigned sessionSeed() const {return started()?sessionSeed_:spec_.seed;}
    std::uint64_t clocks() const {return clocks_;}
    double releaseWait(int driver) const;
    bool started() const {return bool(race_);}
    bool done() const {return started() && banked_;}
    bool complete() const {return done() && report_.run==Run::race;}
    bool qualified() const {return result_.qualified;}
    const auto& learned() const {return learned_;}
    const auto& condition(std::size_t i) const {return bodies_.at(i);}
    double drink(std::size_t i);
    void configureBottle(std::size_t i,int size,bool automatic);
    const auto& report() const {return report_;}
    const auto& history() const {return preceding_;}
    const auto& spec() const {return spec_;}
    // The signed entry remains immutable. This copy carries the fitted equipment through each run.
    const auto& fitted() const {return physical_;}
    DriverRng driverRng() const {return driverRng_;}
    int equipmentVersion() const {return equipmentCarry_?1:0;}
    bool carriesEquipment() const {return equipmentCarry_ || physical_.setup.value("equipment_edited",false);}
    bool canEditSetup() const;
    std::array<int,2> combustionTrims(std::size_t seat) const;
    bool combustionTrimAvailable(std::size_t seat) const;
    void setCombustionTrims(std::size_t seat,std::array<int,2> trims);
    bool faultTrial() const;
    void setFaultTrial(bool active);
    void serviceIgnition(std::size_t seat,factory::IgnitionWork work);
    bool canRetireCar(std::size_t seat) const;
    bool retireCar(std::size_t seat);
    void setupPair(std::string_view key,const Json& pair);
    void setEquipment(std::size_t seat,equipment::Setting setting,int value);
    void steering(std::size_t seat,int ratio,int assist);
    void swapRaceEngineers();
    const Json* bestSheet(std::size_t seat,bool rain) const;
    const auto& choice() const {return choice_;}
    const auto& venue() const {return *venue_;}
    const auto& stock() const {return stock_;}
    void reserve(std::size_t i,int id,Run run);
    Race& race() {return *race_;}
    const Race& race() const {return *race_;}
    PitLane& pits() {return lane_;}
    const PitLane& pits() const {return lane_;}
    const career::Classification& result() const;
};

} // namespace df
