#include "strategy.hpp"
#include "suzuka_pit.hpp"
#include "circuit_period.hpp"
#include <algorithm>
#include <cmath>

namespace df {
namespace {
using Kind=LiveEvent::Kind;
using Phase=PitVisit::Phase;
constexpr std::array boxes{-152.,-96.,-40.};
constexpr double decision=-294,cruise=20,ramp=2.5,rejoin=136;
double blend(double t) {t=std::clamp(t,0.,1.);return t*t*(3-2*t);}
bool racing(const Car& c) {return !c.retired && !c.finished;}
}
double PitLane::entryDuration(std::size_t i) const {
    if (branch_) return branch_->box(i/2)/cruise+ramp*.5;
    return mapped_ ? (boxes.at(i/2)-(suzuka_?suzuka::pit::entry:decision))/cruise+ramp*.5 : 4.;
}
void PitLane::arrive(Race& race,Allocation& stock,std::size_t i,PitStop stop,bool wrong) {
    auto& lane=race.drivers_[i];auto& car=race.cars[i];auto& v=race.vehicle(i);auto& team=crew[i/2];
    auto& e=v.engine;auto& live=*race.live();
    if (stop.compound) {
        stop.set=resolve(stock,i,stop,plans[i],race.lapCount());
        if (stop.set>=0) stop.compound=compoundOf(stop.set);
        else {
            stop.compound.reset();
            live.event(race,i,Kind::warning,"No spare available, keeping tyres");
        }
    }
    PitVisit visit;
    visit.wrongCar=wrong;
    visit.arrived=race.elapsed-(mapped_ ? 0. : race.timers_[i].elapsed);
    visit.entry=entryDuration(i);
    visit.remaining=visit.entry;
    if (!e.spec.rules.refuelling) stop.fuel=0;
    visit.oldFuel=e.state.fuel;
    visit.previous=stock.fitted[i];
    visit.wear=1-stock.current(i,v.wheels).life();
    visit.added=std::max(0.,stop.fuel-visit.oldFuel);
    visit.repairs=repairTime(stop.repairs);
    visit.service=serviceTime(bool(stop.compound),visit.added)+visit.repairs;
    visit.wait=std::max(0.,free_[i/2]-visit.arrived-visit.entry);
    if (mapped_ && visit.wait) visit.wait+=2;
    prepare(race,stock,i,stop,false);
    if (stop.set>=0 && staging[i] && staging[i]->delivered()>=0 && staging[i]->delivered()!=stop.set) {
        int id=staging[i]->delivered();
        bool reserved=std::ranges::any_of(plans[i],[&](auto& plan){return plan.set==id;});
        if (!reserved && stock.choose(i,compoundOf(id),Run::race,id)>=0) {
            visit.intended=stop.set;stop.set=id;stop.compound=compoundOf(id);
        } else prepare(race,stock,i,stop,false,true);
    }
    const double start=visit.arrived+visit.entry+visit.wait;
    if (stop.set>=0 && staging[i]) visit.tyreWait=std::max(0.,staging[i]->ready()-start);
    if (staffed_) {
        auto& r=team.book(race.settings().seed,int(i),stop.lap,start+visit.tyreWait,visit.wait,
                           bool(stop.compound),visit.added,int(visit.repairs),race.environment()->wet);
        visit.jam=team.wheelJam(race.settings().seed,r,visit.added,int(visit.repairs));
        visit.service=r.service;
    }
    free_[i/2]=start+visit.tyreWait+visit.service;
    visit.stop=stop;
    visit.vx=lane.vx;visit.vy=lane.vy;visit.yaw=lane.yaw;
    visits[i]=visit;
    lane.inLane=lane.guided=true;
    lane.guideX=car.x;lane.guideY=car.y;lane.guideSpeed=0;lane.guideHeading=car.heading;
    race.pack()->driver(i).active=false;
    e.state.turbo={};
    live.event(race,i,Kind::pit,"In pits on lap "+std::to_string(stop.lap),visit.wait);
    if (wrong) live.event(race,i,Kind::warning,"Wrong car boxed. Teammate's set stays ready.");
}

bool PitLane::safeTyres(const Race& race,std::size_t i) const {
    auto& live=*race.live();
    auto& h=live.entries[i].health;
    if (!racing(race.cars[i]) || h.puncture>=0 || h.lost || loose_[i]>=0 || live.director.stewards[i].blackFlag) return false;
    for (auto& tyre:race.vehicle(i).wheels.state.tyres) {
        if (tyre.punctured || !tyre.pressure || tyre.leak || tyre.risk>=1) return false;
        for (auto& strip:tyre.tread) if (strip.wear>=1) return false;
    }
    return true;
}
bool PitLane::decideJam(Race& race,std::size_t i,bool keep) {
    if (i>=2 || !visits[i] || !visits[i]->jam.pending || visits[i]->fitted || (!keep && !safeTyres(race,i))) return false;
    auto& v=*visits[i];
    v.jam.pending=false;
    v.jam.decision=keep ? Jam::Decision::backup : Jam::Decision::release;
    if (keep) return true;
    auto& r=*crew[i/2].latest(int(i));
    const double wheels=(r.service-r.delay)*(v.repairs+wheelTime(bool(v.stop.compound),v.added>0))/r.base;
    r.skipped=wheels-r.trigger+r.delay-1.25-.75;
    v.remaining=std::max(0.,v.remaining-r.skipped);
    cancel(i,race.elapsed);
    free_[i/2]-=r.skipped;
    if (auto& other=visits[i^1];other && other->wait>0 && !other->fitted && other->arrived>=v.arrived) {
        const double delta=std::min(other->wait,r.skipped);
        other->wait-=delta;
        auto& mate=*crew[i/2].latest(int(i^1));
        mate.wait=other->wait;mate.start-=delta;
        other->tyreWait+=std::max(0.,(staging[i^1] ? staging[i^1]->ready() : 0)-mate.start);
        const double ready=other->arrived+other->entry+other->wait+other->tyreWait;
        mate.start=ready;free_[i/2]=ready+mate.service;
    }
    race.live()->event(race,i,Kind::pit,"Retaining the secured set",r.skipped);
    return true;
}
bool PitLane::service(Race& race,Allocation& stock,std::size_t i,PitVisit& v,double& age) {
    auto& team=crew[i/2];auto& live=*race.live();auto& car=race.vehicle(i);
    auto& health=live.entries[i].health;auto& stop=v.stop;
    auto* report=staffed_ ? team.latest(int(i)) : nullptr;
    if (age<v.tyreWait) {
        if (v.phase!=Phase::service) live.event(race,i,Kind::pit,"Waiting for tyres",v.tyreWait);
        v.phase=Phase::service;v.progress=0;
        v.remaining=v.tyreWait-age+v.service-(report && !report->revealed ? report->delay : 0);return false;
    }
    age-=v.tyreWait;
    if (report) age+=report->skipped;
    if (report && !v.fitted) {
        auto& r=*report;
        if (r.error>=0 && !r.revealed && age>=r.trigger) {
            r.revealed=true;
            live.event(race,i,Kind::pit,std::string(serviceErrors[r.error]),r.delay);
        }
        auto& j=v.jam;
        if (j.needsBackup && j.decision==Jam::Decision::retry && age>=r.trigger+1.25) {
            if (j.pending || automated(i) || !safeTyres(race,i) || age>=r.trigger+r.delay) {
                j.pending=false;j.decision=Jam::Decision::backup;
            } else {
                j.pending=true;
                live.event(race,i,Kind::warning,"Wheel jammed. Accept backup or release on current set.");
            }
        }
        if (age>=r.service) team.complete(r);
    }
    if (age<v.service) {
        v.phase=Phase::service;v.progress=report ? report->progress(age) : age/v.service;
        v.remaining=v.service-age-(report && !report->revealed ? report->delay : 0);return false;
    }
    if (!v.fitted) {
        bool change=bool(stop.compound) && v.jam.decision!=Jam::Decision::release;
        if (change) stock.store(i,car.wheels,Run::race);
        health.service(car,stop.repairs,change,stop.lap,race.environment()->ambient);
        if (stop.repairs.any() && afterRepair) afterRepair(i,car,health);
        car.engine.refuel(car.engine.state.fuel+v.added);
        if (change) {
            stock.fit(i,car.wheels,stop.set,Run::race,stop.pressure);
            race.cars[i].driverMotion.grime.wheels=0;
            for (auto& brake:car.wheels.state.brakes) brake.rim=race.environment()->ambient;
            race.cars[i].pickup={};
            mismatch[i]=-1;
            if (report && live.settings.reliability!=Reliability::off)
                loose_[i]=team.missedWheel(race.settings().seed,*report);
        }
        v.fitted=true;
    }
    age-=v.service;
    return true;
}

std::optional<CircuitPoint> PitLane::boxPosition(std::size_t driver) const {
    if (!mapped_ || driver/2>=boxes.size()) return {};
    if (branch_) return branch_->point(branch_->box(driver/2),branch_->stall());
    const auto box=boxes[driver/2];
    return center_+axis_*box+axis_.right()*(suzuka_?suzuka::pit::garage(box):15.5);
}

CircuitPoint PitLane::boxDirection(std::size_t driver) const {
    return branch_ ? branch_->axis(branch_->box(driver/2)):axis_;
}
int PitLane::pitSide() const {return branch_?branch_->side:1;}

CircuitPoint PitLane::project(const Car& car) const {
    auto delta=CircuitPoint{car.x,car.y}-center_;
    return {delta.dot(axis_),axis_.cross(delta)};
}
void PitLane::guide(Race& race,std::size_t i,double station,double offset) {
    if (branch_) {
        const auto local=branch_->point(station,offset)-center_;
        race.guidePit(i,local.dot(axis_),axis_.cross(local));
        return;
    }
    race.guidePit(i,station,offset);
}
void Race::guidePit(std::size_t i,double station,double offset) {
    auto& d=drivers_[i];
    auto& c=cars[i];
    const auto& line=settings_.track->circuit->gates.front();
    auto position=line.center+line.forward*station+line.forward.right()*offset;
    const double vx=position.x-c.x,vy=position.y-c.y;
    d.guideX=position.x;d.guideY=position.y;
    d.guideSpeed=std::hypot(vx,vy)/tickSeconds;
    if (d.guideSpeed>.01) d.guideHeading=std::atan2(vy,vx);
    c.gear=1;c.slip=0;c.pitch*=.96;c.roll*=.96;
    auto& motor=vehicle(i).engine;
    c.rpm=std::max(motor.spec.idleRpm,c.redline*d.guideSpeed/motor.gearSpeed(1));
    motor.state.gear=1;
}
void PitLane::approach(Race& race,std::size_t i,PitVisit& visit,double age) {
    const double box=branch_?branch_->box(i/2):boxes[i/2],target=box-(visit.wait ? 9 : 0);
    const double remaining=std::max(0.,visit.entry-age-(box-target)/cruise);
    auto s=target-cruise*(remaining<ramp ? remaining*remaining/(2*ramp) : remaining-ramp/2);
    if (visit.wait) s+=9*blend(1-(visit.entry+visit.wait-age)/2);
    if (branch_) {
        const auto& lane=*branch_;
        const auto& car=race.cars[i];
        // Retain the incoming line at the fork. Feed out its residual over
        // the first 18 m instead of snapping the car sideways at commitment.
        const auto old=std::max(0.,s-tickSeconds*cruise);
        const auto weight=[](double u){return 1-blend(u/18.);};
        auto position=lane.point(s);
        if (old<18) position=position+(CircuitPoint{car.x,car.y}-lane.point(old))*
            (weight(s)/std::max(1.e-10,weight(old)));
        const auto offset=std::lerp(lane.through()*blend((s-18)/32),lane.stall(),blend((s-box+36)/29));
        const auto delta=position+lane.axis(s).right()*offset-center_;
        race.guidePit(i,delta.dot(axis_),axis_.cross(delta));
        return;
    }
    auto [old,lateral]=project(race.cars[i]);
    if (suzuka_) {
        if (s<-325) {
            // The car commits on a bend. Along-track and straight-line
            // station differ by up to a metre at the same point. Remove
            // this residual over the first 31 m, not the first 1/120 s.
            const double previous=s-cruise*tickSeconds;
            auto weight=[](double u){return 1-blend((u-suzuka::pit::entry)/31.);};
            s+=(old-previous)*weight(s)/std::max(1.e-10,weight(previous));
        }
        guide(race,i,s,suzuka::pit::approach(s,box,old,lateral));
        return;
    }
    double offset=11+4.5*blend((s-box+47)/36);
    if (s<-220)
        offset=11+(lateral-11)*(1-blend((s-decision)/74))/std::max(1e-8,1-blend((old-decision)/74));
    guide(race,i,s,offset);
}
bool PitLane::clear(const Race& race,std::size_t i,double station,double speed) const {
    if (branch_) {
        const auto eta=(branch_->length-station)/cruise+std::pow(std::max(0.,1-speed/cruise),2)*ramp*.5;
        for (std::size_t j=0;j<6;++j) if (i!=j && !visits[j] && racing(race.cars[j])) {
            const auto& other=race.cars[j];
            const double gap=std::remainder(other.trackDistance-branch_->exit,race.length());
            const double atMerge=gap+eta*other.speed;
            if (atMerge>-36 && atMerge<17) return false;
        }
        return true;
    }
    const double merge=suzuka_?suzuka::pit::exit:rejoin;
    auto etaMerge=(merge-station)/cruise+std::pow(std::max(0.,1-speed/cruise),2)*ramp/2;
    for (std::size_t j=0;j<6;++j) if (j!=i && racing(race.cars[j])) {
        auto [along,across]=project(race.cars[j]);
        if (along<=-280 || along>=merge+24 || std::abs(across)>8) continue;
        auto& d=race.drivers_[j];
        auto future=along+etaMerge*(d.vx*axis_.x+d.vy*axis_.y);
        if (future>merge-35 && future<merge+18) return false;
    }
    return true;
}
void PitLane::depart(Race& race,std::size_t i,PitVisit& v) {
    if (branch_) {
        const auto& lane=*branch_;
        const auto& car=race.cars[i];
        const double box=lane.box(i/2);
        // v.progress measures the distance travelled since leaving the box.
        const auto u=v.phase==Phase::service?box:std::lerp(box,lane.length,v.progress);
        const double hold=lane.length-std::clamp((lane.length-lane.line)*.36,34.,78.);
        double target=cruise;
        if (u>hold-32 && u<hold+2 && !clear(race,i,u,car.speed))
            target=std::sqrt(16*std::max(0.,hold-u));
        for (std::size_t j=0;j<6;++j) if (i!=j && visits[j]) {
            const auto& other=race.cars[j];
            if (std::hypot(other.x-car.x,other.y-car.y)>35) continue;
            const auto [ahead,across]=lane.nearest({other.x,other.y});
            if (ahead>u && ahead<u+34 && across*lane.side<.55)
                target=std::min(target,std::sqrt(16*std::max(0.,ahead-u-8)));
        }
        const double speed=std::clamp(target,car.speed-8*tickSeconds,car.speed+8*tickSeconds);
        const auto offset=[&](double s) {
            return std::lerp(lane.stall(),lane.through(),blend((s-box)/26))*blend((lane.length-s)/42);
        };
        // Cruise and acceleration are measured along the driven path. On
        // an outside radius or when moving out of the stall the wheel path
        // is longer than the lane centreline. Solve for the actual step.
        const auto from=lane.point(u,offset(u));
        const double travel=speed*tickSeconds;
        double s=std::min(lane.length,u+travel);
        for (int step=0;step<3 && travel>1.e-8;++step) {
            const double length=(lane.point(s,offset(s))-from).length();
            if (std::abs(length-travel)<1.e-9 || length<1.e-10) break;
            s=std::min(lane.length,u+(s-u)*travel/length);
        }
        guide(race,i,s,offset(s));
        v.progress=(s-box)/(lane.length-box);
        v.remaining=(lane.length-s)/cruise;
        v.phase=(speed<.1 && s>hold-15) ? Phase::merge : Phase::leave;
        if (s>=lane.length) v.releaseSpeed=speed;
        return;
    }
    auto station=project(race.cars[i]).x;
    const auto& d=race.drivers_[i];
    const auto box=boxes[i/2];
    double speed=std::max(0.,d.vx*axis_.x+d.vy*axis_.y);
    double target=cruise;
    const double merge=suzuka_?suzuka::pit::exit:rejoin;
    const double hold=suzuka_?suzuka::pit::hold:60;
    if (station>hold-32 && station<hold+3 && !clear(race,i,station,speed)) target=std::sqrt(16*std::max(0.,hold-station));
    for (std::size_t j=0;j<6;++j) if (i!=j && visits[j]) {
        auto [ahead,lateral]=project(race.cars[j]);
        if (lateral<(suzuka_?suzuka::pit::centre(ahead)+.3:14.) && ahead>station && ahead<station+32)
            target=std::min(target,std::sqrt(16*std::max(0.,ahead-station-8)));
    }
    speed=std::max(speed-8*tickSeconds,std::min({target,speed+8*tickSeconds,cruise}));
    auto s=std::min(merge,station+speed*tickSeconds);
    guide(race,i,s,suzuka_?suzuka::pit::departure(s,box):15.5-4.5*blend((s-box)/30)-8.3*blend((s-57)/(rejoin-57)));
    v.progress=(s-box)/(merge-box);
    v.remaining=(merge-s)/cruise;
    v.phase=(speed<.1 && s>hold-15) ? Phase::merge : Phase::leave;
    if (s>=merge) v.releaseSpeed=speed;
}
bool PitLane::safe(const Race& race,std::size_t i) const {
    const auto& v=*visits[i];
    auto car=project(race.cars[i]);
    for (std::size_t j=0;j<6;++j) if (j!=i && racing(race.cars[j]) && !visits[j]) {
        auto delta=project(race.cars[j])-car;
        if (std::abs(delta.y)>6) continue;
        auto& other=race.drivers_[j];
        auto closing=(other.vx-v.vx)*axis_.x+(other.vy-v.vy)*axis_.y;
        if (delta.x>-12-std::max(0.,closing)*1.3 && delta.x<12+std::max(0.,-closing)*1.3) return false;
    }
    return true;
}

void PitLane::visit(Race& race,Allocation& stock,std::size_t i) {
    auto& v=*visits[i];
    auto& d=race.drivers_[i];
    double age=race.elapsed+tickSeconds-v.arrived;
    if (mapped_) {
        d.guideSpeed=0;
        if (v.phase==Phase::approach || v.phase==Phase::queue) approach(race,i,v,age);
    }
    if (age<v.entry) {v.progress=age/v.entry;v.remaining=v.entry-age;return;}
    age-=v.entry;
    if (age<v.wait) {
        if (v.phase!=Phase::queue) race.live()->event(race,i,Kind::pit,"Queued for garage",v.wait);
        v.phase=Phase::queue;v.progress=age/v.wait;
        auto* previous=crew[i/2].latest(int(i^1));
        v.remaining=std::max(0.,v.wait-age-(previous && !previous->done && !previous->revealed ? previous->delay : 0.));
        return;
    }
    age-=v.wait;
    if (v.service==0 && race.live()->director.stewards[i].returning) {
        race.live()->retire(race,i,"Disqualified");
        return;
    }
    if (!service(race,stock,i,v,age)) return;
    if (mapped_) {depart(race,i,v);return;}
    if (age<4) {v.phase=Phase::leave;v.progress=age/4;v.remaining=4-age;return;}
    if (!safe(race,i)) {v.phase=Phase::merge;v.progress=1;v.remaining=0;return;}
    finish(race,i);
}
void PitLane::finish(Race& race,std::size_t i) {
    auto& v=*visits[i];auto& d=race.drivers_[i];auto& c=race.cars[i];auto& e=race.vehicle(i).engine;
    d.inLane=d.guided=false;
    double duration=race.elapsed-v.arrived;
    if (mapped_) {
        auto direction=axis_;
        if (branch_) {
            const auto road=race.sample(branch_->exit);
            direction={road.dx,road.dy};
        }
        d.vx=v.releaseSpeed*direction.x;d.vy=v.releaseSpeed*direction.y;d.yaw=0;
        c.heading=std::atan2(direction.y,direction.x);
        auto& p=race.pack()->driver(i);
        p.side=pitSide();p.lane=branch_?c.offset:project(c).y;
        p.index=-1;race.pack()->locate(p,c);
    } else {
        d.vx=v.vx;d.vy=v.vy;d.yaw=v.yaw;
        duration+=tickSeconds;
    }
    c.speed=std::hypot(d.vx,d.vy);
    auto& pilot=race.pack()->driver(i);
    pilot.active=true;pilot.stalled=pilot.reversing=0;pilot.command=pilot.control={};
    auto stop=v.stop;
    if (v.jam.decision==Jam::Decision::release) {stop.compound.reset();stop.set=-1;}
    history[i].push_back({stop,v.added,v.wait,duration,e.state.fuel,v.wear,v.repairs,v.tyreWait,v.wrongCar,v.intended,v.jam});
    std::string label=stop.compound ? std::string(compoundNames[unsigned(*stop.compound)])+" "+std::string(setCodes.at(stop.set))
                  : stop.repairs.any() ? "Repairs" : v.wrongCar ? "Wrong car" : "Tyres retained";
    race.live()->event(race,i,Kind::pit,label,duration);
    if (v.intended>=0 && stop.set>=0) {
        mismatch[i]=v.intended;
        race.live()->event(race,i,Kind::warning,"Wrong tyres fitted, ordered "+std::string(setCodes.at(v.intended)));
    }
    visits[i].reset();
    if (e.state.fuel<=0) race.live()->retire(race,i,"Out of fuel");
}
void PitLane::before(Race& race,Allocation& stock,std::optional<std::size_t> human) {
    human_=human;
    stage(race,stock);
    for (std::size_t i=0;i<6;++i) {
        before_[i]=race.progress(i);
        if (visits[i] && racing(race.cars[i])) visit(race,stock,i);
    }
}
void PitLane::after(Race& race,Allocation& stock) {
    std::array<std::size_t,6> due{};
    int count=0;
    for (std::size_t i=0;i<6;++i) {
        auto& c=race.cars[i];auto& d=race.drivers_[i];auto& v=race.vehicle(i);
        if (racing(c) && loose_[i]>=0 && c.speed>=4) {
            auto& h=race.live()->entries[i].health;
            h.lost=WheelLoss::release({c,d.vx,d.vy,d.yaw,v.mass(),v.inertia()},loose_[i],race.elapsed,
                                      v.wheels.setup.tyres.compound==TyreCompound::wet);
            loose_[i]=-1;
            race.live()->retire(race,i,"Loose wheel");
        }
        auto& t=race.timers_[i];
        const bool crossed=int(t.laps)>completed_[i];
        completed_[i]=int(t.laps);
        if (!racing(c)) {visits[i].reset();d.guided=false;continue;}
        if (visits[i]) {
            if (mapped_ && visits[i]->releaseSpeed>0) finish(race,i);
            continue;
        }
        double mark=(completed_[i]+1)*race.length()+(branch_?branch_->entry:suzuka_?suzuka::pit::decision:decision);
        const bool entry=mapped_ ? t.active && before_[i]<mark && race.progress(i)>=mark : crossed;
        if (!entry) continue;
        auto& live=*race.live();
        auto& order=live.director.stewards[i];
        if (order.blackFlag) {
            if (human_==i && !order.boxRequested) {
                live.event(race,i,Kind::warning,"Black flag. Pit entry missed",order.blackFlag);
                continue;
            }
            PitVisit visit;
            visit.arrived=race.elapsed-(mapped_?0.:t.elapsed);
            visit.entry=entryDuration(i);
            visit.remaining=visit.entry;
            visit.stop.lap=completed_[i]+mapped_;
            visit.vx=d.vx;visit.vy=d.vy;visit.yaw=d.yaw;
            visits[i]=visit;
            order.returning=true;
            d.inLane=d.guided=true;
            d.guideX=c.x;d.guideY=c.y;d.guideSpeed=0;d.guideHeading=c.heading;
            race.pack()->driver(i).active=false;
            live.event(race,i,Kind::penalty,"Black flag. Returning to garage");
        } else if (!mapped_ || !t.invalid) due[count++]=i;
    }
    std::sort(due.begin(),due.begin()+count,[&](auto i,auto j) {
        if (mapped_) return race.progress(i)>race.progress(j);
        return race.timers_[i].elapsed>race.timers_[j].elapsed;
    });
    for (int j=0;j<count;++j) crossing(race,stock,due[j],completed_[due[j]]+mapped_);
}
} // namespace df
