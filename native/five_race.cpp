#include "five_race.hpp"
#include "collision.hpp"
#include "live.hpp"
#include "random_stream.hpp"

#include <numeric>
#include <numbers>

namespace df::research {
namespace {
using Phase=PitPhase;
constexpr std::array<std::string_view,8> phases{"race","approach","entry","queue","service","ready","exit","aborted"};
constexpr std::array versions{
    std::pair{Physics::v1,"DOWNFORCE native five-lap v1"},
    std::pair{Physics::v2,"DOWNFORCE native five-lap v2"},
    std::pair{Physics::v3,"DOWNFORCE native five-lap v3"},
    std::pair{Physics::v4,"DOWNFORCE native five-lap v4"},
    std::pair{Physics::v5,"DOWNFORCE native five-lap v5"},
    std::pair{Physics::v6,"DOWNFORCE native five-lap v6"}
};

const Circuit& track(const DriverModel& model)
{
    if (!model || !model->controls || !model->adelaide || !model->adelaide->circuit
        || !model->adelaide->circuit->adelaide || model->adelaide->route.size()!=courseMetres)
        throw std::runtime_error("The five-lap series needs the original Adelaide track and driver profiles.");
    return *model->adelaide->circuit;
}

PitLine lane(const Circuit& c)
{
    const auto& g=c.gates.front();
    return {g.center.x,g.center.y,g.forward.x,g.forward.y};
}

RaceSettings settings(const Case& scenario,DriverModel model,Physics physics,bool marshalRecovery)
{
    RaceSettings s;
    s.grid.assign(scenario.grid.begin(),scenario.grid.end());
    s.seed=scenario.seed;
    s.variationSeed=s.seed;
    s.driverRng=driverRng(physics);
    s.track=model->adelaide;
    if (physics!=Physics::v1) {
        // The five-lap rules provide their own scoring, stall timer and pit
        // lane. Use the game for impact damage, punctures and debris.
        auto live=std::make_shared<LiveSettings>();
        live->reliability=Reliability::off;
        live->officials=live->allowStranded=false;
        live->recovery=live->marshalRecovery=marshalRecovery;
        s.live=std::move(live);
    }
    for (int i=0;i<driversCount;++i) {
        VehicleSetup car=VehicleSetup::adelaide(7+i);
        // The case and stint overwrite the grid's randomized fuel, power and grip.
        car.grip*=scenario.setup[i][1];
        car.spec.standalone=false;
        car.spec.rules.refuelling=true;
        car.engine.clutch=car.engine.systems=false;
        car.engine.fuel=true;
        car.engine.failures=false;
        car.engine.startingFuel=1.45*raceRules.laps+1.5;
        car.wheels.tyres.mode=TyreMode::stint;
        car.wheels.tyres.compound=TyreCompound(scenario.compound[i]);
        s.entries.push_back(std::move(car));
    }
    return s;
}

double signedSpeed(const Car& c,double vx,double vy)
{
    return vx*std::cos(c.heading)+vy*std::sin(c.heading);
}
} // namespace

std::string versionTag(Physics physics,std::string_view circuit)
{
    if (!raceRules.requiredStops && physics==Physics::v6)
        return "DOWNFORCE native three-lap optional stops v6/"+std::string(circuit);
    if (!raceRules.requiredStops && physics==Physics::v5)
        return "DOWNFORCE native three-lap optional stops v5/"+std::string(circuit);
    if (!raceRules.requiredStops && physics==Physics::v4)
        return "DOWNFORCE native three-lap optional stops v4/"+std::string(circuit);
    if (!raceRules.requiredStops && physics==Physics::v3)
        return "DOWNFORCE native three-lap optional stops v3/"+std::string(circuit);
    for (const auto& [version,label]:versions)
        if (version==physics) return std::string(label)+"/"+std::string(circuit);
    throw std::runtime_error("Unknown five-lap simulator version.");
}

Physics resolvePhysics(std::string_view saved,std::string_view circuit)
{
    for (const auto& [version,label]:versions)
        if (saved==versionTag(version,circuit)) return version;
    throw std::runtime_error("Incompatible five-lap simulator version or circuit snapshot.");
}

Simulation::Simulation(std::shared_ptr<const Model> model,Case scenario,DriverModel street,Physics physics,bool marshalRecovery)
    : physics_(physics),race_(track(street).nodes(),driversCount,raceRules.laps,street,settings(scenario,street,physics,marshalRecovery)),
      line_(lane(track(street))),
      actor_(std::move(model),race_.gridDrivers_->road(),*street->controls,scenario,line_,
             [course=street->adelaide->circuit](double x,double y,double z) {
                 return course->surfaceAt(x,y,z)==DrivingSurface::barrier;
             },driverRng(physics),physics>=Physics::v5),judge_(scenario,race_.gridDrivers_->road())
{
    if (physics>=Physics::v6) actor_.enableAdaptiveRecovery();
    result_.raceCase=scenario;
    RandomStream rng(scenario.seed);
    for (int team=0;team<driversCount/2;++team) stalls_[team].crew=PitCrew(scenario.seed,team);
    for (int i=0;i<driversCount;++i) {
        auto& car=race_.cars[i];
        auto& state=status_[i];
        auto& d=result_.drivers[i];
        auto& vehicle=race_.vehicles_[i];
        d.number=7+i; d.slot=car.position; d.delay=int(actor_.delay(i));
        order_[car.position-1]=i;
        state.start=state.marker=state.progress=-5-8*(car.position-1);
        auto& pit=board_[i];
        pit.compound=scenario.compound[i];
        state.service=stalls_[i/2].crew.schedule();
        pit.duration=state.service.duration;
        auto& wheels=vehicle.wheels.state;
        for (auto& tyre:wheels.tyres) for (auto& strip:tyre.tread) {
            strip.temperature=84; strip.wear=scenario.initialWear[i];
        }
        wheels.tyreAge=scenario.initialWear[i]*(pit.compound==2 ? 10 : 20);
        if (scenario.kind!="standard") {
            const double yaw=rng.uniform(-2,2)*std::numbers::pi/180.,side=rng.uniform(-.55,.55);
            (void)rng.unit(); (void)rng.unit(); (void)rng.unit();
            const double x=car.x,y=car.y,angle=car.heading;
            car.heading+=yaw;
            bool clear=false;
            for (auto fraction:{1.,.75,.5,.25,0.}) {
                car.x=x-std::sin(angle)*side*fraction;
                car.y=y+std::cos(angle)*side*fraction;
                if (track(street).surfaceAt(car.x,car.y)==DrivingSurface::road &&
                    collision::clear(track(street),car)) { clear=true; break; }
            }
            if (!clear) throw std::runtime_error("Invalid five-lap launch pose.");
        }
        auto& gear=gears_[i];
        gear.count=vehicle.engine.gearCount();
        for (int k=1;k<=gear.count;++k) gear.redline[k]=vehicle.engine.gearSpeed(k);
        WheelInput contact;
        contact.fuel=vehicle.engine.state.fuel;
        contact.mass=vehicle.mass();
        (void)vehicle.wheels.prepare(contact);
        observeTyres(i);
    }
    race_.gridDrivers_->reset(race_.cars);
}

void Simulation::observeTyres(int i)
{
    const auto& v=race_.vehicles_[i];
    const auto& wheels=v.wheels.state;
    auto& p=board_[i];
    double sum=0,temp=0,grip=0;
    p.damage=race_.cars[i].impact>0;
    for (auto& tyre:wheels.tyres) {
        grip+=tyre.grip;
        p.damage|=tyre.punctured;
        for (auto& strip:tyre.tread) {
            sum+=strip.wear;
            temp+=strip.temperature;
        }
    }
    p.grip=grip*.25;
    p.temperature=temp/12;
    p.wear=sum/12;
    p.life=v.wheels.life();
}

void Simulation::read(int i)
{
    const auto tick=race_.ticks();
    const auto& c=race_.cars[i];
    const auto& d=race_.drivers_[i];
    auto& state=status_[i];
    auto& pit=board_[i];
    auto& observation=live_[i];
    race_.gridDrivers_->capture(i,tick,c,race_.vehicles_[i],d.vx,d.vy,d.yaw,race_.inputs_[i],!c.retired);
    observation.motion=race_.gridDrivers_->snapshot(tick)[i];
    auto& motion=observation.motion;
    motion.speed=signedSpeed(c,d.vx,d.vy);
    motion.instruments[0]=motion.speed/80;
    motion.instruments[7]=motion.speed/std::max(1.,race_.vehicles_[i].engine.gearSpeed(c.gear));
    observation.progress=state.progress;
    if (!c.retired || physics_>=Physics::v3)
        observation.progress+=std::remainder(motion.station-state.progress,double(courseMetres));
    observation.roadHeight=c.z;
    observation.lastWallTick=state.lastWall;
    observation.finished=c.finished;
    observation.timedLaps=int(race_.timers_[i].laps);
    if (tick%decisionTicks==0 && !c.retired) {
        state.progress=observation.progress;
        if (state.progress>=state.marker+4.6) {state.marker=state.progress;state.moved=tick;}
    }
    pit.crew=stalls_[i/2].occupant;
    gears_[i].gear=c.gear;
    observeTyres(i);
    const auto& vehicle=race_.vehicles_[i];
    const auto* live=race_.live();
    const auto* entry=live?&live->entries[i]:nullptr;
    observation.crashed=result_.drivers[i].crash || (entry && entry->crash);
    observation.engineOff=c.retired || vehicle.power.stalled || c.rpm<600. || vehicle.power.failure!=PowertrainFault::none;
    observation.damaged=pit.damage || observation.crashed ||
        (entry && (entry->health.urgent() || std::ranges::max(entry->health.damage)>=.10));
    observation.removed=c.finished || (c.retired && physics_<Physics::v3) || (entry && entry->recovered);
}

void Simulation::event(int i,std::string_view name,Json::Object fields)
{
    fields["tick"]=race_.ticks(); fields["time"]=race_.elapsed;
    fields["car"]=i+7; fields["event"]=name;
    events_.push_back(std::move(fields));
}

void Simulation::fault(int i,std::string_view name,double cost)
{
    status_[i].penalty+=cost;
    ++status_[i].errors;
    event(i,name,{{"cost",cost}});
    judge_.incident(race_.ticks(),i,name,cost);
}

void Simulation::apply(int i,const Decision& decision)
{
    auto& d=race_.drivers_[i];
    race_.inputs_[i]=decision.input;
    auto& state=status_[i];
    auto& p=board_[i];
    auto& summary=result_.drivers[i].pit;
    auto& stall=stalls_[i/2];
    const auto& call=decision.pit;
    const auto& car=race_.cars[i];
    if (car.retired) return;
    if (call.callLap) {
        const auto vote=actor_.trace(i).pitOutputs[3];
        state.calls.push_back(Json::array({std::round(race_.elapsed*1e4)/1e4,call.callLap,
                                           std::round(double(vote)*1e4)/1e4,call.callCompound!=0}));
    }
    if (p.phase==Phase::race && call.callCompound) {
        const auto other=board_[i^1].phase;
        if (stall.occupant<0 && (race_.cars[i^1].retired ||
            (other!=Phase::approach && other!=Phase::entry && other!=Phase::queue)))
            stall.ready=race_.elapsed+stall.crew.ready;
        state.called=race_.elapsed;
        state.chosen=call.callCompound;
        state.speeding=false;
        ++summary.attempts;
        p.phase=Phase::approach; p.timer=0; p.serviceComplete=false;
        event(i,"box call",{{"lap",call.callLap},{"compound",state.chosen}});
    }
    if (call.release && p.phase==Phase::ready) {
        p.phase=Phase::exit;
        event(i,"green");
    }
    if (call.queueChange) p.phase=*call.queueChange;
    state.close=call.close;
    const auto [along,lateral]=line_.project(car.x,car.y);
    d.inLane=p.phase!=Phase::race && along>=-212 && along<=48 && lateral>=8.6;
}

void Simulation::progressStop(int i)
{
    auto& p=board_[i];
    auto& car=race_.cars[i];
    auto& driver=race_.drivers_[i];
    auto& vehicle=race_.vehicles_[i];
    auto& state=status_[i];
    auto& stall=stalls_[i/2];
    auto& summary=result_.drivers[i].pit;
    if (p.phase==Phase::race) return;
    const auto [s,y]=line_.project(car.x,car.y);
    const double v=signedSpeed(car,driver.vx,driver.vy),box=pitBox(i),t=race_.elapsed;
    if (state.close || p.phase==Phase::service || p.phase==Phase::ready) state.moved=race_.ticks();
    if (p.phase==Phase::approach && s>=-211.) {
        if (y<9.1) {
            fault(i,"missed entry",15);
            p.phase=Phase::race;
            ++summary.miss;
            return;
        }
        p.phase=Phase::entry;
        ++summary.entered;
        event(i,"entered",{{"speed",v}});
    }
    if (s>=-212 && s<=48 && y>8.6 && v>pitSpeed+.15) {
        state.overspeed+=(v-pitSpeed)*tickSeconds;
        if (!state.speeding) { fault(i,"lane speed",3); state.speeding=true; }
    }
    if (p.phase==Phase::queue) summary.queued+=tickSeconds;
    if (p.phase==Phase::entry || p.phase==Phase::queue) {
        const double along=s-box,across=y-pitStall;
        const double heading=std::remainder(car.heading-std::atan2(line_.dy,line_.dx),2*std::numbers::pi);
        const bool marks=v<.28 && std::abs(along)<1.6 && std::abs(across)<1.05 && std::abs(heading)<.20;
        if (marks && t<stall.ready) {
            p.phase=Phase::queue;
            state.moved=race_.ticks();
        } else if (marks && stall.occupant<0) {
            stall.occupant=i;
            p.phase=Phase::service; p.timer=0;
            state.began=t;
            state.service=stall.crew.schedule(i+7,int(state.visits.size())+1);
            const auto& work=state.service;
            p.duration=work.duration;
            observeTyres(i);
            state.visits.push_back(Json::object({{"start",t},{"along",along},{"across",across},{"heading",heading},
                {"crew_finished",work.jobs()},{"service_ticks",work.ticks},{"corrections",work.corrections()},
                {"worn",p.wear},{"tyre_from",p.compound},{"tyre_to",state.chosen},{"completed",false}}));
            event(i,"on marks",{{"error",along},{"across",across}});
        } else if (along>2.) {
            fault(i,"missed box",20);
            p.phase=Phase::aborted;
            ++summary.miss;
        }
    } else if (p.phase==Phase::service) {
        if (v>.36 || std::abs(s-box)>1.75 || std::abs(y-pitStall)>1.18) {
            fault(i,"early release",20);
            stall.occupant=-1; p.phase=Phase::aborted;
            ++summary.early;
        } else {
            p.timer=t-state.began;
            const auto& work=state.service;
            for (std::size_t job=0;job<crewJobs.size();++job) if (auto& correction=work.retries[job]) {
                const auto cue=[&](double when,std::string_view label) {
                    if (p.timer-tickSeconds+1e-9<when && when<=p.timer+1e-9)
                        event(i,label,{{"station",crewJobs[job]},{"action",correction->action}});
                };
                cue(correction->start,"crew mistake");
                cue(correction->end,"crew corrected");
            }
            if (work.complete(p.timer)) {
                auto newSet=vehicle.wheels.setup.tyres;
                newSet.compound=TyreCompound(state.chosen);
                newSet.coldPressure=standardTyrePressure;
                vehicle.wheels.fitTyres(newSet);
                if (auto live=race_.live()) {
                    auto& health=live->entries[i].health;
                    health.puncture=-1;
                    health.flatDistance=0.;
                    health.updatePace();
                }
                car.pickup={};
                car.driverMotion.grime.wheels=0;
                p.compound=state.chosen;
                observeTyres(i);
                auto& visit=state.visits.as_array().back();
                visit["end"]=t; visit["completed"]=true; visit["wear_after"]=p.wear;
                p.phase=Phase::ready; p.serviceComplete=true;
                p.stops=++summary.stops;
                event(i,"tyres fitted",{{"wear",p.wear}});
            }
        }
    } else if (p.phase==Phase::ready) summary.exitWait+=tickSeconds;
    else if (p.phase==Phase::exit || p.phase==Phase::aborted) {
        if (s>box+7 && stall.occupant==i) stall.occupant=-1;
        if (s>=pitRejoin) {
            if (std::abs(y)<5.6 && p.phase==Phase::exit) {
                ++summary.rejoined;
                event(i,"rejoin",{{"elapsed",t-state.called}});
            } else fault(i,"failed rejoin",8);
            p.phase=Phase::race;
            state.close=false;
        }
    }
}

void Simulation::retire(int i,std::string_view reason)
{
    auto& d=result_.drivers[i];
    if (auto* live=race_.live();live && live->settings.marshalRecovery)
        live->retire(race_,i,std::string(reason));
    else race_.retire(i,physics_>=Physics::v3);
    d.detail["reason"]=reason;
    d.detail["retired_at"]=race_.elapsed;
    if (stalls_[i/2].occupant==i) stalls_[i/2].occupant=-1;
    --pending_;
}

void Simulation::post(int i)
{
    auto& car=race_.cars[i];
    // read() snapshots activity before physics. A retirement during this
    // step still needs exactly one classification and incident record.
    if (live_[i].finished || (car.retired && !live_[i].motion.active)) return;
    const auto ticks=race_.ticks();
    auto& state=status_[i];
    auto& d=result_.drivers[i];
    if (car.wallContact) {
        state.lastWall=int(ticks);
        state.rawWalls+=!state.wallHeld;
        if (!state.wallLatched) {
            ++d.walls;
            judge_.incident(ticks,i,"wall",5);
        }
        state.wallLatched=true;
    } else if (state.wallLatched && collision::clear(*race_.settings_.track->circuit,car))
        state.wallLatched=false;
    state.wallHeld=car.wallContact;
    if (int(car.invalidLaps)>d.invalid) {
        ++d.invalid; ++result_.invalid;
        judge_.incident(ticks,i,"invalid lap",4);
    }
    state.maxGear=std::max(state.maxGear,car.gear);
    if (car.impact>=20) {
        d.crash=true;
        judge_.incident(ticks,i,"crash",30);
        if (car.retired) retire(i,race_.live()->entries[i].reason);
        else retire(i,car.impactAlong<-.65 && car.impact>=23 ? "Engine failure" : "Accident");
        return;
    }
    if (car.retired) { retire(i,race_.live()->entries[i].reason); return; }
    if (race_.timers_[i].laps>d.laps.size()) d.laps.push_back(car.last);
    if (car.finished) {
        d.finish=race_.finishTime(i);
        --pending_;
        return;
    }
    if (actor_.stranded(i,ticks,state.moved)) { retire(i,"Stranded"); return; }
    progressStop(i);
}

double CrewCall::position(const PitCrew& crew,unsigned job,double now) const
{
    const double travel=crew.deployed(job,now-changed,driver<0);
    return driver<0 ? start[job]*travel : std::lerp(start[job],1.,travel);
}

void Simulation::step()
{
    if (done()) return;
    const unsigned tick=race_.ticks();
    for (int i=0;i<driversCount;++i) read(i);
    if (tick%4==0) {
        std::stable_sort(order_.begin(),order_.end(),[&](int a,int b) {
            const auto& first=race_.cars[a];
            const auto& second=race_.cars[b];
            if (first.finished!=second.finished) return first.finished;
            if (first.finished) return race_.finishTime(a)<race_.finishTime(b);
            if (first.retired!=second.retired) return !first.retired;
            return status_[a].progress>status_[b].progress;
        });
    }
    judge_.observe(tick,live_,board_,order_);
    const auto& decisions=actor_.step(tick,live_,board_,gears_,order_);
    ++race_.ticks_;
    race_.elapsed=race_.ticks_*tickSeconds;
    for (int i=0;i<driversCount;++i) {
        apply(i,decisions[i]);
        if (tick%4==0 && !race_.cars[i].retired) ++race_.decisions_;
    }
    race_.physics(true,false,physics_>=Physics::v3);
    ++result_.collisionChecks;
    result_.ticks=race_.ticks();
    for (auto [i,j]:race_.pairs_) if (judge_.contact(result_.ticks,int(i),int(j))) {
        status_[i].collisions.push_back(race_.elapsed);
        status_[j].collisions.push_back(race_.elapsed);
    }
    for (int i=0;i<driversCount;++i) post(i);
    updateCrews();
}

void Simulation::updateCrews()
{
    for (int i=0;i<driversCount;i+=2) {
        auto& stall=stalls_[i/2];
        auto& call=stall.call;
        int next=stall.occupant;
        // Keep one crew out for a queued teammate. A missed box,
        // cancelled call or retirement also sends an unused crew home.
        for (int j:{i,i+1}) {
            const auto phase=board_[j].phase;
            if (stall.occupant<0 && !race_.cars[j].retired && !race_.cars[j].finished &&
                (phase==Phase::approach || phase==Phase::entry || phase==Phase::queue) &&
                (next<0 || status_[j].called<status_[next].called)) next=j;
        }
        if (call.driver!=next) {
            for (unsigned job=0;job<crewJobs.size();++job)
                call.start[job]=call.position(stall.crew,job,race_.elapsed);
            call.driver=next;
            call.changed=race_.elapsed;
            if (next>=0) call.onMark=call.completed=false;
        }
        if (next>=0 && board_[next].phase==Phase::service) {
            const auto& car=race_.cars[next];
            call.x=car.x; call.y=car.y; call.heading=car.heading;
            call.onMark=true;
        }
        if (next>=0 && board_[next].phase==Phase::ready) call.completed=true;
    }
}

RaceResult Simulation::result()
{
    if (!done()) throw std::logic_error("Cannot score an incomplete research race.");
    if (finalized_) return result_;
    for (int i=0;i<driversCount;++i) {
        auto& d=result_.drivers[i];
        auto& state=status_[i];
        auto& p=board_[i];
        if (d.pit.rejoined < raceRules.requiredStops) fault(i,"mandatory stop missing",45);
        for (auto& visit:state.visits.as_array()) {
            if (!visit["completed"].as_bool()) continue;
            const auto end=visit["end"].as_number();
            if (std::ranges::any_of(state.collisions,[&](double t){return t>=end && t<end+10;})) {
                ++d.pit.unsafe;
                fault(i,"contact on release",9);
            }
        }
        observeTyres(i);
        d.distance=state.progress-state.start;
        d.detail["gear"]=state.maxGear;
        d.detail["raw_walls"]=state.rawWalls;
        d.detail["pit_cost"]=state.penalty;
        if (!d.detail.contains("reason")) d.detail["reason"]=d.finish ? Json() : Json("Timeout");
        if (!d.detail.contains("retired_at")) d.detail["retired_at"]=Json();
        d.pit.detail=Json::object({{"number",i+7},{"box",pitBox(i)},{"phase",phases[int(p.phase)]},
            {"visits",state.visits},{"call_log",state.calls},{"tyres",p.compound},{"wear",p.wear},
            {"last_call",state.calls.as_array().empty() ? Json(-1) : state.calls.as_array().back().as_array()[1]},
            {"initial_tyre",result_.raceCase.compound[i]},{"initial_wear",result_.raceCase.initialWear[i]},
            {"overspeed",state.overspeed},{"errors",state.errors},{"timer",p.timer},{"chosen",state.chosen},
            {"speeding",state.speeding},{"close",state.close},{"call_time",state.called ? Json(state.called) : Json()},
            {"started",state.began ? Json(state.began) : Json()}});
    }
    result_.detail["pit_events"]=events_;
    result_.detail["circuit_snapshot"]=race_.settings_.track->key;
    result_.detail["sim_seconds"]=race_.elapsed;
    judge_.apply(result_);
    for (auto& d:result_.drivers) {
        const bool clean=d.laps.size()==std::size_t(raceRules.laps) && !d.contacts && !d.walls && !d.crash && !d.invalid;
        d.detail["clean"]=clean;
        d.cleanFinish=clean && d.detail["pit_cost"].as_number()==0 && d.pit.stops==d.pit.rejoined;
    }
    result_.classify();
    result_.verify();
    finalized_=true;
    return result_;
}

RaceResult evaluate(const DriverModel& street,std::shared_ptr<const Model> actor,const Case& scenario,Physics physics)
{
    auto simulation=std::make_unique<Simulation>(std::move(actor),scenario,street,physics);
    while (!simulation->done()) simulation->step();
    return simulation->result();
}

} // namespace df::research
