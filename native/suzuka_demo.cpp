#include "suzuka.hpp"
#include "suzuka_pit.hpp"
#include "five_race.hpp"

namespace df::suzuka {
using research::driversCount;
using research::lapCount;
using research::pitBox;
using Phase=research::PitPhase;

class DemoRace final : public research::Exhibition {
    Race race_;
    std::array<Stall,driversCount/2> stalls_{};
    std::array<research::PitObservation,driversCount> board_{};
    std::array<ServiceSchedule,driversCount> service_{};
    std::array<int,driversCount> due_{};
    research::RaceResult results_;

    CircuitPoint project(const Car& c) const {
        const auto& gate=race_.settings().track->circuit->gates.front();
        const auto p=CircuitPoint{c.x,c.y}-gate.center;
        return {gate.forward.dot(p),gate.forward.cross(p)};
    }
    void crew(int i,bool ready) {
        auto& stall=stalls_[i/2];
        auto& call=stall.call;
        for (unsigned job=0;job<crewJobs.size();++job)
            call.start[job]=call.position(stall.crew,job,race_.elapsed);
        call.changed=race_.elapsed;
        call.driver=stall.occupant=ready?i:-1;
        if (ready) call.onMark=call.completed=false;
    }
    void join(int i) {
        auto& d=race_.drivers_[i];
        auto& c=race_.cars[i];
        const auto& gate=race_.settings().track->circuit->gates.front();
        d.inLane=d.guided=false;
        d.vx=c.speed*gate.forward.x;d.vy=c.speed*gate.forward.y;d.yaw=0;
        c.heading=std::atan2(gate.forward.y,gate.forward.x);
        auto& pilot=race_.pack()->driver(i);
        pilot.active=true;pilot.stalled=pilot.reversing=0;
        pilot.command=pilot.control={};pilot.side=1;pilot.lane=project(c).y;
        pilot.index=-1;race_.pack()->locate(pilot,c);
        board_[i].phase=Phase::race;
        ++results_.drivers[i].pit.rejoined;
        race_.live()->event(race_,i,LiveEvent::Kind::pit,"Back on track");
    }
    double laneSpeed(int i,double s,double target,bool leaving) const {
        const auto& axis=race_.settings().track->circuit->gates.front().forward;
        const auto& d=race_.drivers_[i];
        const double v=std::clamp(axis.dot({d.vx,d.vy}),0.,pit::speed);
        for (int j=0;j<driversCount;++j) {
            if (j==i || race_.cars[j].retired || race_.cars[j].finished) continue;
            const auto [ahead,lateral]=project(race_.cars[j]);
            if (race_.visiting(j)) {
                if (ahead>s && ahead<s+36 && lateral<pit::centre(ahead)+.35)
                    target=std::min(target,std::sqrt(16*std::max(0.,ahead-s-8)));
            } else if (leaving && s>pit::hold-44 && s<pit::hold+3 &&
                       std::abs(lateral)<16 && ahead>-405 && ahead<pit::exit+20) {
                const auto& other=race_.drivers_[j];
                const auto eta=(pit::exit-s)/pit::speed+std::pow(1-v/pit::speed,2)*pit::ramp/2;
                // Traffic on the straight can be travelling three times as
                // fast as a car leaving service. Protect both the taper and
                // the time it takes the released car to accelerate away.
                const double speed=std::max(0.,axis.dot({other.vx,other.vy}));
                const auto early=ahead+eta*std::min(76.,speed+3.5*eta);
                const auto late=ahead+eta*speed;
                if (early>pit::exit-145 && late<pit::exit+105)
                    target=std::min(target,std::sqrt(16*std::max(0.,pit::hold-s)));
            }
        }
        return std::clamp(target,v-8*tickSeconds,v+8*tickSeconds);
    }
    void visit(int i) {
        auto& stage=board_[i];
        auto& c=race_.cars[i];
        auto& d=race_.drivers_[i];
        auto& record=results_.drivers[i].pit;
        auto& stall=stalls_[i/2];
        const auto box=pitBox(i);
        const auto [s,lateral]=project(c);
        if (stage.phase==Phase::race) {
            if (stage.stops || c.lap!=due_[i] || race_.progress(i)<due_[i]*race_.length()+pit::decision) return;
            ++record.entered;++record.attempts;
            stage.phase=Phase::entry;
            d.guided=d.inLane=true;
            d.guideHeading=c.heading;
            race_.pack()->driver(i).active=false;
            crew(i,true);
            race_.live()->event(race_,i,LiveEvent::Kind::pit,"Box for tyres");
        }
        if (stage.phase==Phase::entry) {
            const auto target=std::min(pit::speed,std::sqrt(16*std::max(0.,box-s)));
            const double station=std::min(box,s+laneSpeed(i,s,target,false)*tickSeconds);
            race_.guidePit(i,station,pit::approach(station,box,s,lateral));
            if (station>=box-.0001) {
                stage.phase=Phase::service;
                auto& call=stall.call;
                call.x=d.guideX;call.y=d.guideY;call.heading=d.guideHeading;
                call.onMark=true;
            }
        } else if (stage.phase==Phase::service) {
            race_.guidePit(i,box,pit::garage(box));
            stage.timer+=tickSeconds;
            if (!service_[i].complete(stage.timer)) return;
            auto& wheels=race_.vehicle(i).wheels;
            wheels.fitTyres(wheels.setup.tyres);
            auto& health=race_.live()->entries[i].health;
            health.puncture=-1;health.flatDistance=0;health.updatePace();
            c.pickup={};c.driverMotion.grime.wheels=0;
            stage.stops=++record.stops;stage.serviceComplete=true;
            stage.phase=Phase::exit;
            stall.call.completed=true;
            crew(i,false);
        } else if (stage.phase==Phase::exit) {
            if (s>=pit::exit-.001) {join(i);return;}
            const auto station=std::min(pit::exit,s+laneSpeed(i,s,pit::speed,true)*tickSeconds);
            race_.guidePit(i,station,pit::departure(station,box));
        }
    }
public:
    DemoRace(const Course& course,DriverModel drivers)
        :race_(course.nodes,driversCount,lapCount,std::move(drivers),field(course.nodes,course.physics,driversCount)) {
        for (int team=0;team<driversCount/2;++team)
            stalls_[team].crew=PitCrew(race_.settings().seed,team);
        for (int i=0;i<driversCount;++i) {
            auto& d=results_.drivers[i];
            d.number=race_.cars[i].number;d.slot=race_.cars[i].position;
            // One garage per team. Split teammates across successive laps.
            due_[i]=2+(i/2+i%2)%3;
            service_[i]=stalls_[i/2].crew.schedule(d.number,1);
            board_[i].duration=service_[i].duration;
        }
    }
    const Race& race() const override {return race_;}
    const Stall& stall(int team) const override {return stalls_.at(team);}
    const research::PitObservation& pit(int i) const override {return board_.at(i);}
    const ServiceSchedule& service(int i) const override {return service_.at(i);}
    bool done() const override {
        return race_.elapsed>lapCount*300 || std::ranges::all_of(race_.cars,[](const Car& c){return c.retired || c.finished;});
    }
    void step() override {
        if (done()) return;
        for (int i=0;i<driversCount;++i)
            if (!race_.cars[i].retired && !race_.cars[i].finished) visit(i);
        race_.step({},true);
        for (int i=0;i<driversCount;++i) {
            const auto& c=race_.cars[i];
            auto& d=results_.drivers[i];
            if (race_.lapTimer(i)->laps>d.laps.size()) d.laps.push_back(c.last);
            if (c.finished) d.finish=race_.finishTime(i);
            if (c.retired && stalls_[i/2].occupant==i) crew(i,false);
        }
    }
    research::RaceResult result() override {
        results_.classify();
        return results_;
    }
};

std::shared_ptr<research::Exhibition> demonstration(const Course& course,DriverModel drivers)
{
    if (!course.physics || !course.physics->circuit || !course.physics->circuit->originalSuzuka())
        throw std::invalid_argument("Use Suzuka 1989 and its original timing line for the Japanese exhibition.");
    return std::make_shared<DemoRace>(course,std::move(drivers));
}
} // namespace df::suzuka
