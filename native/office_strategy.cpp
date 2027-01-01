#include "office_strategy.hpp"
#include "office_internal.hpp"
#include "gp_driver.hpp"

namespace df::office {
namespace {
using namespace detail;
using Tyre=TyreCompound;

constexpr std::array horizon{1,2,3,5};
constexpr std::array resolution{1.65,1.05,.65,.35};
constexpr std::array reviews{6,4,3,2};
constexpr double entryTime=4.,exitTime=4.;

struct Projection { double loss=0,queue=0; int place=0; double gap=0,traffic=0; };

bool racing(const Car& car) { return !car.retired && !car.finished; }

int nextLap(const Race& race,const PitLane& pits,std::size_t car) {
    return race.cars[car].lap+(pits.mapped() && pits.eta(race,car)<=0.);
}

double toLine(const Race& race,int lap,std::size_t car) { return std::clamp(lap-race.progress(car)/race.length(),0.,1.); }

double clock(const Race& race,const Forecast& forecast,std::size_t i) {
    const auto& car=race.cars[i];
    const auto nominal=forecast.lapSeconds;
    if (car.last>.70*nominal && car.last<1.22*nominal) return car.last;
    return car.best>0. ? car.best : nominal;
}

double fastestWear(const Vehicle& vehicle) {
    double peak=0.;
    for (const auto& tyre:vehicle.wheels.state.tyres) for (const auto& strip:tyre.tread) peak=std::max(peak,strip.wear);
    return peak;
}

double averageWear(const Vehicle& vehicle) {
    double total=0.;
    for (const auto& tyre:vehicle.wheels.state.tyres) for (const auto& strip:tyre.tread) total+=strip.wear;
    return total/12.;
}

double remainingLife(const Vehicle& vehicle,double water,int pace) {
    const auto& compound=vehicle.wheels.setup.tyres;
    const auto wet=compound.compound==Tyre::wet;
    const auto peak=fastestWear(vehicle), mean=averageWear(vehicle);
    const auto concentration=mean>0. ? peak/mean : 1.;
    const auto base=wet ? (1.+2.2*std::pow(std::max(0.,1.-water/.45),2))*compound.wetWear : (1.-.2*water)*compound.dryWear;
    const auto abrasion=std::array{.84,1.,1.19}.at(static_cast<std::size_t>(pace))*vehicle.wheels.state.tyreStress*base;
    return std::max(0.,1.-peak)*tyreLife.at(static_cast<std::size_t>(compound.compound))/std::max(.001,concentration*abrasion);
}

double burn(const Race& race,std::size_t car) {
    constexpr std::array maps{.89,1.,1.11}, paces{.90,1.,1.065};
    const auto& engine=race.vehicle(car).engine;
    const auto& spec=engine.spec;
    const auto& setup=engine.setup();
    const auto litres=spec.rules.tank(spec.turbo.has_value());
    const auto nominal=litres==220 ? 175. : litres==195 ? 167. : litres==150 ? 137. : 80.;
    const auto scale=spec.rules.refuelling ? 1. : 30.*nominal/((litres ? litres : 100)*race.lapCount());
    return paces.at(static_cast<std::size_t>(race.pack()->driver(car).runPace))*maps.at(static_cast<std::size_t>(setup.fuelMap))
        *engine.state.fuelDuty*scale*fuelCalibration(setup);
}

Tyre slick(int length) { return length<=9 ? Tyre::supersoft : length<=18 ? Tyre::soft : Tyre::hard; }

std::string seconds(double time,int precision) {
    const auto scale=precision==1 ? 10. : 100.;
    const auto value=roundEven(time*scale);
    const auto whole=static_cast<int>(value/scale);
    const auto decimal=value-static_cast<int>(whole*scale);
    return std::to_string(whole)+"."+(precision==2 && decimal<10 ? "0" : "")+std::to_string(decimal)+"s";
}

double labour(const Mechanics& crew,const PitStop& stop,double added,bool wet,bool rushed) {
    std::vector<int> roles;
    const auto repairs=repairTime(stop.repairs);
    if (repairs>0.) roles.push_back(0);
    if (stop.compound) roles.insert(roles.end(),{1,2,3});
    if (added>0.) roles.push_back(4);
    roles.push_back(5);
    return crew.estimate(serviceTime(stop.compound.has_value(),added)+repairs,roles,wet,rushed).clean;
}

Strategy revised(const Strategy& before,const PitStop& stop,bool insert) {
    Strategy rows{stop};
    if (!before.empty()) rows.insert(rows.end(),before.begin()+!insert,before.end());
    return rows;
}

class ForecastDesk {
    const Race& race;
    const PitLane& pits;
    const Allocation& stock;
    const Json& person;
    const std::array<std::string,6>& names;
    const std::size_t car;
    const Vehicle& vehicle;
    const Forecast& forecast;
    const Strategy& rows;
    const Mechanics& crew;
    const int horizonLaps,lap,laps,planned,end;
    const double distance,pace,water,rate,fuel;
    const bool refuel;
    const Tyre fitted;
    double error=0.,drift=0.,life=0.;
    int confidence=0;

