#include "strategy.hpp"
#include "random_stream.hpp"
#include <algorithm>
#include <cmath>

namespace df {
namespace {
using Tyre=TyreCompound;
using Kind=LiveEvent::Kind;
std::optional<Transfer> returning(const std::optional<Preparation>& job,double now) {
    if (!job) return {};
    const auto* move=job->current(now);
    if (!move) return {};
    double d=move->progress(now);
    if (move->returning) d=1-d;
    if (d<.01) return {};
    return Transfer{move->id,true,move->wrong,now,now+3.6*d,1-d};
}
bool available(const Race& race,std::size_t i) {
    auto& c=race.cars[i];
    return !c.finished && !c.retired && !race.live()->director.stewards[i].blackFlag;
}
}
double Transfer::progress(double now) const {
    return initial+(1-initial)*std::clamp((now-start)/(end-start),0.,1.);
}
const Transfer* Preparation::current(double now) const {
    for (auto& move:moves) if (now<move.end) return &move;
    return order>=0 && !moves.empty() ? &moves.back() : nullptr;
}
void PitLane::cancel(std::size_t i,double now) {
    auto& job=staging[i];
    if (auto move=returning(job,now)) job=Preparation{job->lap,-1,{*move}};
    else job.reset();
}
void PitLane::prepare(Race& race,const Allocation& stock,std::size_t i,const PitStop& stop,bool advance,bool check) {
    if (!staffed_ || stop.set<0) return;
    auto& old=staging[i];
    if (old && old->lap==stop.lap && old->order==stop.set && (!check || old->delivered()==stop.set)) return;
    const auto mate=i^1;
    auto& other=staging[mate];
    const bool rushed=(other && other->lap==stop.lap && other->order>=0) || (visits[mate] && !visits[mate]->fitted);
    auto quote=crew[i/2].estimate(3.8,std::array{1,2},race.environment()->wet,rushed);
    const double fetch=std::max(3.2,quote.clean)+.75*rushed;
    double start=race.elapsed;
    Preparation job{stop.lap,stop.set};
    if (auto move=returning(old,start)) {
        if (check && move->id!=stop.set) move->wrong=true;
        job.moves.push_back(*move);
        start=move->end;
    }
    if (!old) {
        RandomStream rng((std::uint64_t(race.settings().seed)<<20)+(i<<15)+(stop.lap<<8)+0xB417);
        job.wrongCar=advance && rng.unit()<quote.risk*.26 && human_!=mate && available(race,mate)
                    && !visits[mate] && completed_[mate]+1==stop.lap && target(mate,race.lapCount())!=stop.lap
                    && eta(race,mate)>0 && eta(race,mate)<=eta(race,i);
        if (!job.wrongCar && rng.unit()<quote.risk*.92) {
            std::vector<int> candidates;
            for (int k=0;k<13;++k) if (compoundOf(k)!=stop.compound &&
                stock.choose(i,compoundOf(k),Run::race,k)>=0) candidates.push_back(k);
            if (!candidates.empty()) {
                const int id=candidates[rng.below(unsigned(candidates.size()))];
                job.moves.push_back({id,false,false,start,start+fetch});
                bool reserved=std::ranges::any_of(plans[i],[&](const auto& row){return row.lap>stop.lap && row.set==id;});
                if (!reserved && rng.unit()<std::min(.36,quote.risk*1.7)) {old=std::move(job);return;}
                job.moves.push_back({id,true,true,start+fetch,start+fetch+3.6});start=job.moves.back().end;
            }
        }
    }
    job.moves.push_back({stop.set,false,false,start,start+fetch});
    if (job.wrongCar) race.live()->event(race,mate,Kind::pit,"Box on lap "+std::to_string(stop.lap));
    old=std::move(job);
}
void PitLane::stage(Race& race,const Allocation& stock) {
    if (!staffed_) return;
    const bool green=std::ranges::none_of(race.cars,&Car::finished);
    for (std::size_t i=0;i<6;++i) {
        auto& v=visits[i];auto& job=staging[i];auto& plan=plans[i];
        bool locked=v && v->stop.set>=0 && v->jam.decision!=Jam::Decision::release;
        if (locked && v->fitted) {job.reset(); continue;}
        if (!v && green && available(race,i) && !plan.empty() && plan[0].lap==completed_[i]+1 &&
            plan[0].compound && ((job && job->order>=0) || eta(race,i)<=8)) {
            auto stop=plan[0];
            if (job && job->order>=0 && job->lap==stop.lap && compoundOf(job->order)==stop.compound &&
                (stop.set<0 || stop.set==job->order)) stop.set=job->order;
            else stop.set=resolve(stock,i,stop,std::span(plan).subspan(1),race.lapCount());
            if (stop.set>=0) {
                stop.compound=compoundOf(stop.set);
                prepare(race,stock,i,stop,true);
                locked=true;
            }
        }
        if (locked) {
            if (job && !job->reported) for (auto& move:job->moves) if (move.wrong && move.start<=race.elapsed) {
                race.live()->event(race,i,Kind::pit,"Wrong tyres brought out, fetching "+std::string(setCodes.at(job->order)));
                job->reported=true;break;
            }
        } else if (job && job->order>=0) cancel(i,race.elapsed);
        else if (job && job->ready()<=race.elapsed) job.reset();
    }
}

void PitLane::crossing(Race& race,Allocation& stock,std::size_t i,int lap) {
    int left=race.lapCount()-lap;
    if (visits[i] || left<=0 || !available(race,i) || std::ranges::any_of(race.cars,&Car::finished)) return;
    auto& rows=plans[i];auto& v=race.vehicle(i);auto& e=v.engine;
    auto& weather=*race.environment();
    const auto& s=v.wheels.setup.tyres;
    if (automated(i)) {
        const auto& health=race.live()->entries[i].health;
        const bool closed=!e.spec.rules.refuelling;
        bool urgent=(!closed && e.state.fuel<(left>1 ? 1.38 : 1.05)) || (left>=5 && stock.current(i,v.wheels).life()<.03);
        bool wet=weather.wet;
        if (weather.enabled()) {
            wet=weather.water>(s.compound==Tyre::wet ? .21 : .30+.08*(i%2));
            if (weather.rain>.62 && weather.water>.12) wet=true;
            if (!rows.empty() && rows[0].lap==lap && rows[0].compound==Tyre::wet && weather.rain>.03) wet=true;
            if (wet!=(s.compound==Tyre::wet) && (left>=4 || (wet && left>=2 && weather.rain>.5))) {
                urgent=true;
                while (!rows.empty() && rows[0].lap<=lap+4) rows.erase(rows.begin());
            }
        }
        const auto jobs=repairList(v,health,left);
        bool tyres=health.puncture>=0 || tyreWarning(v,race.live()->settings.reliability!=Reliability::off);
        urgent|=jobs.any() || tyres;
        if (urgent && (rows.empty() || rows[0].lap>lap)) {
            if (!rows.empty() && rows[0].lap-lap<=3) rows[0].lap=lap;
            else {
                auto n=target(i,race.lapCount())-lap;
                rows.insert(rows.begin(),{lap,n<=10 ? Tyre::supersoft : Tyre::hard,fuelLoad(n)});
            }
        }
        if (!rows.empty() && rows[0].lap==lap) {
            auto& row=rows.front();
            const int distance=(rows.size()>1 ? rows[1].lap : race.lapCount())-lap;
            row.repairs=jobs;
            row.fuel=closed ? 0 : fuelLoad(distance,e.spec.turbo ? e.spec.turbo->boost : 0);
            if (weather.enabled() || (!row.compound && tyres)) {
                row.compound=wet ? Tyre::wet : distance<=10 ? Tyre::supersoft : distance<=20 ? Tyre::soft : Tyre::hard;
                if (row.set>=0 && compoundOf(row.set)!=row.compound) row.set=-1;
            }
        }
    }
    if (!rows.empty() && rows[0].lap==lap) {
        auto stop=rows[0];rows.erase(rows.begin());
        arrive(race,stock,i,stop);
    } else if (auto& other=staging[i^1];other && other->wrongCar && other->lap==lap && !visits[i^1] && i!=human_) {
        other->wrongCar=false;
        arrive(race,stock,i,{lap,{},0,s.coldPressure},true);
    }
}
} // namespace df
