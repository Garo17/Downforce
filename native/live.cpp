#include "live.hpp"
#include "gp_driver.hpp"
#include <algorithm>
#include <cmath>

namespace df {
namespace {
using Kind=LiveEvent::Kind;
}

const Circuit& Live::circuit(const Race& race) const { return *race.settings_.track->circuit; }

Live::Live(const Race& race) : exhibition_(!race.pack_),settings(*race.settings_.live),entries(race.cars.size()),director(race)
{
    if (!race.settings_.track || !race.settings_.track->circuit)
        throw std::invalid_argument("Live racing requires a mapped circuit.");
    settings.marshalRecovery=settings.marshalRecovery && circuit(race).hasResponders() && race.lapCount()>0;
    const auto n=entries.size();
    if (!settings.startingHealth.empty() && settings.startingHealth.size()!=n)
        throw std::invalid_argument("Fitted condition must match the starting field.");
    moving_.reserve(n);
    hits_.reserve(32);
    std::array<Health,6> defects{};
    if (n==6 && !exhibition_)
        Health::defects(defects,race.settings_.seed,settings.reliability,settings.batchId,settings.batchRisk);
    for (std::size_t i=0;i<n;++i) {
        auto& entry=entries[i];
        if (!settings.startingHealth.empty()) entry.health=settings.startingHealth[i];
        if (n==6 && !entry.health.fault) entry.health.fault=defects[i].fault;
        entry.progressMark=race.progress(i);
        for (std::size_t j=0;j<n;++j) ahead_[i][j]=race.cars[j].position<race.cars[i].position;
        lastHit_[i].fill(-120);
    }
}

void Live::event(const Race& race,std::size_t i,Kind kind,std::string text,double value,int other)
{
    if (events.size()>=2048) events.pop_front();
    LiveEvent entry{race.ticks(),i,kind,std::move(text),value,other};
    if (i<race.cars.size() && (kind==Kind::impact || kind==Kind::pass)) {
        const auto& car=race.cars[i];
        entry.location={car.x,car.y};entry.elevation=car.z;
        if (kind==Kind::pass && other>=0 && std::size_t(other)<race.cars.size()) {
            const auto& rival=race.cars[std::size_t(other)];
            entry.location=(entry.location+CircuitPoint{rival.x,rival.y})*.5;
            entry.elevation=(entry.elevation+rival.z)*.5;
        }
    }
    // The race-control feed rolls over. Keep the six-car race's incident
    // history available for review after the flag.
    if (!exhibition_ && entries.size()==6 && i<entries.size() && (kind==Kind::impact || kind==Kind::debris ||
        kind==Kind::puncture || kind==Kind::retired || kind==Kind::warning))
        mechanicalEvents_.push_back(entry);
    events.push_back(std::move(entry));
    ++eventsPosted_;
}

void Live::messages(Race& race,std::size_t i)
{
    auto& list=entries[i].health.messages;
    for (auto& message:list) {
        const auto kind=message.find("puncture")!=message.npos ? Kind::puncture : Kind::warning;
        event(race,i,kind,std::move(message));
    }
    list.clear();
}

void Live::retire(Race& race,std::size_t i,std::string reason)
{
    retire(race,i,std::move(reason),false);
}

void Live::retire(Race& race,std::size_t i,std::string reason,bool keepMomentum)
{
    auto& entry=entries.at(i);
    if (race.cars[i].retired || race.cars[i].finished) return;
    entry.reason=std::move(reason);
    entry.retiredAt=race.elapsed;
    ahead_[i].reset();
    for (auto& held:ahead_) held[i]=false;
    race.retire(i,keepMomentum);
    event(race,i,Kind::retired,entry.reason);
}

void Live::begin(Race& race)
{
    if (settings.officials) director.advance(race,*this);
    if (race.ticks()%4!=0) return;
    for (std::size_t i=0;i<entries.size();++i) {
        if (race.cars[i].retired || race.cars[i].finished || race.waiting(i) || race.visiting(i)) continue;
        auto& e=entries[i];
        if (race.progress(i)>=e.progressMark+4.6) { e.progressMark=race.progress(i);e.moved=race.ticks(); }
        if (!ahead_[i].any() || director.restricted[i] || director.stewards[i].returning) continue;
        for (std::size_t j=0;j<entries.size();++j)
            if (ahead_[i][j] && !director.restricted[j] && !director.stewards[j].returning &&
                !race.cars[j].finished && !race.waiting(j) && !race.visiting(j) && race.progress(i)-race.progress(j)>=4.6) {
                ahead_[i][j]=false;
                ahead_[j][i]=true;
                ++passes; ++e.passes;
                event(race,i,Kind::pass,"Overtake",race.progress(i),int(j));
            }
    }
}

void Live::prepare(const Race& race,std::size_t i,VehicleStep& step) const
{
    if (!settings.damage) return;
    entries[i].health.apply(step,exhibition_);
    step.contact.surfaceGrip*=hazards.grip(i,race.cars[i],race.elapsed);
}

void Live::strike(Race& race,std::size_t i,const Strike& hit)
{
    strike(race,i,hit,false);
}

void Live::strike(Race& race,std::size_t i,const Strike& hit,bool keepMomentum)
{
    auto& car=race.cars.at(i);
    if (car.retired || !settings.damage) return;
    auto& v=race.vehicles_[i];
    auto& d=race.drivers_[i];
    auto& entry=entries[i];
    auto& health=entry.health;
    if (!health.strike(circuit(race),{i,{car,d.vx,d.vy,d.yaw,v.mass(),v.inertia()},{d.oldX,d.oldY}},
                       v,hit,race.elapsed,hazards,exhibition_,settings.reliability)) return;
    event(race,i,Kind::impact,hit.wall ? "Barrier contact" : "Car contact",hit.speed);
    if (hit.speed>=15) {
        ++entry.crashes;
        majorImpacts.push_back({i,race.elapsed,hit});
    }
    messages(race,i);
    if (car.finished) return;
    if (hit.speed>=15 && settings.medicalStop && settings.medicalStop(i,race.elapsed,hit)) {
        entry.crash=true;
        retire(race,i,"Medical stop",keepMomentum);
        return;
    }
    if (hit.speed<20) return;
    entry.crash=true;
    auto reason=exhibition_ ? std::string{} : health.check(v,car,i,race.elapsed,hazards,settings.reliability);
    if (reason.empty()) reason=(hit.end==HitEnd::rear && hit.speed>=23) ? "Engine failure" : "Accident";
    retire(race,i,reason,keepMomentum);
}

void Live::contactsAfterMovement(Race& race)
{
    contactsAfterMovement(race,false);
}

void Live::contactsAfterMovement(Race& race,bool keepRetiredCars)
{
    for (auto [a,b]:race.pairs_) {
        if (a>b) std::swap(a,b);
        if (int(race.ticks())-lastHit_[a][b]>42) {
            ++contacts;++entries[a].contacts;++entries[b].contacts;
        }
        lastHit_[a][b]=int(race.ticks());
    }
    if (!settings.damage) return;
    moving_.clear(); hits_.clear();
    const auto& track=circuit(race);
    for (std::size_t i=0;i<entries.size();++i) {
        auto& c=race.cars[i];
        if (c.retired || race.waiting(i) || race.visiting(i) || (!exhibition_ && c.finished)) continue;
        auto& d=race.drivers_[i];
        auto& v=race.vehicles_[i];
        moving_.push_back({i,{c,d.vx,d.vy,d.yaw,v.mass(),v.inertia()},{d.oldX,d.oldY}});
    }
    if (!exhibition_) hazards.collect(track,race.elapsed,moving_,hits_);
    for (std::size_t i=0;i<entries.size();++i) if (auto& lost=entries[i].health.lost)
        if (auto hit=Hazards::collide(track,race.elapsed,moving_,i,*lost)) hits_.push_back(*hit);
    if (exhibition_) hazards.collect(track,race.elapsed,moving_,hits_);
    for (const auto& hit:hits_) {
        const auto i=hit.driver;
        race.cars[i].touching=true;
        entries[i].health.collect(race.vehicles_[i],hit,exhibition_);
        event(race,i,Kind::debris,hit.part ? std::string(partNames[unsigned(*hit.part)]) : "Loose wheel",hit.speed);
        messages(race,i);
    }
    for (const auto& item:moving_) {
        const auto i=item.driver;
        if (item.body.car.impact>0) strike(race,i,Strike::measured(item.body.car),keepRetiredCars);
    }
    if (settings.recovery) dispatch.collisions(race,*this,moving_);
    moving_.clear();
}

void Live::finishStep(Race& race,bool autopilot)
{
    for (std::size_t i=0;i<entries.size();++i) {
        if (race.waiting(i) || race.visiting(i)) {
            entries[i].moved=race.ticks();entries[i].engineStopped=0;
            continue;
        }
        if (settings.officials) director.review(race,*this,i);
        auto& car=race.cars[i];
        if (car.retired || car.finished) continue;
        auto& entry=entries[i];
        auto& v=race.vehicles_[i];
        auto& health=entry.health;
        if (settings.damage && !exhibition_ && race.pack_) {
            if (health.puncture<0) for (int n=0;n<4;++n)
                if (v.wheels.state.tyres[n].punctured) { health.flat(v,n);break; }
            if (race.ticks()%12==0 && settings.reliability!=Reliability::off && !race.drivers_[i].inLane)
                health.wear(circuit(race),car,v,v.wheels.state.tyrePace,race.length());
            const auto reason=health.check(v,car,i,race.elapsed,hazards,settings.reliability);
            messages(race,i);
            if (!reason.empty()) {retire(race,i,reason);continue;}
        }
        if (race.drivers_[i].inLane || director.stopped()) entry.moved=race.ticks();
        if (settings.marshalRecovery) {
            const bool off=v.power.stalled || car.rpm<600 || v.power.failure!=PowertrainFault::none;
            const bool stopped=off && car.speed<.6 && !race.drivers_[i].inLane && !director.stopped();
            entry.engineStopped=stopped ? entry.engineStopped+1 : 0;
            if (entry.engineStopped>=5*120) {
                retire(race,i,v.power.stalled ? "Stalled" : "Engine stopped");
                continue;
            }
        }
        if (settings.allowStranded && race.ticks()-entry.moved>=1200 && (i!=race.seat() || autopilot))
            retire(race,i,"Stranded");
    }
    if (settings.recovery) dispatch.advance(race,*this,director.stopped());
    if (settings.officials) director.report(race,*this);
}
} // namespace df
