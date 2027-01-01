#pragma once
#include "damage.hpp"
#include "director.hpp"
#include <deque>
#include <functional>

namespace df {

struct LiveSettings {
    Reliability reliability=Reliability::normal;
    unsigned batchId=0,batchRisk=0;
    bool officials=true,safetyCar=false,recovery=true,damage=true;
    bool allowStranded=true;
    bool marshalRecovery=false;
    // Existing wear and durability of the actual fitted parts, indexed by entry.
    std::vector<Health> startingHealth;
    std::function<bool(std::size_t,double,const Strike&)> medicalStop;
};

struct LiveEntry {
    Health health;
    std::string reason;
    double retiredAt=-1,progressMark=0;
    unsigned moved=0,contacts=0,passes=0,crashes=0,engineStopped=0;
    bool crash=false,recovered=false;
};

struct LiveEvent {
    enum class Kind { pit,impact,debris,puncture,retired,warning,flag,recovery,pass,penalty,radio };
    unsigned tick;
    std::size_t driver;
    Kind kind;
    std::string text;
    double value=0;
    int other=-1;
    CircuitPoint location{};
    double elevation=0;
};

struct MajorImpact {
    std::size_t driver;
    double elapsed;
    Strike hit;
};

class Live {
    friend struct df::legacy::Anchor;
    friend class Race;
    std::array<std::array<int,26>,26> lastHit_{};
    std::array<std::bitset<26>,26> ahead_{};
    std::vector<MovingBody> moving_;
    std::vector<DebrisContact> hits_;
    std::vector<LiveEvent> mechanicalEvents_;
    std::uint64_t eventsPosted_=0;
    bool exhibition_=false;
    const Circuit& circuit(const Race& race) const;
    void messages(Race& race,std::size_t i);
    void contactsAfterMovement(Race& race,bool keepRetiredCars);
    void retire(Race& race,std::size_t i,std::string reason,bool keepMomentum);
    void strike(Race& race,std::size_t i,const Strike& hit,bool keepMomentum);
public:
    explicit Live(const Race& race);
    bool inLane(const Race& race,std::size_t i) const {return race.drivers_.at(i).inLane;}
    LiveSettings settings;
    std::vector<LiveEntry> entries;
    std::deque<LiveEvent> events;
    std::span<const LiveEvent> mechanicalEvents() const {return mechanicalEvents_;}
    std::uint64_t eventsPosted() const {return eventsPosted_;}
    Hazards hazards;
    Director director;
    rescue::Dispatch dispatch;
    unsigned contacts=0,passes=0;
    std::vector<MajorImpact> majorImpacts;
    void event(const Race& race,std::size_t i,LiveEvent::Kind kind,std::string text,double value=0,int other=-1);
    void begin(Race& race);
    void prepare(const Race& race,std::size_t i,VehicleStep& step) const;
    void contactsAfterMovement(Race& race);
    void finishStep(Race& race,bool autopilot);
    void retire(Race& race,std::size_t i,std::string reason);
    void strike(Race& race,std::size_t i,const Strike& hit);
};

} // namespace df