    bool wetAt(int n,double loss=0.) const {
        const auto remaining=std::max(0.,n-distance);
        const auto reach=std::min(static_cast<double>(horizonLaps),remaining+.50);
        const auto estimate=forecast.expectedWater(race.elapsed+std::max(0.,reach+drift)*pace+loss);
        const auto blend=std::min(.90,.45+.15*(remaining+loss/pace));
        return water*(1.-blend)+estimate*blend>=(fitted==Tyre::wet ? .23 : .34);
    }

    PitStop stopAt(int n,std::optional<Tyre> compound) const {
        auto result=rows.empty() ? PitStop{n,compound,0,vehicle.wheels.setup.tyres.coldPressure} : rows.front();
        const auto& engine=vehicle.engine;
        const auto turbo=engine.spec.turbo ? engine.spec.turbo->boost : 0.;
        const auto fuelTarget=fuelLoad(std::max(0,end-n),turbo,engine.setup().fuelMap,fuelCalibration(engine.setup()));
        const auto carry=std::max(0.,engine.state.fuel-(n-distance)*rate);
        result.lap=n;
        result.compound=compound;
        result.fuel=refuel ? std::max(result.fuel,carry<fuelTarget-.6 ? fuelTarget : 0) : 0;
        return result;
    }

    double queueAt(int n) const {
        const auto mate=car^1;
        if (!racing(race.cars[mate])) return 0.;
        if (pits.visits[mate]) {
            const auto row=std::find_if(crew.history.rbegin(),crew.history.rend(),[&](const StopReport& known) { return known.car==static_cast<int>(mate); });
            if (row!=crew.history.rend() && !row->done)
                return std::max(0.,row->start+row->service-(row->revealed ? 0. : row->delay)-race.elapsed-(n-distance)*pace-entryTime);
            return 0.;
        }
        const auto& other=pits.plans[mate];
        auto gap=(race.progress(mate)-race.progress(car))*pace/race.length();
        if (race.elapsed<2.) gap=(race.cars[car].position-race.cars[mate].position)*.25;
        if (other.empty() || other.front().lap!=n || gap<0. || (gap==0. && mate>car)) return 0.;
        const auto remaining=race.vehicle(mate).engine.state.fuel-(n-distance)*burn(race,mate);
        const auto added=std::max(0.,other.front().fuel-std::max(0.,remaining));
        return std::max(0.,labour(crew,other.front(),added,wetAt(n),false)-gap);
    }

