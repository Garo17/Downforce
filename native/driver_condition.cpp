#include "driver_condition.hpp"
#include "weather.hpp"
#include "random_stream.hpp"
#include <algorithm>
#include <cmath>

namespace df {
namespace {
double unit(double n) {return std::clamp(n,0.,1.);}
constexpr std::array capacities{.4,.8,1.2};
void require(bool valid) {if (!valid) throw std::invalid_argument("Invalid driver condition.");}
}
DriverCondition::DriverCondition(std::string driver,int season):name(std::move(driver)),year(season) {
    RandomStream rng("GP1 fitness "+name);
    double training=.10*unit((year-1967)/32.);
    auto draw=[&]() {return rng.uniform(.40,.88)+training;};
    profile={draw(),draw(),draw(),draw(),draw(),draw()};focus();
}
double DriverCondition::bottle() const {return std::max(0.,capacities.at(size)-swallowed);}
double DriverCondition::drink() {
    if (bottle()<=1e-6 || cooldown>0 || absorbing>=.1) return 0;
    double amount=std::min(.10,bottle());
    swallowed=std::min(capacities[size],swallowed+amount);absorbing+=amount;cooldown=25;
    return amount;
}
std::string DriverCondition::fault() const {
    if (core>=38.8) return "Heat stress";
    if (1-deficit/1.6<=.62) return "Dehydration";
    auto worst=std::max({arms,legs,neck});
    if (worst>=.62) return worst==arms ? "Heavy arms" : worst==legs ? "Heavy legs" : "Neck strain";
    return fatigue>=.55 ? "Fatigue" : "";
}
void DriverCondition::focus() {
    double load=.62*fatigue+.38*std::max({arms,legs,neck});
    double heat=std::max(0.,core-38)*(.25-.10*profile.heat);
    impairment=unit((load+heat+.55*deficit/1.6-.29)*(1.53-.47*profile.concentration));
}
void DriverCondition::advance(const Race& race,std::size_t i,int setting,bool inPit,bool parade) {
    constexpr double dt=.1;
    const auto& car=race.cars.at(i);auto& v=race.vehicle(i);
    const auto& weather=*race.environment();
    ++tick;pace=setting;
    auto& w=v.wheels.state;
    lateral=inPit ? 0 : std::min(6.,std::abs(w.lateralG));
    braking=inPit ? 0 : std::clamp(-w.longitudinalG,0.,6.);
    auto effort=inPit ? 0. : std::abs(v.rack.effort),pedal=inPit ? 0. : v.engine.state.hydraulics.pedal;
    double exertion=inPit ? 0 : parade ? .48 : std::array{.74,1.,1.24}.at(pace);
    double leverage=1.35-.55*profile.strength;
    double arm=std::min(1.6,std::pow(effort/9,1.35)*leverage);
    double leg=std::min(1.6,(.66*pedal+.40*braking)*leverage);
    double head=std::min(1.6,std::hypot(lateral,braking*.65)*.56);
    strain=unit(exertion*(.28+.27*arm+.21*leg+.32*head));
    double heat=std::max(0.,v.engine.state.cooling.coolant-62)*.20;
    double sun=weather.lightAt(car.x,car.y);
    double target=weather.ambient+6+heat+(v.engine.spec.turbo ? 3 : 0)+9*sun-5*weather.rain-
                  (inPit ? 0 : std::min(8.,std::abs(car.speed)*.18));
    cockpit+=(target-cockpit)*dt/24;
    double hot=unit((cockpit-27)/21);
    double loss=dt*(.08+strain*1.72+hot*1.05)/3600;
    sweat+=loss;cooldown=std::max(0.,cooldown-dt);
    if (automatic && deficit>=.09 && absorbing<.005) drink();
    double uptake=std::min({deficit+loss,absorbing,dt*.003});
    absorbing-=uptake;deficit=std::clamp(deficit+loss-uptake,0.,1.6);
    double goal=37+strain*1.42+hot*(1.34-.62*profile.heat)+.92*deficit/1.6;
    core+=(goal-core)*dt/(inPit ? 125 : 220);
    double pulse=78+84*strain+26*exertion+9*(core-37)+10*fatigue;
    heart+=(std::min(204.,pulse)-heart)*dt/5;
    double stress=1+.25*hot+.50*deficit/1.6;
    double work=dt*stress*exertion*(1.5-.72*profile.endurance)/555;
    double rest=dt*(.65+profile.recovery)*(inPit ? .007 : !pace ? .0011 : .00036);
    arms=unit(arms+arm*work*(1-arms)-rest*arms);
    legs=unit(legs+leg*work*(1-legs)-rest*legs);
    neck=unit(neck+head*work*(1-neck)-rest*neck);
    fatigue=unit(fatigue+work*strain*(1-fatigue)-.60*rest*fatigue);
    focus();quiet=std::max(0.,quiet-dt);
}
Input DriverCondition::response(unsigned ticks,Input in) const {
    double phase=ticks*.023+8*profile.experience;
    double correction=std::sin(phase)*impairment*(.015+.034*arms);
    double pedal=1-impairment*(.065+.10*legs)*(1+std::sin(phase*.67))*.5;
    in.gas*=1-.045*impairment;
    in.brake*=pedal;
    in.steer=std::clamp(in.steer+correction,-1.,1.);
    return in;
}
DriverCondition DriverCondition::recovered() const {
    DriverCondition fresh(name,year);double f=.50-.34*profile.recovery;
    fresh.size=size;fresh.automatic=automatic;
    fresh.arms=arms*f;fresh.legs=legs*f;fresh.neck=neck*f;
    fresh.fatigue=fatigue*f;fresh.core=37+(core-37)*f;fresh.deficit=deficit*f;
    fresh.focus();
    return fresh;
}
Json DriverCondition::save() const {
    return Json::object({{"name",name},{"year",year},{"size",size},{"auto",automatic},
        {"arms",arms},{"legs",legs},{"neck",neck},{"fatigue",fatigue},{"core",core},{"deficit",deficit},
        {"heart",heart},{"cockpit",cockpit},{"lateral",lateral},{"braking",braking},{"strain",strain},
        {"sweat",sweat},{"swallowed",swallowed},{"absorbing",absorbing},{"cooldown",cooldown},
        {"pace",pace},{"tick",tick},{"warning",warning},{"quiet",quiet}});
}
DriverCondition DriverCondition::load(const Json& v,std::string_view expected,int year) {
    require(v.size()==23 && v["name"].as_string()==expected && v["year"].get<int>()==year);
    DriverCondition c(std::string(expected),year);
    c.size=v["size"].get<int>();c.automatic=v["auto"].as_bool();c.pace=v["pace"].get<int>();c.tick=v["tick"].get<int>();
    require(c.size>=0 && c.size<3 && c.pace>=0 && c.pace<3 && c.tick>=0);
    auto get=[&](std::string_view k,double high=1.,double low=0.) {
        double x=v[k].as_number();require(x>=low && x<=high);return x;
    };
    c.arms=get("arms");c.legs=get("legs");c.neck=get("neck");c.fatigue=get("fatigue");c.core=get("core",41,37);
    c.deficit=get("deficit",1.6);c.heart=get("heart",205,50);c.cockpit=get("cockpit",145,-80);
    c.lateral=get("lateral",6);c.braking=get("braking",6);c.strain=get("strain");c.sweat=get("sweat",500);
    c.swallowed=get("swallowed",capacities[c.size]);c.absorbing=get("absorbing",std::min(.2,c.swallowed));
    c.cooldown=get("cooldown",25);c.quiet=get("quiet",45);c.warning=v["warning"].as_string();
    constexpr std::array labels{"","Heat stress","Dehydration","Heavy arms","Heavy legs","Neck strain","Fatigue"};
    require(std::ranges::find(labels,c.warning)!=labels.end());c.focus();return c;
}
} // namespace df
