#pragma once

#include "pit_crew.hpp"
#include "research.hpp"
#include "track_probe.hpp"

namespace df::research {

enum class Physics { v1, v2, v3, v4, v5, v6 };
inline constexpr Physics currentPhysics=Physics::v6;
struct Trial;
inline constexpr DriverRng driverRng(Physics physics) {
    return physics>=Physics::v4 ? DriverRng::lehmer : DriverRng::legacy;
}
std::string versionTag(Physics physics,std::string_view circuit);
Physics resolvePhysics(std::string_view saved,std::string_view circuit);
inline unsigned raceTimeout() { return 120*(raceRules.laps*145+60); }

// One crew per shared stall. Retain the service mark after release so
// the crew stays on the apron when the car accelerates away.
struct CrewCall {
    int driver=-1;
    double changed=0,x=0,y=0,heading=0;
    bool onMark=false,completed=false;
    std::array<double,15> start{};
    double position(const PitCrew& crew,unsigned job,double now) const;
};

// Both five-lap demos expose live crew, wheel and timing data to the same
// cameras and audio mixer. Only the Adelaide research run needs the actor.
class Exhibition {
public:
    struct Stall {
        PitCrew crew;
        CrewCall call;
        double ready=std::numeric_limits<double>::infinity();
        int occupant=-1;
    };
    virtual ~Exhibition()=default;
    virtual const Race& race() const=0;
    virtual const ServiceSchedule& service(int i) const=0;
    virtual const PitObservation& pit(int i) const=0;
    virtual const Stall& stall(int team) const=0;
    virtual bool done() const=0;
    virtual void step()=0;
    virtual RaceResult result()=0;
};

class Simulation : public Exhibition {
public:
    Simulation(std::shared_ptr<const Model> actor,Case schedule,DriverModel streetModel,
               Physics physics=currentPhysics,bool marshalRecovery=false);
    Simulation(const Simulation&)=delete;
    Simulation& operator=(const Simulation&)=delete;
    const Race& race() const override { return race_; }
    const Trace& trace(int i) const { return actor_.trace(i); }
    const ServiceSchedule& service(int i) const override { return status_.at(i).service; }
    const PitObservation& pit(int i) const override { return board_.at(i); }
    const Stall& stall(int team) const override { return stalls_.at(team); }
    const Json& events() const { return events_; }
    bool done() const override { return !pending_ || race_.ticks()>=raceTimeout(); }
    void step() override;
    void drill(Trial& trial);
    RaceResult result() override;
private:
    struct DriverState {
        double progress=0,start=0,marker=0,called=0,began=0,penalty=0,overspeed=0;
        unsigned moved=0,errors=0,rawWalls=0;
        int lastWall=-1,chosen=0,maxGear=1;
        bool speeding=false,close=false,wallLatched=false,wallHeld=false;
        ServiceSchedule service;
        Json visits=Json::array(),calls=Json::array();
        std::vector<double> collisions;
    };
    const Physics physics_;
    Race race_;
    PitLine line_;
    Actor actor_;
    Judge judge_;
    RaceResult result_;
    Actor::Grid live_{};
    Actor::Order order_{};
    Actor::PitBoard board_{};
    Actor::Gearboxes gears_{};
    std::array<DriverState,driversCount> status_{};
    std::array<Stall,driversCount/2> stalls_{};
    Json events_=Json::array();
    unsigned pending_=driversCount;
    bool finalized_=false;
    void read(int i);
    void observeTyres(int i);
    void apply(int i,const Decision& decision);
    void progressStop(int i);
    void updateCrews();
    void post(int i);
    void retire(int i,std::string_view reason);
    void event(int i,std::string_view name,Json::Object fields={});
    void fault(int i,std::string_view name,double cost);
};

RaceResult evaluate(const DriverModel& streetModel,std::shared_ptr<const Model> actor,const Case& schedule,
                    Physics physics=currentPhysics);

} // namespace df::research