    Projection project(const PitStop& work) const {
        const auto carry=std::max(0.,vehicle.engine.state.fuel-(work.lap-distance)*rate);
        const auto added=std::max(0.,work.fuel-carry);
        Projection result;
        result.queue=queueAt(work.lap);
        result.loss=entryTime+exitTime+result.queue+labour(crew,work,added,wetAt(work.lap),result.queue>0.)+error;
        if (race.elapsed<2.) return result;
        result.place=1;
        const auto travel=(work.lap-distance)*pace+result.loss;
        auto nearest=std::numeric_limits<double>::infinity();
        for (std::size_t i=0;i<6;++i) if (i!=car) {
            if (race.cars[i].finished) ++result.place;
            if (!racing(race.cars[i])) continue;
            const auto gap=(race.progress(i)-race.progress(car))*pace/race.length();
            const auto speed=std::clamp(pace/clock(race,forecast,i),.90,1.10);
            double delay=0.;
            if (const auto& visit=pits.visits[i]) {
                delay=visit->remaining;
                const auto standing=visit->phase==PitVisit::Phase::approach || visit->phase==PitVisit::Phase::queue;
                if (standing) delay+=serviceTime(visit->stop.compound.has_value(),visit->added)+visit->repairs;
                if (standing || visit->phase==PitVisit::Phase::service) delay+=exitTime;
            }
            const auto head=gap+result.loss+travel*(speed-1.)-std::min(delay,travel);
            if (head>0.) {
                ++result.place;
                nearest=std::min(nearest,head);
            }
        }
        result.place=std::min(6,result.place);
        if (std::isfinite(nearest)) {
            result.gap=nearest;
            result.traffic=std::max(0.,2.2-nearest);
        }
        return result;
    }

    struct Move { std::string call,reason; int lap; double gain; };

    std::optional<Move> attack(const Projection& projected,Tyre compound,int latest) const {
        if (race.elapsed<4. || fitted==Tyre::wet) return {};
        if (planned==lap+1 && lap<laps-1) {
            const auto early=project(stopAt(lap,compound));
            career::Positions order=career::carOrder;
            std::ranges::stable_sort(order,[&](int a,int b) { return race.cars.at(static_cast<std::size_t>(a)).position>race.cars.at(static_cast<std::size_t>(b)).position; });
            for (const auto slot:order) {
                const auto i=static_cast<std::size_t>(slot);
                if (i/2==car/2 || !racing(race.cars[i]) || pits.visits[i]) continue;
                const auto gap=(race.progress(i)-race.progress(car))*pace/race.length();
                if (!(gap>0. && gap<4.)) continue;
                const auto edge=(.012+.085*fastestWear(race.vehicle(i)))*pace;
                const auto gain=edge-gap-early.traffic-early.queue+error*.6;
                if (gain>.1+(100-integer(person,"risk"))*.006)
                    return Move{"UNDERCUT","Fresh tyres could clear "+surname(names[i])+", "+seconds(gap,2)+" ahead.",lap,gain};
            }
            for (std::size_t i=0;i<6;++i) {
                const auto& visits=pits.history[i];
                if (i/2==car/2 || !racing(race.cars[i]) || visits.empty() || visits.back().stop.lap!=lap-1) continue;
                const auto gap=(race.progress(car)-race.progress(i))*pace/race.length();
                const auto margin=gap-early.loss;
                const auto threat=(.018+.095*fastestWear(vehicle))*pace;
                if (margin>0. && margin<threat && early.queue==0.)
                    return Move{"COVER",surname(names[i])+" has stopped. Protect a "+seconds(margin,2)+" margin.",lap,threat};
            }
        }
        if (planned==lap && lap<latest) {
            const auto later=project(stopAt(lap+1,compound));
            const auto gain=projected.traffic-later.traffic-later.queue-fastestWear(vehicle)*.7;
            if (gain>.45) return Move{"OVERCUT","Delay one lap to avoid traffic at pit exit.",lap+1,gain};
        }
        return {};
    }

public:
    ForecastDesk(const Race& current,const PitLane& lane,const Allocation& supply,const Json& staff,
                 const std::array<std::string,6>& drivers,std::size_t i,int level) :
        race(current),pits(lane),stock(supply),person(staff),names(drivers),car(i),vehicle(race.vehicle(car)),
        forecast(race.environment()->forecast()),rows(pits.plans[car]),crew(pits.crew[car/2]),horizonLaps(horizon.at(static_cast<std::size_t>(level))),
        lap(nextLap(race,pits,car)),laps(race.lapCount()),planned(rows.empty() ? laps : rows.front().lap),end(rows.size()>1 ? rows[1].lap : laps),
        distance(lap-toLine(race,lap,car)),pace(clock(race,forecast,car)),water(race.environment()->water),rate(std::max(.01,burn(race,car))),
        fuel(vehicle.engine.state.fuel/rate),refuel(vehicle.engine.spec.rules.refuelling),fitted(vehicle.wheels.setup.tyres.compound) {
        const auto stress=1.+((water>.12)+(planned<=lap+1))*(100-integer(person,"composure"))/130.;
        const auto precision=(.65*integer(person,"tactics")+.35*integer(person,"experience"))/100.;
        RandomStream random((std::uint64_t(race.settings().seed)<<12)+(car<<8)+static_cast<unsigned>(lap));
        error=random.uniform(-1.,1.)*resolution.at(static_cast<std::size_t>(level))*(1.-precision)*stress;
        drift=random.uniform(-1.,1.)*(100-integer(person,"weather"))*.013*stress;
        life=std::max(0.,remainingLife(vehicle,water,race.pack()->driver(car).runPace)*
            (1.+random.uniform(-1.,1.)*(100-integer(person,"tyres"))*.002*stress));
        const auto skill=.4*precision*100+.25*integer(person,"tyres")+.2*integer(person,"weather")+.15*integer(person,"adaptability");
        confidence=roundEven(std::clamp(32.+skill*.65+level*4.-16.*(stress-1.),10.,98.));
    }

