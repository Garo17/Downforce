#include "weekend.hpp"
#include "equipment.hpp"
#include "factory.hpp"
#include "federation.hpp"
#include "paddock_capture.hpp"
#include <algorithm>
#include <cmath>
#include <limits>
#include <tuple>

namespace df {
namespace {
using State=ClockState;
using Kind=LiveEvent::Kind;
using Role=factory::SessionRole;
constexpr double infinity=std::numeric_limits<double>::infinity();
double nominalGap(double lap) {return std::clamp(lap/8.,2.,5.);}
}
double Weekend::releaseWait(int driver) const {
    if (!started()) return 0.;
    double first=std::max(race_->elapsed,next_);
    for (int i:queue_) {
        if (choice_.run==Run::qualifying && i<2 && choice_.release[i]==2)
            first=std::max(first,venue_->nominal*1.5);
        if (driver==i) return first-race_->elapsed;
        first+=nominalGap(venue_->nominal);
    }
    return 0.;
}
void Weekend::release() {
    if (queue_.empty()) return;
    auto& race=*race_;
    int i=queue_.front();
    const auto& slot=race.cars[i];
    for (int j=0;j<6;++j) if (active(j)) {
        if (race.elapsed<next_) return;
        const auto& c=race.cars[j];
        const auto& d=race.drivers_[j];
        auto dx=slot.x-c.x,dy=slot.y-c.y;
        if (std::hypot(dx,dy)<(dx*d.vx+dy*d.vy>0 ? std::max(10.,c.speed*1.5) : 8.)) return;
    }
    queue_.pop_front();
    race.drivers_[i].held=false;race.pack_->driver(i).active=true;
    auto& t=report_.timing[i];
    t.lastLine=t.released=race.elapsed;t.state=State::out;
    if (!queue_.empty()) {
        next_=race.elapsed+nominalGap(venue_->nominal);
        int car=queue_.front();
        if (choice_.run==Run::qualifying && car<2 && choice_.release[car]==2)
            next_=std::max(next_,venue_->nominal*1.5);
    }
}
void Weekend::line(std::size_t i,bool valid) {
    auto& race=*race_;auto& timer=race.timers_[i];auto& c=race.cars[i];auto& t=report_.timing[i];
    const bool main=report_.run==Run::race;
    if (t.state==State::out) {
        if (!valid) return;
        t.state=State::fly;
        timer.best.reset();timer.last.reset();timer.laps=0;
        c.best=c.last=0;c.lap=1;
        t.sectors={};completed_[i]=0;
    } else {
        const auto lap=valid ? timer.last : std::optional<double>{};
        t.laps.push_back(lap);
        if (lap) {
            if (t.sectors[0] && t.sectors[1]) t.sectors[2]=*lap-*t.sectors[0]-*t.sectors[1];
            if (!t.best || *lap<*t.best) {t.best=lap;t.bestSectors=t.sectors;}
            if (main && !race.live_->director.stewards[i].blackFlag && (!result_.fastest || *lap<result_.fastest->second)) {
                result_.fastest=std::pair{int(i),*lap};
                race.live_->event(race,i,Kind::radio,"Fastest lap",*lap);
            }
        } else t.sectors={};
        if (!main) {
            report_.order=timingOrder(report_.timing,sessionSeed_);
            if (int(t.laps.size())==choice_.laps) {
                t.state=State::done;
                race.drivers_[i].held=true;race.pack_->driver(i).active=false;
            }
        }
    }
    t.lastLine=race.elapsed;
    double range=spec_.grid[i].scatter;
    scatter_[i]=(main ? rng_ : *offsets_[i]).uniform(-range,range);
}
void Weekend::splits(std::size_t i) {
    auto& race=*race_;auto& clock=race.timers_[i];
    const auto& gates=venue_->course.physics->circuit->gates;
    const auto& d=race.drivers_[i];const auto& c=race.cars[i];
    const auto start=gate_[i],end=clock.nextGate ? clock.nextGate : gates.size();
    if (clock.invalid || !clock.active || !start || end<=start || report_.timing[i].state==State::out) return;
    auto& sectors=report_.timing[i].sectors;
    for (int k=0;k<2;++k) {
        const auto gate=std::size_t(std::nearbyint(double(gates.size())*(1+k)/3.));
        if (start<=gate && gate<end) {
            auto hit=gates[gate].crossing({d.oldX,d.oldY},{c.x,c.y});
            if (!hit || !hit->forward) continue;
            if (!k) sectors[1]=sectors[2]={};
            sectors[k]=clock.elapsed-(1-hit->fraction)*tickSeconds-(k ? sectors[0].value_or(0.) : 0.);
        }
    }
}
void Weekend::timedStep() {
    auto& r=*race_;
    for (int i=0;i<6;++i) if (active(i)) {
        auto& timing=report_.timing[i];
        const auto& live=r.live_->entries[i];
        const auto& timer=r.timers_[i];
        auto& v=r.vehicle(i);
        std::string reason;
        if (r.cars[i].retired) reason=live.reason;
        if (spec_.reliability!="off") for (int k=0;k<4;++k) {
            auto& tyre=v.wheels.state.tyres[k];
            if (tyre.punctured || tyre.risk>=1) {
                tyre.punctured=true;tyre.pressure=tyre.leak=0;
                reason=std::string(std::array{"FL","FR","RL","RR"}[k])+" puncture";break;
            }
        }
        if (reason.empty()) {
            splits(i);
            if (timer.laps>completed_[i]) line(i,true);
            else if (!timer.invalid && timer.active && timer.elapsed<=tickSeconds+1e-12) line(i,false);
            gate_[i]=timer.nextGate;completed_[i]=timer.laps;
            if (active(i) && v.engine.state.fuel<=0) reason="No fuel";
            if (active(i) && r.elapsed-timing.lastLine>std::max(120.,5*venue_->nominal)) reason="Time limit";
        }
        if (!reason.empty()) {
            timing.state=State::stop;timing.reason=reason;
            if (!r.cars[i].retired) r.live_->retire(r,i,reason);
            r.drivers_[i].held=true;
        }
    }
    if (queue_.empty() && std::ranges::none_of(career::carOrder,[&](int i){return active(i);})) bank();
}
void Weekend::raceStep() {
    auto& r=*race_;auto& live=*r.live_;
    std::array<double,6> crossed{};
    // Determine the first flag at interpolated line time. A lapped driver who
    // crossed just before the leader owes another circuit even on the same tick.
    double last=0;
    for (int i=0;i<6;++i) if (active(i)) {
        auto& timer=r.timers_[i];
        auto& c=r.cars[i];
        splits(i);
        if (gate_[i]!=timer.nextGate || lane_.visits[i] || live.director.stopped()) lastGate_[i]=r.elapsed;
        gate_[i]=timer.nextGate;
        if (timer.laps>completed_[i]) {
            completed_[i]=timer.laps;
            line(i,true);
            crossed[i]=r.elapsed-timer.elapsed;
            last=std::max(last,crossed[i]);
            if (live.director.stewards[i].blackFlag) {
                if (c.finished) {c.finished=false;r.drivers_[i].finishTime=0;live.retire(r,i,"Disqualified");}
            } else if (int(timer.laps)>=spec_.laps && !c.retired && !lane_.owesStop(i) && (!report_.winner || crossed[i]<report_.lastFlag)) {
                report_.winner=i;report_.lastFlag=crossed[i];
            }
        }
    }
    if (last>0 && (!report_.winner || report_.lastFlag>=r.elapsed-tickSeconds-1e-10))
        deadline_=std::min(limit_,(report_.winner ? report_.lastFlag : last)+grace_);
    if (live.director.stopped()) {deadline_+=tickSeconds;limit_+=tickSeconds;}
    for (int i=0;i<6;++i) if (active(i)) {
        auto& c=r.cars[i];auto& t=report_.timing[i];
        const bool atFlag=report_.winner && crossed[i]>=report_.lastFlag && !c.retired && !live.director.stewards[i].blackFlag;
        if ((c.finished || atFlag) && lane_.owesStop(i)) {
            c.finished=false;r.drivers_[i].finishTime=0;
            live.retire(r,i,"Missed pit stop");
        } else if (atFlag) {
            c.finished=true;c.lap=int(completed_[i]);c.lapTime=c.last;
            r.drivers_[i].finishTime=crossed[i];r.drivers_[i].progress=c.lap*r.length();
        }
        if (!c.finished && !c.retired && r.elapsed>=deadline_) live.retire(r,i,"Time limit");
        if (!c.finished && !c.retired && !(r.ticks()%120) && !lane_.visits[i] && !live.director.stopped()) {
            double timeout=std::max(60.,r.length()/double(venue_->course.physics->circuit->gates.size())/3.);
            if (!r.timers_[i].active || r.timers_[i].invalid) timeout=std::max(timeout,r.length()/7.);
            if (r.elapsed-lastGate_[i]>timeout) live.retire(r,i,"No progress");
        }
        if (c.finished) t.state=State::done;
        else if (c.retired) {t.state=State::stop;t.reason=live.entries[i].reason;}
    }
    if (last || std::ranges::any_of(r.cars,&Car::retired)) r.classify();
    lane_.after(r,stock_);
    if (!(r.ticks()%120) && !report_.winner)
        strategist_->review(r,lane_,stock_,[this](std::size_t i){lean(i);});
    for (int i=0;i<6;++i) {
        report_.order[i]=int(r.order_[i]);
        if (active(i) && r.cars[i].retired) {
            report_.timing[i].state=State::stop; report_.timing[i].reason=live.entries[i].reason;
        }
    }
    if (std::ranges::none_of(career::carOrder,[&](int i){return active(i);})) bank();
}
void Weekend::endPractice() {
    if (!started() || done() || report_.run!=Run::practice) return;
    queue_.clear();
    for (auto& t:report_.timing) if (t.state!=State::stop) t.state=State::done;
    bank();
}

void Weekend::bank() {
    auto& r=*race_;
    if (banked_) return;
    const auto mode=report_.run;
    const auto job=mode==Run::practice ? Role::practice : mode==Run::qualifying ? Role::qualifying : Role::race;
    auto updated=physical_;
    auto hardware=factory::betweenRuns(updated,r,job);
    if (mode!=Run::race && carriesEquipment()) equipment::restore(updated,equipment::captureChassis(r));
    Json layer;
    if (mode!=Run::race) layer=r.environment()->saveSurface();
    for (int i=0;i<6;++i) {
        if (stock_.fitted[i]>=0) stock_.store(i,r.vehicle(i).wheels,mode);
        auto& t=report_.timing[i];
        learning_[i]=r.pack()->driver(i).team.learning;
        if (mode==Run::practice) learned_[i]+=t.valid();
        if (mode==Run::qualifying) result_.qualifying[i]=t.best;
    }
    if (mode==Run::qualifying) {
        result_.qualified=true;
        result_.grid=timingOrder(report_.timing,sessionSeed_);
    }
    surface_=std::move(layer);
    physical_=std::move(updated);
    result_.hardware=std::move(hardware);
    if (mode==Run::practice) storePracticeSetups();
    if (mode==Run::race) {
        if (const auto* changes=physical_.setup.find("garage_edits")) result_.hardware["garage"]=*changes;
        result_.completed=true;
        result_.contacts=int(r.live_->contacts);result_.clocks=r.ticks();
        auto& forecast=r.environment_->forecast();
        result_.weather=!r.environment_->enabled() ? "DRY" : forecast.wetStart && forecast.events.empty() ? "RAIN" : "MIXED";
        result_.archive=factory::buildArchive(physical_,r);
        if (!physical_.entry.is_null()) result_.archive["exposures"]=paddock_capture::exposures(physical_,r);
        result_.archive["trackLengthM"]=r.length();
        if (control_) {
            auto reports=control_->report();
            result_.archive["safetyInquiry"]=!reports["reports"].empty() || !reports["boycotts"].empty();
            result_.archive["raceControl"]=std::move(reports);
        }
        Json credit=Json::array();
        for (int i=0;i<6;++i) {
            credit.push_back(learned_[i]);
            if (learning_[i]) result_.learning[i]=learning_[i]->save();
            result_.laps[i]=int(r.timers_[i].laps);
            if (r.cars[i].finished)
                result_.finish[i]=r.finishTime(i)+(r.vehicle(i).engine.state.launch.jump?10.:0.);
            else result_.reasons[i]=report_.timing[i].reason.empty() ? "Time limit" : report_.timing[i].reason;
        }
        result_.archive["test_laps"]=std::move(credit);
        result_.order=report_.order;
        std::stable_sort(result_.order.begin(),result_.order.end(),[&](int a,int b) {
            auto by=[&](int i) {
                const auto t=result_.finish[i];
                return std::tuple{!t,t ? -result_.laps[i] : 0,t.value_or(infinity),
                                  result_.reasons[i]=="Disqualified",-r.progress(i)};
            };
            return by(a)<by(b);
        });
        report_.order=result_.order;
        if (result_.finish[result_.order.front()]) report_.winner=result_.order.front();
        mind_->finish(r,result_);
        if (lane_.staffed()) result_.mechanics=lane_.crew[0].save();
    }
    report_.finished=banked_=true;
}
void Weekend::step(Input input) {
    if (!started()) throw std::logic_error("Start a session before driving.");
    if (done()) return;
    if (forming()) {++clocks_;advanceFormation();return;}
    if (countdown_) {
        if (choice_.gridSequence) startLights(input);
        ++clocks_;--countdown_;return;
    }
    auto& r=*race_;
    if (control_ && !control_->beforeStep(r,lane_.delegate)) return;
    ++clocks_;
    const bool main=report_.run==Run::race;
    if (main) lane_.before(r,stock_,choice_.seat);
    else release();
    if (main) for (int i=0;i<2;++i)
        if (lane_.visits[i] && lane_.visits[i]->wait>=1) mind_->pitQueue(i);
    mind_->before(r,revisions_,false);
    if (!(r.ticks()%12)) orders();
    std::array<bool,2> timed{};
    for (std::size_t i=0;i<timed.size();++i) timed[i]=r.timers_[i].active;
    r.step(input,!choice_.seat.has_value(),[this,&r](std::size_t i,Input in) {
        return bodies_[i].response(r.ticks(),mind_->controls(r,i,in));
    });
    readBoards(timed);
    mind_->after(r);
    if (main && mind_->enabled()) for (int i=0;i<2;++i) {
        auto& plan=report_.orders[i];
        if (plan.tactic==drivers::Tactic::yield && r.pack()->driver(i).team.tactic!=drivers::Tactic::yield &&
            r.progress(i)<r.progress(1-i) && !lane_.visits[1-i]) plan.tactic=r.pack()->driver(i).team.tactic;
    }
    if (!(r.ticks()%12)) for (int i=0;i<6;++i) if (active(i)) {
        auto& body=bodies_[i];auto& p=r.pack_->driver(i);
        body.advance(r,i,p.runPace,r.visiting(i),r.live_->director.escort());
        p.armFatigue=body.arms;
        if (main && i<2) {
            auto symptom=body.fault();
            if (body.warning!=symptom && (body.quiet<=0 || symptom=="Heat stress" || symptom=="Dehydration")) {
                body.warning=symptom;body.quiet=45;
                if (!symptom.empty()) r.live_->event(r,i,Kind::warning,symptom);
            }
        }
    }
    report_.ticks=r.ticks();
    if (control_) control_->afterStep(r);
    if (main) raceStep();
    else timedStep();
}
void Weekend::drive(std::stop_token stop) {
    if (!started()) throw std::logic_error("No live session.");
    if (choice_.seat) throw std::logic_error("Hand back the wheel before delegating.");
    while (!done() && !stop.stop_requested()) {
        if (control_ && control_->notice().pending) control_->beforeStep(*race_,true);
        step();
    }
}
void Weekend::delegate(std::stop_token stop) {
    if (complete() || stop.stop_requested()) return;
    if (started() && !done()) {
        setSeat({});
        lane_.delegate=true;
        drive(stop);
        if (complete() || stop.stop_requested()) return;
    }
    if (spec_.qualifyingRequired && !qualified()) {
        SessionChoice q;q.run=Run::qualifying;q.strategy.delegate=true;start(q);drive(stop);
        if (stop.stop_requested()) return;
    }
    SessionChoice race;race.strategy.delegate=true;start(race);drive(stop);
}
} // namespace df
