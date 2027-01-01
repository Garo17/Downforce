#include "strategy.hpp"
#include "suzuka_pit.hpp"
#include "circuit_period.hpp"
#include <algorithm>
#include <cmath>
#include <tuple>

namespace df {
namespace {
using Tyre=TyreCompound;
int nearest(double x) {return int(std::nearbyint(x));}
void require(bool okay,const char* message) {if (!okay) throw std::invalid_argument(message);}
Tyre dry(int distance) {return distance<=10 ? Tyre::supersoft : distance<=20 ? Tyre::soft : Tyre::hard;}
double boost(const PowertrainSpec& spec) {return spec.turbo ? spec.turbo->boost : 0.;}
void singleTank(Strategy& plan) {for (auto& row:plan) row.fuel=row.lap==0 ? 30 : 0;}
double rate(double bar,int map) {return std::array{.89,1.,1.11}.at(map)*(1+.25*.12*bar*(map==0 ? .65 : 1.));}
}

Json PitStop::save() const {
    Json jobs=Json::array();
    for (unsigned k=0;k<repairs.size();++k) if (repairs[k]) jobs.push_back(workNames[k]);
    return Json::object({{"lap",lap},{"compound",compound ? Json(int(*compound)) : Json{}},{"fuel",fuel},
        {"setup",savePressure(pressure)},{"repairs",jobs},{"set_id",set<0 ? Json{} : Json(setCodes.at(set))}});
}
PitStop PitStop::load(const Json& v) {
    PitStop row;
    row.lap=v["lap"].get<int>(); row.fuel=v["fuel"].get<int>();
    require(row.lap>=0 && row.lap<=50 && row.fuel>=0 && row.fuel<=30,"Invalid lap or fuel target.");
    if (!v["compound"].is_null()) {
        auto k=v["compound"].get<unsigned>();require(k<4,"Unknown tyre.");row.compound=Tyre(k);
    }
    if (auto x=v.find("setup")) row.pressure=readPressure(*x);
    if (auto x=v.find("set_id");x && !x->is_null()) {
        row.set=setIndex(x->as_string());
        require(row.set>=0 && row.compound==compoundOf(row.set),"Set does not match compound.");
    }
    if (auto x=v.find("repairs")) for (auto& job:x->as_array()) {
        auto it=std::ranges::find(workNames,job.as_string());
        require(it!=workNames.end() && !row.repairs[it-workNames.begin()],"Unknown or duplicate repair.");
        row.repairs.set(it-workNames.begin());
    }
    repairTime(row.repairs);
    return row;
}
int fuelLoad(int laps,double bar,int map,double multiplier) {
    require(laps>=0 && laps<=50 && std::isfinite(bar) && bar>=0 && multiplier>0,"Invalid fuel request.");
    return int(std::min(30.,std::ceil(laps*rate(bar,map)*multiplier*1.07+.6)));
}
Strategy basicStrategy(int laps,int kind,double bar) {
    require(laps>0 && laps<=50 && kind>=0 && kind<=2,"Invalid race distance or strategy.");
    Strategy rows;
    const int limit=tyreLife[kind];
    for (int start=0;start<laps;start+=limit) {
        const int n=std::min(laps-start,limit);
        const auto tyre=(kind==1 && n<=10 && start) ? Tyre::supersoft : Tyre(kind);
        rows.push_back({start,tyre,fuelLoad(n,bar)});
    }
    return rows;
}
Strategy rainStrategy(int laps,const Forecast& f,int car,double bar) {
    require(laps>0 && laps<=50 && car>=0 && car<6,"Invalid forecast entry.");
    std::vector<std::pair<int,bool>> windows{{0,f.wetStart}};
    const int second=car%2;
    for (auto& e:f.events) {
        auto delay=(e.raining ? 8. : 51.)/f.rate;
        const auto estimate=(e.time+delay)/(f.lapSeconds*(e.raining ? 1.02 : 1.07));
        const int stop=std::max(1,nearest(estimate)+second*(e.raining ? 1 : -1));
        if (stop<laps-1 && stop>windows.back().first && (e.raining || laps-stop>=3)) windows.emplace_back(stop,e.raining);
    }
    Strategy rows;
    for (std::size_t k=0;k<windows.size();++k) {
        auto [start,wet]=windows[k];
        int n=(k+1<windows.size() ? windows[k+1].first : laps)-start;
        int limit=wet ? 21-second : second ? 20 : 25;
        int count=(n+limit-1)/limit;
        auto mark=[&](int j){return start+nearest(double(n*j)/count)+(j && j<count ? second : 0);};
        for (int j=0;j<count;++j) {
            int a=mark(j),b=mark(j+1);
            rows.push_back({a,wet ? Tyre::wet : dry(b-a),fuelLoad(b-a,bar)});
        }
    }
    return rows;
}
Strategy suggestion(int laps,const Forecast& f,int car,const PowertrainSpec& spec) {
    Strategy plan;
    if (f.wetStart || (car<2 && !f.events.empty() && laps>=6)) plan=rainStrategy(laps,f,car,boost(spec));
    else plan=basicStrategy(laps,std::array{laps<=10 ? 2 : 0,1,1,0,0,1}.at(car),boost(spec));
    if (!spec.rules.refuelling) singleTank(plan);
    return plan;
}
std::vector<int> resolveSets(const Allocation& stock,std::size_t i,std::span<const PitStop> rows,int laps,bool strict) {
    std::vector<int> result(rows.size(),-1),spans(rows.size());
    int end=laps;
    for (auto j=rows.size();j>0;--j) if (rows[j-1].compound) {
        spans[j-1]=end-rows[j-1].lap;
        end=rows[j-1].lap;
    }
    Allocation::Used taken;
    for (bool explicitSet:{true,false}) for (std::size_t j=0;j<rows.size();++j) {
        const auto& row=rows[j];
        if (!row.compound) {require(row.set==-1,"No set for a fuel-only stop.");continue;}
        if ((row.set!=-1)!=explicitSet) continue;
        int id=stock.choose(i,*row.compound,Run::race,row.set,taken,spans[j]);
        if (id>=0) {result[j]=id;taken.set(id);}
        else require(!strict,"Unavailable tyre. Check the driver's remaining sets and duplicate bookings.");
    }
    return result;
}
int otherTyres(const Allocation& stock,std::size_t i,Tyre preferred,int distance,bool wet) {
    std::optional<std::tuple<bool,bool,bool,double>> best;
    int id=-1;
    for (int k=0;k<13;++k) {
        auto& s=stock.sets.at(i)[k];
        if (!s.available(Run::race) || stock.fitted[i]==k) continue;
        auto kind=compoundOf(k);
        double life=s.life()*tyreLife[int(kind)];
        auto rank=std::tuple{(kind==Tyre::wet)==wet,life>=distance,kind==preferred,life};
        if (!best || rank>*best) {best=rank;id=k;}
    }
    return id;
}
int timedSet(const Allocation& stock,std::size_t i,Tyre preferred,Run run,int id,int laps) {
    int count=0;std::array<int,4> serviceable{};
    for (int k=0;k<13;++k) if (stock.sets.at(i)[k].damage().empty()) {
        ++count;++serviceable[int(compoundOf(k))];
    }
    if (count<=1) return -1;
    auto chosen=stock.choose(i,preferred,run,id,{},laps);
    if (i<2) {require(chosen>=0,"Choose another tyre set for this timed run.");return chosen;}
    if (preferred==Tyre::wet) return serviceable[3]>1 ? chosen : -1;
    if (run==Run::qualifying) {
        if (chosen<0) chosen=stock.choose(i,Tyre::soft,run);
        if (chosen<0) chosen=stock.choose(i,Tyre::hard,run);
        return chosen;
    }
    for (auto candidate:{preferred,Tyre::hard,Tyre::soft,Tyre::supersoft}) if (serviceable[int(candidate)]>1) {
        int k=stock.choose(i,candidate,run,-1,{},laps);
        if (k>=0 && stock.sets[i][k].life()*tyreLife[int(candidate)]>=laps) return k;
    }
    return -1;
}

bool tyreWarning(const Vehicle& car,bool failures) {
    for (auto& t:car.wheels.state.tyres) {
        if (t.spot>=.65 || (failures && (t.risk>=.75 || t.leak>0))) return true;
        for (auto& strip:t.tread) if (strip.blister>=.65) return true;
    }
    return false;
}
Repairs repairList(const Vehicle& car,const Health& health,int left) {
    using W=Work;
    Repairs work;
    const auto& e=car.engine.state;
    const auto& setup=car.engine.setup();
    for (unsigned n=0;n<Health::components;++n) {
        const auto p=W(n);
        const double d=health.damage[n]-(p==W::engine ? health.defectShare : 0);
        if (d>=.78 || (p==W::oil && (e.oil.leak || e.oil.litres<.6*setup.oil.capacity))
            || (p==W::brakes && std::ranges::any_of(car.wheels.state.brakes,[](auto& brake){return brake.crack>=.04;}))
            || (left>1 && (d>=.6 || (p!=W::engine && d>=.30 && health.fault && health.fault->component==p))))
            work.set(n);
    }
    if (!work[0]) {
        Repairs jobs;
        for (unsigned n=0;n<=6;++n) {
            const auto p=W(unsigned(W::pistons)+n);
            const double wear=n==6 ? e.oil.bearingWear : e.life.wear[n];
            if (wear>=(left>1 ? .65 : .84) || (left>1 && health.fault && health.fault->component==W::engine &&
                health.fault->engineJob()==p && health.fault->origin!=ComponentFault::Origin::design)) jobs.set(unsigned(p));
        }
        const auto& fire=e.ignition;
        if (std::ranges::any_of(fire.plugs,[](auto& plug){return plug.wear>=.78;})) jobs.set(unsigned(W::plugs));
        if (std::max({fire.coil,fire.distributor,fire.wiring})>=.75) jobs.set(unsigned(W::electrics));
        if (repairTime(jobs)>=workTime[0]) work.set(0); else work|=jobs;
    }
    if (std::max(e.delivery.wear,e.delivery.reserveWear)>=.8) work.set(unsigned(W::fuelPump));
    if (car.rack.wear>=.7 || std::abs(car.rack.bent)>.25) work.set(unsigned(W::rack));
    if (car.rack.year>=1991 && car.rack.servo>=.7) work.set(unsigned(W::servo));
    auto& h=e.hydraulics;
    bool lines=std::max({h.leak,h.brakeLeak[0],h.brakeLeak[1]})>.01;
    bool pump=car.engine.spec.year>=1986 && std::max(h.wear,h.accumulator)>=.72;
    if (lines) work.set(unsigned(W::hydraulicLines));
    if (pump) work.set(unsigned(W::hydraulicPump));
    if (!lines && !pump && (h.fluid<.3 || h.contamination>.65)) work.set(unsigned(W::hydraulicFluid));
    if (e.electrical.charge<.10 || e.electrical.health<.40) work.set(unsigned(W::battery));
    if (std::max({e.electrical.wear,e.electrical.belt,e.electrical.regulator})>=.78 || setup.electricalMode==2)
        work.set(unsigned(W::alternator));
    return work;
}

std::array<int,6> PitLane::grid(const StrategySettings& options,const Allocation& stock,const Forecast& forecast,
                               int laps,unsigned seed,std::vector<VehicleSetup>& cars) {
    require(cars.size()==6,"A championship field needs six cars.");
    delegate=options.delegate;
    staffed_=bool(options.crew);
    if (staffed_) crew={*options.crew,Mechanics::build(seed,1),Mechanics::build(seed,2)};
    std::array<int,6> chosen{};
    for (int i=0;i<6;++i) {
        auto& v=cars[i];auto& plan=plans[i];
        bool supplied=i<2 && !options.plans[i].empty();
        plan=supplied ? options.plans[i] : suggestion(laps,forecast,i,v.spec);
        // Split team-mates across the two laps around half distance.
        if (mandatoryStop && plan.size()==1) plan.push_back({(laps+i%2)/2,Tyre::supersoft,0});
        require(plan.front().lap==0 && plan.front().compound && plan.front().repairs.none(),"Choose grid tyres.");
        if (supplied) require(plan.size()<=5,"Four planned pit stops maximum.");
        int last=-1;
        for (auto& row:plan) {
            require(row.lap>last && row.lap<laps && validPressure(row.pressure) && row.fuel>=0 && row.fuel<=30,
                    "Invalid grid strategy.");
            repairTime(row.repairs);last=row.lap;
        }
        if (!v.spec.rules.refuelling) singleTank(plan);
        auto start=plan.front();
        auto id=resolveSets(stock,i,plan,laps,supplied).front();
        if (id<0) id=otherTyres(stock,i,*start.compound,plan.size()>1 ? plan[1].lap : laps,forecast.wetStart);
        require(id>=0,"No serviceable set for the grid.");
        chosen[i]=id;
        v.wheels.tyres.mode=TyreMode::stint;
        v.wheels.tyres.compound=compoundOf(id);
        v.wheels.tyres.coldPressure=start.pressure;
        v.engine.startingFuel=start.fuel;
        v.engine.fuelMap=i<2 ? options.mixtures[i] : 1;
        plan.erase(plan.begin());
    }
    return chosen;
}
void PitLane::start(Race& race,Allocation& stock,const std::array<int,6>& chosen) {
    require(race.cars.size()==6 && race.environment() && race.live() && race.pack() && race.timers_.size()==6,
            "Pit lane requires a complete race.");
    const auto& track=*race.settings().track->circuit;
    const auto& gate=track.gates.at(0);
    center_=gate.center;axis_=gate.forward;
    suzuka_=track.originalSuzuka();
    branch_=track.originalPeriod()?track.period:nullptr;
    mapped_=branch_ || suzuka_ || (track.adelaide && !track.reverse && !track.baseRoute().empty()
         && track.route.front().x==track.baseRoute().front().x && track.route.front().y==track.baseRoute().front().y);
    for (auto i=0;i<6;++i) {
        auto& w=race.vehicle(i).wheels;
        stock.fit(i,w,chosen[i],Run::race,w.setup.tyres.coldPressure);
    }
}
bool PitLane::fuelShort(const Race& race,std::size_t i) const {
    const auto& engine=race.vehicle(i).engine;
    const auto& spec=engine.spec;
    bool closed=!spec.rules.refuelling;
    int laps=race.lapCount(),aim=closed ? laps : target(i,laps);
    const double need=std::max(0.,aim-race.progress(i)/race.length());
    int litres=spec.rules.tank(bool(spec.turbo));
    double nominal=litres==220 ? 175. : litres==195 ? 167. : litres==150 ? 137. : 80.;
    double scale=closed ? 30*nominal/((litres ? litres : 100)*laps) : 1.;
    return engine.state.fuel<need*1.035*rate(boost(spec),1)*scale;
}
double PitLane::eta(const Race& race,std::size_t i) const {
    const double distance=std::max(0.,(completed_[i]+1)*race.length()-race.progress(i));
    const auto mark=branch_ ? branch_->entry : suzuka_ ? suzuka::pit::decision : mapped_ ? -294. : 0.;
    return (distance+mark)/std::clamp(race.cars[i].speed,20.,66.);
}
int PitLane::resolve(const Allocation& stock,std::size_t i,const PitStop& row,std::span<const PitStop> later,int laps) const {
    if (!row.compound) return -1;
    Strategy plan{row};
    plan.insert(plan.end(),later.begin(),later.end());
    const int id=resolveSets(stock,i,plan,laps,false)[0];
    if (automated(i) && (id<0 || stock.sets[i][id].life()<.2))
        return otherTyres(stock,i,*row.compound,(later.empty() ? laps : later.front().lap)-row.lap,row.compound==Tyre::wet);
    return id;
}
void PitLane::validateStops(const Race& race,const Allocation& stock,std::size_t i,const Strategy& rows) const {
    require(i<2 && !race.cars[i].finished && !race.cars[i].retired && !visits[i],"Car unavailable for a pit call.");
    require(!owesStop(i) || !rows.empty(),"One pit stop is mandatory. Choose a lap before the finish.");
    require(rows.size()<=4,"Four planned pit stops maximum.");
    int last=completed_[i];
    auto& v=race.vehicle(i);
    for (auto& row:rows) {
        require(row.lap>last && row.lap<race.lapCount() && row.fuel>=0 && row.fuel<=30 && validPressure(row.pressure),
                "Select a future stop before the finish, a legal fuel target and valid pressures.");
        require(!row.repairs[unsigned(Work::servo)] || v.rack.year>=1991,"No steering servo fitted.");
        require(!row.repairs[unsigned(Work::hydraulicPump)] || v.engine.spec.year>=1986,"No hydraulic pump fitted.");
        require((!row.repairs[unsigned(Work::frontWing)] || v.setup.wing.front) &&
                (!row.repairs[unsigned(Work::rearWing)] || v.setup.wing.rear),"No such wing fitted.");
        repairTime(row.repairs);
        last=row.lap;
    }
    resolveSets(stock,i,rows,race.lapCount(),true);
    if (mapped_ && !rows.empty() && rows[0].lap==completed_[i]+1 && eta(race,i)<=0)
        throw std::invalid_argument("The car has already passed pit entry.");
}
void PitLane::schedule(Race& race,const Allocation& stock,std::size_t i,Strategy rows) {
    validateStops(race,stock,i,rows);
    if (!race.vehicle(i).engine.spec.rules.refuelling) singleTank(rows);
    plans[i]=std::move(rows);
    race.live()->event(race,i,LiveEvent::Kind::pit,plans[i].empty() ? "Staying out" :
                       "Box on lap "+std::to_string(plans[i].front().lap));
    if (!plans[i].empty() && target(i,race.lapCount())==target(1-i,race.lapCount()))
        race.live()->event(race,i,LiveEvent::Kind::pit,"Both cars due, crew may queue");
}
void PitLane::decideMismatch(Race& race,const Allocation& stock,std::size_t i,bool box) {
    require(i<2 && mismatch[i]>=0,"No wrong-set decision pending.");
    if (box) {
        auto rows=plans[i];
        int lap=completed_[i]+1+(mapped_ && eta(race,i)<=0);
        auto it=std::lower_bound(rows.begin(),rows.end(),lap,[](auto& r,int n){return r.lap<n;});
        if (it==rows.end() || it->lap!=lap)
            it=rows.insert(it,{lap,{},0,race.vehicle(i).wheels.setup.tyres.coldPressure});
        it->compound=compoundOf(mismatch[i]);it->set=mismatch[i];
        schedule(race,stock,i,std::move(rows));
    }
    mismatch[i]=-1;
}
} // namespace df
