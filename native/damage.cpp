#include "damage.hpp"
#include "random_stream.hpp"
#include <algorithm>
#include <cmath>

namespace df {
namespace {
using W=Work;
using O=ComponentFault::Origin;
using S=PowertrainService;
constexpr std::array<std::string_view,Health::components> failure{
    "Engine failure","Clutch failure","Brake failure","Front suspension","Rear suspension",
    "Gearbox failure","Driveshaft failure","Differential failure","","","Oil pump failure","",""
};
constexpr std::array<std::string_view,3> origins{"Batch","Design","Part"};
constexpr std::array corners{"FL","FR","RL","RR"};
double cap(double n){return std::clamp(n,0.,1.);}
std::string name(W w){ return std::string(workNames.at(unsigned(w))); }
std::string causeOf(const Strike& h)
{
    const char* side=h.side<0 ? "Left" : h.side>0 ? "Right" : "Centre";
    const char* end=h.end==HitEnd::front ? " front" : h.end==HitEnd::rear ? " rear" : " side";
    return std::string(side)+end+" impact";
}
int jobIndex(Work w) { return int(w)-int(W::pistons); }
void cut(Health& health,int corner,double limit)
{
    auto& life=health.slow.at(corner);
    if (health.puncture!=corner && (life<=0 || limit<life)) life=limit;
}
} // namespace

int repairTime(Repairs jobs)
{
    if (jobs[unsigned(W::engine)]) {
        for (unsigned i=unsigned(W::pistons);i<=unsigned(W::electrics);++i)
            if (jobs[i]) throw std::invalid_argument("Engine replacement already includes these components.");
    }
    if (jobs[unsigned(W::hydraulicFluid)] && (jobs[unsigned(W::hydraulicLines)] || jobs[unsigned(W::hydraulicPump)]))
        throw std::invalid_argument("Hydraulic component service includes fluid.");
    int time=0;
    for (unsigned i=0;i<jobs.size();++i) if (jobs[i]) time+=workTime[i];
    return time;
}

W ComponentFault::engineJob() const
{
    return origin==O::batch ? W::valves : origin==O::design ? W::headGasket : W::rods;
}

void Health::defects(std::span<Health> entries,unsigned seed,Reliability mode,unsigned batchId,unsigned risk)
{
    if (entries.size()!=6 || risk>100) throw std::invalid_argument("Invalid championship production batch.");
    for (auto& item:entries) item.fault.reset();
    if (mode==Reliability::off) return;
    if (mode==Reliability::trial) {
        entries[0].fault=ComponentFault{W::engine,O::batch,.54};
        entries[1].fault=ComponentFault{W::engine,O::batch,1.47};
        return;
    }
    RandomStream rng(seed^0x196706);
    for (int t=0;t<6;t+=2) {
        const auto shared=rng.unit();
        if (shared<.16) {
            const auto part=W(rng.below(5));
            const auto origin=shared<.05 ? O::design : O::batch;
            const auto limit=rng.uniform(1.6,8.2);
            for (int i=t;i<t+2;++i) entries[i].fault=ComponentFault{part,origin,limit*rng.uniform(.82,1.23)};
        } else for (int i=t;i<t+2;++i) if (rng.unit()<.20)
            entries[i].fault=ComponentFault{W(rng.below(5)),O::part,rng.uniform(1.6,10.)};
    }
    if (!risk) return;
    RandomStream batch(batchId^0x196725);
    if (batch.below(100)>=risk) return;
    const auto part=W(batch.below(5));
    const auto limit=batch.uniform(.9,2.4);
    std::array factors{batch.uniform(.80,.99),batch.uniform(1.06,1.30)};
    batch.shuffle(factors);
    for (int i=0;i<2;++i) entries[i].fault=ComponentFault{part,O::batch,limit*factors[i]};
}

bool Health::urgent() const
{
    return puncture>=0 || detached.any() || std::ranges::max(damage)>=.61;
}

void Health::apply(VehicleStep& step,bool exhibition) const
{
    const double engine=std::max(0.,damage[0]-.16-defectShare);
    step.power.driveFactor*=(1-.52*engine)*(1-.45*std::max(0.,damage[1]-.16));
    if (!exhibition) step.contact.brakeFactor*=1-.48*std::max(0.,damage[2]-.16);
    step.contact.axleGrip[0]*=(1-.32*std::max(0.,damage[3]-.16))*(detached[3] ? .91 : 1.);
    step.contact.axleGrip[1]*=(1-.34*std::max(0.,damage[4]-.16))*(detached[4] ? .88 : 1.);
    const double share=exhibition ? .65 : 1.;
    step.frontWing*=1-share*damage[11];
    step.rearWing*=1-share*damage[12];
    if (puncture>=0) step.contact.corner.at(puncture).punctured=true;
    if (lost) step.contact.corner.at(lost->corner).missing=true;
}

void Health::updatePace()
{
    const auto value=[&](int i){ return std::max(0.,damage[i]-.16-(i==0 ? defectShare : 0)); };
    pace=std::min({1-.23*std::max(value(3),value(4)),1-.24*value(2),1-.12*std::max(value(0),value(1)),
                  puncture>=0 ? .67 : 1.,detached.any() ? .80 : 1.,1-.14*std::max(damage[11],damage[12])});
}

void Health::flat(Vehicle& car,int corner)
{
    if (puncture>=0) return;
    car.wheels.puncture(corner);
    slow.at(corner)=0;
    puncture=corner;
    flatDistance=0;
    messages.emplace_back(std::string(corners.at(corner))+" puncture, box now");
    updatePace();
}

void Health::collect(Vehicle& vehicle,const DebrisContact& contact,bool exhibition)
{
    if (!exhibition) {
        if (!contact.part) {
            const auto k=contact.corner<2 ? 3 : 4;
            damage[k]=cap(damage[k]+std::min(.68,.015*contact.speed));
            cause[k]="Hit a loose wheel";
            messages.push_back(cause[k]);
        } else {
            auto& block=vehicle.engine.state.cooling.blockage;
            block=cap(block+(contact.part==Part::shard ? .07 : .19));
            cause[8]="Debris in inlet";
            if (!contact.punctures()) cut(*this,contact.corner,.11);
        }
    }
    if (contact.punctures()) flat(vehicle,contact.corner);
    updatePace();
}

bool Health::strike(const Circuit& track,MovingBody moving,Vehicle& vehicle,const Strike& hit,double now,
                    Hazards& surface,bool exhibition,Reliability mode)
{
    if (hit.speed<2.2 || now==lastImpact || (now-lastImpact<.4 && hit.speed<10)) return false;
    lastImpact=now;
    const double severity=hit.severity();
    const bool front=hit.end==HitEnd::front,side=hit.end==HitEnd::side;
    const std::string causeText=causeOf(hit);
    auto& machine=vehicle.engine.state;
    auto& oil=machine.oil;
    auto& core=machine.cooling;
    const bool electronics=vehicle.engine.setup().systems.value_or(!vehicle.engine.spec.standalone);
    double factor=transfer;
    if (!exhibition) {
        if (auto& flex=vehicle.flex) {
            factor*=std::min(1.35,flex->shell.stiffness()/flex->stiffness());
            flex->strike(front ? 0 : side ? 1 : 2,severity);
        }
        const auto damagePart=[&](unsigned n,double scale) {
            damage[n]=cap(damage[n]+severity*scale);
            cause[n]=causeText;
        };
        if (side) { damagePart(3,.60*factor);damagePart(4,.69*factor);damagePart(1,.32); }
        else if (front) { damagePart(3,factor);damagePart(2,.51); }
        else { damagePart(4,.95*factor);damagePart(0,.80);damagePart(1,.42); }
        if (mode!=Reliability::off && (front || side) && hit.side)
            vehicle.rack.strike(hit.side<0,severity*(front ? 1. : .45));
        if (electronics && hit.speed>=8) {
            if (mode!=Reliability::off) vehicle.engine.hydraulicImpact(HydraulicImpact(hit.end),severity);
            if (!front) {
                auto& electric=machine.electrical;
                if (side) electric.wiring=cap(electric.wiring+1.15*severity);
                else electric.belt=cap(electric.belt+1.35*severity);
                oil.leak=cap(oil.leak+severity*(side ? .55 : .85));
                damage[9]=std::max(oil.leak,1-oil.litres/vehicle.engine.setup().oil.capacity);
                cause[9]="Oil line leak";
                if (!side) {
                    damage[10]=oil.pumpWear=cap(oil.pumpWear+.46*severity);
                    cause[10]="Rear impact";
                }
            }
        }
        if (hit.speed>=5) {
            if (electronics && front) {
                core.damage=cap(core.damage+severity*.83);
                damage[8]=std::max(core.damage,damage[8]);
                cause[8]=core.damage>.35 ? "Coolant leak" : "Bent fins";
            }
            const int main=front ? 3 : 4;
            latent[main]=std::max(latent[main],.18*severity*factor);
        }
    }
    std::array<Part,3> pieces{};
    int count=0;
    const auto detach=[&](int k,Part piece) {
        if (detached[k]) return;
        detached[k]=true;
        cause[k]=causeText;
        pieces[count++]=piece;
        messages.push_back("Lost "+std::string(partNames[unsigned(piece)])+" on track");
    };
    if (hit.speed>=15) {
        const int k=3+hit.axle;
        damage[k]=std::max(.60,damage[k]);
        detach(k,hit.axle==0 ? Part::front : Part::rear);
    }
    const auto& wing=vehicle.setup.wing;
    for (int axle=0;axle<2;++axle) {
        if (!exhibition && (mode==Reliability::off || !(axle ? wing.rear : wing.front))) continue;
        const int k=11+axle;
        if ((!side && axle!=hit.axle) || damage[k]>=1) continue;
        damage[k]=cap(damage[k]+severity*(side ? .42 : 1.25));
        cause[k]=causeText;
        if (damage[k]>=1) detach(k,axle ? Part::rearWing : Part::frontWing);
    }
    surface.scatter(track,moving.body,moving.driver,now,hit,std::span{pieces}.first(count));
    const bool wet=vehicle.wheels.setup.tyres.compound==TyreCompound::wet;
    if (!lost) lost=WheelLoss::crash(moving.body,hit,now,wet);
    if (!exhibition && !lost && hit.side) {
        const int wheel=(front || side ? 0 : 2)+int(hit.side>0);
        const double load=std::hypot(hit.speed,.24*hit.slide);
        const double limit=side ? 8.5 : 12.5;
        if (load>=limit) flat(vehicle,wheel);
        else if (load>=.58*limit) cut(*this,wheel,.36*(1-load/limit)+.065);
    }
    updatePace();
    return true;
}

void Health::wear(const Circuit& track,const Car& car,Vehicle& vehicle,int paceIndex,double length)
{
    const double distance=car.speed*.1/length;
    const auto& setup=vehicle.engine.setup();
    const auto& spec=vehicle.engine.spec;
    const auto& wheel=vehicle.wheels.state;
    auto& machine=vehicle.engine.state;
    auto& assembly=machine.clutch;
    auto& core=machine.cooling;
    auto& oil=machine.oil;
    const auto square=[](double n){ return n*n; };
    const double load=std::array{.64,1.,1.44}.at(paceIndex)*vehicle.setup.wearFactor;
    const double work=distance*load;
    const double revs=std::max(0.,(machine.rpm-9000)/1500);
    const double heat=std::max({0.,(core.coolant-96)/12,(core.oil-115)/18});
    const bool off=track.surfaceAt(car.x,car.y,car.z)!=DrivingSurface::road;
    if (off) core.blockage=cap(core.blockage+distance*(.33+std::ranges::max(car.pickup)));
    damage[8]=std::max({core.damage,core.blockage,1-core.level});
    if (core.blockage>core.damage && core.blockage>=.1) cause[8]="Blocked inlet";
    const double braking=car.brake,rough=1+6*track.bumpAt(car.x,car.y)+(off ? .7 : 0.);
    const bool shifted=lastGear!=car.gear;
    lastGear=car.gear;
    damage[9]=std::max(oil.leak,1-oil.litres/setup.oil.capacity);
    damage[10]=oil.pumpWear;
    if (oil.leak>0 && cause[9].empty()) cause[9]="Oil line leak";
    const double fatigue=spec.turbo ? spec.turboFatigue : 1.;
    const double boost=spec.turbo ? machine.turbo.stress : 0.;
    const double engineLoad=work*std::array{.50,1.,1.65,3.}.at(setup.engineMode)*spec.supplierWear;
    damage[0]+=engineLoad*(.0065+.015*square(heat)+.013*square(revs)+.04*square(oil.bearingWear))*fatigue;
    damage[1]+=(work*(.003+.009*car.slip)+.00025*shifted*load)*fatigue;
    damage[1]=std::max(damage[1],assembly.wear);
    if (vehicle.flex) {
        const double strain=std::min(1.,std::abs(vehicle.flex->twist()))+vehicle.flex->distress();
        damage[3]+=work*rough*strain*.016;
        damage[4]+=work*rough*strain*.012;
    }
    machine.gearWear=cap(machine.gearWear+work*buildStress[0]*.045);
    damage[3]+=work*rough*buildStress[1]*.025;
    damage[4]+=work*rough*buildStress[1]*.025;
    damage[2]+=work*buildStress[2]*(.012+.08*braking);
    damage[5]=std::max(machine.gearWear,assembly.lost ? .66 : 0.);
    damage[6]=assembly.shaft;
    damage[7]=assembly.differential;
    damage[0]+=engineLoad*.010*boost*(1+.35*boost+.5*heat);
    damage[1]+=boost*(work*.0015+.00010*shifted*load);
    damage[2]+=work*(.001+.008*braking);
    for (const auto& brake:wheel.brakes)
        damage[2]=std::max({damage[2],brake.padWear,brake.discWear,brake.crack});
    damage[3]+=work*rough*(.002+.003*std::abs(wheel.lateralG));
    damage[4]+=work*rough*(.002+.004*std::abs(wheel.longitudinalG));
    if (puncture>=0) flatDistance+=distance;
    else for (int k=0;k<4;++k) if (slow[k]>0) {
        slow[k]=std::max(0.,slow[k]-distance*(.86+.12*std::abs(wheel.lateralG)+.16*rough));
        if (slow[k]==0) { flat(vehicle,k);break; }
    }
    for (unsigned k=0;k<components;++k) damage[k]+=work*latent[k];
    if (fault) {
        auto& f=*fault;
        const unsigned k=unsigned(f.component);
        double effort=work;
        if (k==0) effort=engineLoad*(1+.48*heat+.35*revs+.28*boost)*fatigue;
        else if (k==1) effort*=(1+.18*boost)*fatigue;
        else if (k==2) effort*=.85+braking;
        else if (k<=4) effort*=rough;
        const bool newLoad=f.stress<f.threshold || !f.diagnosed;
        f.stress+=effort;
        if (f.stress>=f.threshold) {
            if (newLoad) {
                if (k==0) {
                    auto& internals=machine.life.wear.at(jobIndex(f.engineJob()));
                    internals=cap(internals+.34);
                    defectShare+=std::max(0.,.34-damage[k]);
                    warning[0]=std::max(1u,warning[0]);
                    messages.push_back(name(f.engineJob())+" defect, inspect engine");
                }
                damage[k]=std::max(.34,damage[k]);
                cause[k]=std::string(origins[unsigned(f.origin)])+" fault";
                f.diagnosed=true;
            }
            if (k==0) {
                auto& internals=machine.life.wear.at(jobIndex(f.engineJob()));
                const double before=internals;
                internals=cap(internals+effort*.28);
                if (before<.65 && internals>=.65) messages.push_back(name(f.engineJob())+" critical, box now");
            } else damage[k]+=effort*.28;
        }
    }
    assembly.wear=cap(damage[1]);
    machine.life.block=std::max(0.,damage[0]-defectShare);
    updatePace();
}

std::string Health::check(Vehicle& vehicle,const Car& car,std::size_t i,double now,Hazards& surface,Reliability mode)
{
    auto& state=vehicle.engine.state;
    auto& oil=state.oil;
    if (state.cooling.damage>=.50 && state.cooling.level>.02 && now-lastCoolant>=4) {
        if (lastCoolant<0) messages.emplace_back("Coolant leak on track");
        lastCoolant=now;
        surface.spill(i,{car.x+.6*std::cos(car.heading),car.y+.6*std::sin(car.heading)},now,Part::coolant);
    }
    if (vehicle.flex && mode!=Reliability::off && vehicle.flex->remaining()<200) return "Chassis failure";
    if (vehicle.wheels.state.brakeFailed) damage[2]=1;
    if (damage[3]>=1) {damage[3]=1;return std::string(failure[3]);}
    if (vehicle.rack.failed()) return "Steering failure";
    if (state.failure!=PowertrainFault::none) {
        const auto reason=std::string(faultName(state.failure));
        for (unsigned k=0;k<components;++k) if (!reason.empty() && failure[k]==reason) damage[k]=1;
        return reason;
    }
    if (state.gearWear>=1) {damage[5]=1;return "Gearbox failure";}
    if (state.clutch.lost) {
        const std::string lostGear="Gear "+std::to_string(state.clutch.lost)+" lost";
        if (cause[5]!=lostGear) messages.emplace_back(lostGear+", skipping ratio");
        cause[5]=lostGear;
    }
    if (damage[0]>=.67 && warning[0]<2 && !oil.leak) {
        oil.leak=.42;
        cause[9]="Engine seal";
        damage[9]=std::max(oil.leak,1-oil.litres/vehicle.engine.setup().oil.capacity);
    }
    for (unsigned k=0;k<components;++k) {
        damage[k]=cap(damage[k]);
        if (damage[k]>=1 && !failure[k].empty()) return std::string(failure[k]);
        const unsigned level=damage[k]>=(k ? .65 : .67) ? 2 : damage[k]>=.30 ? 1 : 0;
        if (level<=warning[k]) continue;
        warning[k]=level;
        if (k==9 || (k==5 && state.clutch.lost)) continue;
        if (k>=11) messages.emplace_back(name(W(k))+(damage[k]>=1 ? " missing, box now" : " damaged, check pit plan"));
        else messages.emplace_back(name(W(k))+(level==2 ? " critical, box now" : " wear, inspect"));
    }
    if (flatDistance>1.35) return "Tyre failure";
    if ((cause[9]=="Oil line leak" || cause[9]=="Engine seal") && now-lastOil>=4) {
        if (lastOil<0) messages.emplace_back("Oil leak on track");
        lastOil=now;
        surface.spill(i,{car.x,car.y},now,Part::oil);
    }
    return {};
}

void Health::service(Vehicle& car,Repairs work,bool newTyres,int lap,double ambient)
{
    (void)repairTime(work);
    if (newTyres) {
        puncture=-1;
        flatDistance=0;
        slow={};
    }
    if (work.none()) {updatePace();return;}
    using Option=std::optional<S>;
    static constexpr std::array<Option,unsigned(W::count)> service{
        S::engine,S::clutch,std::nullopt,std::nullopt,std::nullopt,S::gearbox,S::driveshaft,
        S::differential,S::cooling,S::oil,S::oilPump,std::nullopt,std::nullopt,S::pistons,
        S::rings,S::rods,S::crankshaft,S::valves,S::headGasket,S::bearings,S::plugs,
        S::ignition,S::fuelPump,S::battery,S::alternator,S::hydraulicFluid,S::hydraulicLines,
        S::hydraulicPump,std::nullopt,std::nullopt
    };
    const auto has=[&](W w){return work[unsigned(w)];};
    if (has(W::engine)) {
        defectShare=0;
        if (cause[9]=="Engine seal") {
            car.engine.state.oil.leak=0;
            cause[9].clear();
            damage[9]=cap(1-car.engine.state.oil.litres/car.engine.setup().oil.capacity);
        }
    } else if (fault && fault->diagnosed && fault->component==W::engine && has(fault->engineJob())) {
        damage[0]=std::max(0.,damage[0]-defectShare);
        defectShare=0;warning[0]=0;
        if (cause[0]==std::string(origins[unsigned(fault->origin)])+" fault") cause[0].clear();
        if (fault->origin==O::design) fault->stress=0;
        else fault.reset();
    }
    if (has(W::brakes)) car.wheels.replaceBrakes(ambient);
    if (has(W::radiator)) lastCoolant=-10;
    if (has(W::oil) || has(W::engine)) lastOil=-10;
    car.rack.service(has(W::rack),has(W::servo));
    for (unsigned i=0;i<work.size();++i) if (work[i]) {
        if (service[i]) car.engine.service(*service[i],ambient);
        if (i>=components) continue;
        damage[i]=latent[i]=0;
        warning[i]=0;
        detached[i]=false;
        cause[i].clear();
        if (fault && i==unsigned(fault->component)) {
            if (fault->origin==O::design) fault->stress=0;
            else fault.reset();
        }
    }
    repairs.emplace_back(lap,work);
    updatePace();
}
} // namespace df
