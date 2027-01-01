#pragma once
namespace df::legacy {struct Anchor;}

#include "office.hpp"
#include "gp_driver.hpp"

namespace df::office {

enum class RadioCall { quiet, encourage, calm, press, focus, home };
enum class Meeting { none, reassure, standards, warn, title, free, upgrade };
void pairRaceEngineer(Json& person,double chemistry);

struct DriverMind {
    struct Traits {
        double composure=.6,aggression=.6,bravery=.6,patience=.6,resilience=.6,discipline=.6;
        static Traits from(std::string_view name,double aggression);
    } traits;
    double confidence=.6,morale=.6,pressure=.1,frustration=0,shock=0,stakes=0;
    double commitment=.6,strain=0,paceFactor=1,remaining=0,cooldown=0,incidentWait=0;
    int style=1;
    RadioCall call=RadioCall::quiet;
    bool reluctant=false,nearMiss=false;
    double uptake() const;
    std::string_view mood() const;
    void assess();
    void speak(RadioCall radio,double trust);
    void incident(double severity);
    void lap(bool valid,bool best);
    void sample(double load,bool blocked);
    Input controls(Input input,unsigned ticks,double fatigue) const;
};

struct DriverBond {
    double respect=.5,rivalry=0;
    int battles=0,clashes=0,assists=0;
    void clean(bool teammates);
    void contact();
    void cooperate();
    static DriverBond load(const Json& data);
    Json save() const;
};

// One instance per timed session. A session rebuilt by replay gets the same
// values from the frozen entry sheet and the same sequence of inputs.
class DriverSession {
    friend struct df::legacy::Anchor;
public:
    explicit DriverSession(const career::SessionSpec& session,bool timed=false,bool qualifying=false);
    bool enabled() const { return enabled_; }
    const DriverMind& mind(std::size_t seat) const { return minds_.at(seat); }
    double trust(std::size_t seat) const { return trust_.at(seat); }
    const DriverBond& bond(std::size_t first,std::size_t second) const;
    double satisfaction(std::size_t seat) const { return satisfaction_.at(seat); }
    std::string_view signal(std::size_t seat) const { return signal_.at(seat); }
    int leader() const {return leader_;}
    int priority() const;
    int pay(std::size_t seat) const {return pay_.at(seat);}
    int points(std::size_t seat) const {return points_.at(seat);}
    int target(std::size_t seat) const {return target_.at(seat);}
    int due(std::size_t seat) const {return due_.at(seat);}
    int loan() const {return loan_;}
    int owed() const {return owed_;}
    bool loanSettled() const {return loanSettled_;}
    const auto& agreementSerials() const {return agreementSerials_;}
    bool talked(std::size_t seat) const {return talked_.at(seat);}
    Meeting meeting(std::size_t seat) const {return meeting_.at(seat);}
    std::string_view verdict(std::size_t seat) const {return verdict_.at(seat);}
    std::string_view reply(std::size_t seat) const {return reply_.at(seat);}

    void before(Race& race,std::array<int,2> engineRevisions={},bool managePace=true);
    void after(Race& race);
    Input controls(const Race& race,std::size_t seat,Input input) const;
    Json carryForward() const;
    void carryFrom(const Json& previous);
    void carryMeetings(const DriverSession& previous,bool grid);
    void radio(std::size_t seat,RadioCall call);
    void talk(std::size_t seat);
    bool canMeet(std::size_t seat,Meeting meeting,int revision,bool beforeRace,const Race* race=nullptr) const;
    void meet(std::size_t seat,Meeting meeting,int promisedRevision=0,bool beforeRace=false,Race* race=nullptr);
    void setLeader(int seat);
    void pitQueue(std::size_t seat);
    bool order(Race& race,std::size_t seat,drivers::Tactic tactic,bool loan=false);
    void finish(const Race& race,career::Classification& result);

private:
    static constexpr std::size_t cars=career::gridSize;
    bool enabled_=false,timed_=false,qualifying_=false,initialized_=false,profiled_=false,managed_=false;
    bool captured_=false,loanSettled_=false;
    int round_=0,leader_=-1,loan_=-1,owed_=-1,engaged_=-1;
    std::array<int,2> pay_{},target_{},due_{},given_{};
    std::array<unsigned,2> agreementSerials_{};
    std::array<double,2> satisfaction_{.65,.65},support_{},relief_{};
    std::array<Meeting,2> meeting_{};
    std::array<bool,2> talked_{},queued_{};
    std::array<std::string,2> reply_{},verdict_{};
    std::array<DriverMind,cars> minds_{};
    std::array<double,cars> trust_{.62,.62,.62,.62,.62,.62},basePace_{},best_{},trapped_{};
    std::array<int,cars> owners_{},points_{},ambition_{},fear_{},lastLap_{},battle_{},traffic_{};
    std::array<unsigned,cars> invalid_{};
    std::array<std::string,cars> signal_{};
    std::array<DriverBond,15> bonds_{};
    std::array<int,15> close_{};
    std::array<unsigned,15> lastContact_{};
    std::array<unsigned,cars> lastWall_{};

    static std::size_t pairIndex(std::size_t first,std::size_t second);
    DriverBond& pair(std::size_t first,std::size_t second);
    void grid(Race& race,std::array<int,2> revisions);
    void applyMeeting(Race& race,std::size_t seat);
    void change(std::size_t seat,double amount,std::string_view reply,double trust=0);
    bool willing(std::size_t seat,drivers::Tactic tactic,bool loan) const;
    void sacrifice(std::size_t seat,bool passed);
    void resolve(bool kept);
    void sampleBonds(const Race& race);
    void sampleMinds(const Race& race);
    void swaps(Race& race);
};

} // namespace df::office
