#include "weekend.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>

namespace df {
namespace {
constexpr double pi=std::numbers::pi;
constexpr double ramp=5;
constexpr int delay=42;

std::pair<double,double> travel(double time,double duration,double length,double cruise) {
    double edge=std::min(time,duration-time);
    if (edge>=ramp) return {cruise*(time-ramp*.5),cruise};
    double phase=edge*pi/ramp;
    double arc=cruise*.5*(edge-ramp*std::sin(phase)/pi);
    return {time<ramp?arc:length-arc,cruise*.5*(1-std::cos(phase))};
}
}
void Weekend::prepareStarts() {
    for (int slot=0;slot<6;++slot) prepareStart(slot);
}
void Weekend::prepareStart(int slot) {
    auto& r=*race_;
    const auto& a=r.cars[report_.grid[0]];
    const auto& b=r.cars[report_.grid[1]];
    double angle=(a.heading+b.heading)/2;
    const bool single=std::abs((b.y-a.y)*std::cos(angle)-(b.x-a.x)*std::sin(angle))<1.2;
    {
        int i=report_.grid[slot];
        const auto& car=r.cars[i];
        auto& e=r.vehicle(i).engine;
        auto& entry=spec_.grid[i];
        LaunchConditions grid;
        grid.driverIndex=i;grid.seed=spec_.seed;
        grid.lane=single?LaunchLane::centre:slot%2?LaunchLane::dirty:LaunchLane::clean;
        grid.water=r.environment()->waterAt(car.x,car.y);
        grid.scatter=entry.scatter;grid.aggression=entry.attack;
        grid.manual=choice_.seat==std::size_t(i);
        grid.familiarity=1+.003*std::clamp(learned_[i],0,3);
        if (i<2 && choice_.launch[i]) {
            auto setup=e.setup();
            setup.launch=*choice_.launch[i];
            if (setup.gearbox) setup.gearbox->bite=setup.launch.bite;
            e.configure(setup);
            grid.explicitPlan=true;
        }
        e.prepareLaunch(grid);
    }
}
bool Weekend::setLaunch(std::size_t seat,LaunchPlan plan) {
    if (seat>=2 || !started() || done() || countdown_<=30 || !choice_.gridSequence ||
        race_->vehicle(seat).engine.state.launch.jump) return false;
    if (plan.style<0 || plan.style>2 || plan.rpm<3000 || plan.rpm>8500 || plan.rpm%250 ||
        plan.bite<30 || plan.bite>70 || plan.bite%5) throw std::invalid_argument("Invalid grid settings.");
    auto index=std::ranges::find(report_.grid,int(seat));
    if (index==report_.grid.end()) return false;
    choice_.launch[seat]=plan;
    prepareStart(int(index-report_.grid.begin()));
    return true;
}
void Weekend::prepareFormation(int tick) {
    if (!race_ || report_.run!=Run::race)
        throw std::invalid_argument("The warm-up is only available on a race grid.");
    const auto& circuit=*venue_->course.physics->circuit;
    auto& road=venue_->plan->road;
    Warmup f;
    f.length=circuit.length;
    if (f.length<=0 || road.points.empty()) throw std::invalid_argument("Invalid warm-up route.");
    f.duration=std::max(2*ramp,f.length/19+ramp);
    f.cruise=f.length/(f.duration-ramp);
    f.travel=int(std::ceil(f.duration/tickSeconds));
    f.end=f.travel+5*delay;
    if (tick<0 || tick>f.end) throw std::invalid_argument("Invalid formation lap clock.");
    f.tick=tick;
    for (int slot=0;slot<6;++slot) {
        int i=report_.grid[slot];
        const auto& c=race_->cars[i];
        f.boxes[i]={slot,road.nearest(c.x,c.y,-1),c.x,c.y,c.z,c.heading,c.trackDistance};
    }
    warmup_=f;
    choice_.formation=true;
}
void Weekend::advanceFormation() {
    auto& w=warmup_;
    ++w.tick;
    auto& r=*race_;
    auto& env=*r.environment();
    const auto& circuit=*venue_->course.physics->circuit;
    const auto& route=venue_->plan->road.points;
    for (int i=0;i<6;++i) {
        auto& v=r.vehicle(i);auto& car=r.cars[i];auto& d=r.drivers_[i];
        auto& box=w.boxes[i];
        auto t=w.tick-delay*box.slot;
        const bool running=t>0 && t<w.travel;
        const int style=v.engine.state.launch.plan.style;
        if (running) {
            const auto [s,speed]=travel(t*tickSeconds,w.duration,w.length,w.cruise);
            double station=box.origin+s*route.size()/w.length;
            int k=int(station);
            double u=station-k;
            auto& a=route[venue_->plan->wrap(k)];auto& b=route[venue_->plan->wrap(k+1)];
            auto& origin=route[box.origin];
            double x=std::lerp(a.x,b.x,u),y=std::lerp(a.y,b.y,u);
            double tx=std::lerp(a.dx,b.dx,u),ty=std::lerp(a.dy,b.dy,u);
            double join=std::clamp(std::min(s,w.length-s)/32,0.,1.);
            join=join*join*(3-2*join);
            double phase=2*pi*s/56+box.slot*pi;
            double weave=std::array{.10,.40,.75}.at(style)*std::sin(phase)*join;
            car.x=x+(box.x-origin.x)*(1-join)-ty*weave;
            car.y=y+(box.y-origin.y)*(1-join)+tx*weave;
            double angle=std::atan2(ty,tx)+std::array{.01,.045,.084}.at(style)*std::cos(phase);
            car.heading=box.heading+std::remainder(angle-box.heading,2*pi)*join;
            car.speed=speed;
            car.steer=-weave*.032;
            car.wheelAngles[0]=car.wheelAngles[1]=car.steer;
            for (auto& spin:car.rotation) spin=std::fmod(spin+speed*tickSeconds/.33,2*pi);
            car.z=circuit.drivingHeight(car.x,car.y,car.z);
            car.pitch=std::atan2(circuit.heightAt(x+tx,y+ty)-circuit.heightAt(x-tx,y-ty),2);
            car.trackDistance=std::fmod(box.station+s,w.length);
        } else if (t==w.travel) {
            car.x=box.x;car.y=box.y;car.z=box.z;car.heading=box.heading;
            car.trackDistance=box.station;
            car.steer=car.pitch=car.speed=0;car.wheelAngles={};
        }
        double co=std::cos(car.heading),si=std::sin(car.heading);
        d.vx=co*car.speed;d.vy=si*car.speed;
        WheelInput contact;
        contact.mass=v.mass();contact.u=car.speed;contact.circuitLength=w.length;
        contact.inPitLane=!running;contact.fuel=v.engine.state.fuel;
        contact.useLocalClimate=true;contact.ambient=env.ambient;
        for (int j=0;j<4;++j) {
            double x=car.x+co*wheelLongitudinal[j]-si*wheelLateral[j];
            double y=car.y+si*wheelLongitudinal[j]+co*wheelLateral[j];
            env.sample(contact.road[j],x,y,car.pickup[j]);
        }
        v.wheels.warmTyres(contact,style);
        v.engine.parade(car.speed,car.speed*tickSeconds/w.length,env.ambient,env.rainAt(car.x,car.y),w.tick%12==0);
        car.rpm=v.engine.displayRpm();
        if (!forming()) v.wheels.primeTyres(v.engine.state.fuel,env.water);
    }
}
void Weekend::startLights(Input input) {
    auto& r=*race_;
    double time=-double(countdown_)*tickSeconds;
    for (int i=0;i<6;++i) {
        auto& v=r.vehicle(i);
        auto& e=v.engine;
        auto& s=e.state.launch;
        auto& car=r.cars[i];
        s.armed=true;
        bool manual=choice_.seat==std::size_t(i);
        if (manual && !s.jump) s.reaction=0;
        if (!manual && time>=s.reaction-1e-10) {
            r.inputs_[i]=Input{1,0,0};
            r.advance(i,time);
            car.speed=std::hypot(r.drivers_[i].vx,r.drivers_[i].vy);
            if (countdown_==1 && s.jump)
                r.live()->event(r,i,LiveEvent::Kind::penalty,"Jump start +10 s",10);
        } else {
            PowertrainInput stage;
            stage.dt=tickSeconds;stage.raceSeconds=time;
            stage.manualLaunch=manual;stage.throttle=manual?input.gas:0;
            stage.ambient=r.environment()->ambient;
            stage.suspendStint=spec_.entry.is_null();
            v.power=e.advance(stage);
            car.rpm=v.power.rpm;car.gas=v.power.throttle;car.gear=v.power.gear;
        }
    }
}
} // namespace df