    StrategyAdvice advise() const {
        const auto span=end-lap;
        const auto limit=std::min(life,refuel ? fuel : static_cast<double>(laps));
        const auto latest=std::min(end-1,std::max(lap,static_cast<int>(std::floor(distance+limit-.06))));
        const auto base=rows.empty() ? PitStop{lap,fitted,0,vehicle.wheels.setup.tyres.coldPressure} : rows.front();
        const auto previous=project(base);
        auto projection=previous;
        auto when=planned;
        auto compound=base.compound;
        double gain=0.;
        std::string call="ON PLAN", reason="Fuel and tyre life cover the next stint.";
        const auto save=fuel+distance<(refuel ? lap : laps)+.02;
        const auto flat=race.live()->entries[car].health.puncture>=0 || tyreWarning(vehicle,true);
        const auto wet=wetAt(lap,planned==lap ? previous.loss : entryTime+exitTime+serviceTime(true,0.));
        if (save && (vehicle.engine.setup().fuelMap!=0 || race.pack()->driver(car).runPace!=0)) {
            call="SAVE FUEL";
            reason=refuel ? "Use lean mixture and save pace to reach the line." : "Use lean mixture and save pace to reach the flag.";
        } else if (lap>=laps) {
            call="STAY OUT";
            reason="Final lap. No more stops before the flag.";
        } else if (flat) {
            call="BOX NOW";
            reason="Tyre damage. Change the set at the next crossing.";
            when=lap;
            compound=wet ? Tyre::wet : slick(span);
        } else if (wet!=(fitted==Tyre::wet) && (span>1 || planned==lap)) {
            call=wet ? "WET TYRES" : "SLICKS";
            reason=wet ? "Rain is moving in. Fit wets before the next stint." : "Drying line. Switch to slicks before the wets overheat.";
            when=lap;
            compound=wet ? Tyre::wet : slick(span);
            gain=pace*std::min(span,horizonLaps+1)*(wet ? .18 : .12);
            if (rows.empty()) {
                gain-=previous.loss;
                if (gain<0. && !(wet && water>.42) && latest!=lap) {
                    call="STAY OUT";
                    reason="The crossover is too late to recover a pit stop.";
                    when=planned;
                }
            }
        } else if (refuel && fuel+distance<planned-.03) {
            when=std::max(lap,std::min(latest,planned-1));
            call=when==lap ? "BOX NOW" : "BOX EARLY";
            reason="The tank will run short. Bring the fuel stop forward.";
            if (rows.empty()) compound.reset();
        } else if (life+distance<planned-.2 && span>1) {
            when=std::max(lap,std::min(latest,planned-1));
            call=when==lap ? "BOX NOW" : "BOX EARLY";
            reason="The hardest-working strip will wear out before the planned stop.";
            compound=wetAt(when) ? Tyre::wet : slick(end-when);
        } else if (planned<laps) {
            if (wetAt(planned) && compound!=Tyre::wet && planned<=lap+horizonLaps-1) {
                call="WET TYRES";
                compound=Tyre::wet;
                reason="Rain is due around the stop. Use the existing window for wets.";
            } else if (previous.queue>.8 && planned<latest && base.repairs.none()) {
                call="EXTEND";
                when=planned+1;
                reason="Car "+roundTag(7+static_cast<int>(car^1)).substr(1)+" needs the box. Avoid a "+seconds(previous.queue,1)+" queue.";
                gain=previous.queue-.4*fastestWear(vehicle);
            } else if (base.repairs.none() && compound && compound!=Tyre::wet) {
                if (const auto move=attack(previous,*compound,latest)) {
                    call=move->call;
                    reason=move->reason;
                    when=move->lap;
                    gain=move->gain;
                }
            }
            if (call=="ON PLAN" && stopAt(planned,compound).fuel>base.fuel) {
                call="MORE FUEL";
                reason="Increase the fuel target to cover the following stint.";
            }
        } else if (fitted!=Tyre::wet && !wet) {
            for (int n=1;n<std::min(horizonLaps,laps-lap);++n) if (wetAt(lap+n)) {
                reason="Rain near lap "+std::to_string(lap+n)+". Keep a set of wets ready.";
                break;
            }
        }
        auto emergency=call=="BOX NOW" || call=="BOX EARLY" || call=="EXTEND" || call=="UNDERCUT" || call=="OVERCUT" || call=="COVER";
        if (when<laps && emergency) {
            if (when==lap ? wet : wetAt(when)) compound=Tyre::wet;
            else if (compound==Tyre::wet && fitted!=Tyre::wet) compound=slick(end-when);
        }
        bool actionable=emergency || call=="WET TYRES" || call=="SLICKS" || call=="SAVE FUEL" || call=="MORE FUEL";
        bool insert=false;
        std::optional<PitStop> stop;
        if (actionable && call!="SAVE FUEL") {
            auto candidate=stopAt(when,compound);
            const auto carry=fuel-(when-distance);
            if (refuel && when<planned && !rows.empty() && rows.size()<4 && compound && std::max(carry,candidate.fuel/rate)+.05<end-when) {
                const auto length=planned-when;
                const auto& engine=vehicle.engine;
                const auto turbo=engine.spec.turbo ? engine.spec.turbo->boost : 0.;
                const auto target=fuelLoad(length,turbo,engine.setup().fuelMap,fuelCalibration(engine.setup()));
                candidate=PitStop{when,compound,carry>=length+.6 ? 0 : target,base.pressure};
                insert=true;
            }
            if (!rows.empty() && candidate.save()==base.save()) {
                call="ON PLAN";
                reason="The booked stop already covers this call.";
                gain=0.;
                actionable=false;
            } else {
                projection=project(candidate);
                if (!insert && base.set>=0 && compound!=base.compound) {
                    reason="Change the reserved set in Pit Plan before switching compounds.";
                    actionable=false;
                } else if (when>=laps || (pits.mapped() && when==race.cars[car].lap && pits.eta(race,car)<=0.)) {
                    reason="The car has passed this stop window.";
                    actionable=false;
                } else {
                    try {
                        resolveSets(stock,car,revised(rows,candidate,insert),laps,true);
                        stop=candidate;
                        if (insert) reason="Add a tyre stop. Keep the lap "+std::to_string(planned)+" booking for fuel and service.";
                    } catch (const std::invalid_argument&) {
                        reason="No free set for this change. Review the Tyre Store.";
                        actionable=false;
                    }
                }
            }
            if (stop && refuel && std::max(carry,stop->fuel/rate)+.05<(insert ? planned : end)-when) {
                stop.reset();
                actionable=false;
                reason="This change needs another fuel stop. Revise the full Pit Plan.";
            }
        }
        if (when==laps) compound.reset();
        const auto early=std::max(lap,std::min(when,latest)-1);
        const auto button=!actionable ? "" : call=="SAVE FUEL" ? call : "BOX LAP "+roundTag(when).substr(1);
        return {std::move(call),std::move(reason),button,when,planned,early,std::max(early,latest),projection.place,confidence,
            fuel,life,projection.loss,projection.queue,projection.gap,gain,compound,actionable,insert && actionable,std::move(stop)};
    }
};

} // namespace

StrategistSession::StrategistSession(const career::SessionSpec& session) {
    enabled_=session.kind==career::SessionKind::Championship;
    level_=(session.year>=1976)+(session.year>=1986)+(session.year>=1994);
    const auto& assigned=optional(optional(session.setup,"office"),"strategist");
    for (int team=0;team<3;++team) people_.at(static_cast<std::size_t>(team))=team==0 && !assigned.is_null() ? assigned : initialStrategist(session.seed,team);
    for (std::size_t i=0;i<6;++i) names_[i]=session.grid[i].name;
}

std::optional<StrategyAdvice> StrategistSession::advice(const Race& race,const PitLane& pits,const Allocation& stock,std::size_t car) const {
    if (!enabled_ || race.cars.size()!=6 || !race.live() || !race.environment() || !race.pack() || car>=6 ||
        !racing(race.cars[car]) || pits.visits[car] || std::ranges::any_of(race.cars,&Car::finished) || nextLap(race,pits,car)>race.lapCount()) return {};
    return ForecastDesk(race,pits,stock,staff(car),names_,car,level_).advise();
}

void StrategistSession::commit(Race& race,PitLane& pits,const Allocation& stock,std::size_t car,const StrategyAdvice& order,const SaveFuel& saveFuel) {
    if (order.call=="SAVE FUEL") {
        if (saveFuel) saveFuel(car);
    } else if (order.stop) {
        auto rows=revised(pits.plans[car],*order.stop,order.insert);
        if (car<2) pits.schedule(race,stock,car,std::move(rows));
        else pits.plans[car]=std::move(rows);
    }
    if (car<2) {
        calls_[car].clear();
        race.live()->event(race,car,LiveEvent::Kind::radio,"Strategy   "+order.call);
    }
}

bool StrategistSession::accept(Race& race,PitLane& pits,const Allocation& stock,std::size_t car,const SaveFuel& saveFuel) {
    if (car>=2) return false;
    const auto order=advice(race,pits,stock,car);
    if (!order || !order->actionable || (order->call=="SAVE FUEL" && !saveFuel)) return false;
    commit(race,pits,stock,car,*order,saveFuel);
    return true;
}

void StrategistSession::review(Race& race,PitLane& pits,const Allocation& stock,const SaveFuel& saveFuel) {
    if (!enabled_ || race.cars.size()!=6 || !race.live() || !race.environment() || !race.pack()) return;
    for (std::size_t i=0;i<6;++i) {
        if (!racing(race.cars[i]) || pits.visits[i]) {
            if (i<2) calls_[i].clear();
            continue;
        }
        const auto adaptability=integer(staff(i),"adaptability");
        const auto target=nextLap(race,pits,i);
        if (pits.automated(i)) {
            const auto threshold=.18+.43*adaptability/100.+.05*level_;
            if (acted_[i]==target || toLine(race,target,i)>threshold) continue;
            acted_[i]=target;
            if (const auto order=advice(race,pits,stock,i)) {
                history_.push_back({race.elapsed,race.environment()->water,i,target,*order});
                if (order->actionable && (order->call!="SAVE FUEL" || saveFuel))
                    commit(race,pits,stock,i,*order,saveFuel);
            }
        } else {
            const auto interval=reviews.at(static_cast<std::size_t>(level_))+(100-adaptability)/30;
            if (race.ticks()!=240 && race.ticks()%static_cast<unsigned>(interval*120)) continue;
            const auto order=advice(race,pits,stock,i);
            const auto cue=order && order->actionable ? order->call : "";
            if (!cue.empty() && calls_[i]!=cue) race.live()->event(race,i,LiveEvent::Kind::radio,"Suggest "+cue);
            calls_[i]=cue;
        }
    }
}

} // namespace df::office
