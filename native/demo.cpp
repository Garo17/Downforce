#include "gl.hpp"
#include "demo.hpp"
#include "suzuka.hpp"
#include "hud.hpp"
#include "adelaide_tv_scene.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>

namespace df::ui {
namespace {
// The G382 showcase needs its original grid and v3 driver noise for all 26 pit stops.
constexpr unsigned generation=382;

int leaderIndex(const Race& race) {
    return int(std::ranges::min_element(race.cars,{},&Car::position)-race.cars.begin());
}

void resetCamera(Demo& show) {
    const auto& race=show.simulation->race();
    const auto& cars=race.cars;
    const auto& leader=cars[leaderIndex(race)];
    const bool grid=show.countdown>0;
    const auto& car=grid?*std::ranges::max_element(cars,{},&Car::position):leader;
    const double heading=grid?std::atan2(leader.y-car.y,leader.x-car.x):car.heading;
    const double along=grid?15.:12.,side=grid?3.:4.;
    const double c=std::cos(heading),s=std::sin(heading);
    auto& p=show.camera;
    p.x=car.x-along*c-side*s;
    p.y=car.y-along*s+side*c;
    const auto& track=*race.settings().track->circuit;
    p.z=std::max(car.z,track.heightAt(p.x,p.y))+(grid?9.:5.);
    p.yaw=heading-(grid?.07:.26);
    p.pitch=grid?-.25:-.31;
}
void moveFreeCamera(Front& f,double dt) {
    const auto& keys=f.held;
    const double forward=keys['W']-keys['S'],right=keys['D']-keys['A'],up=keys['E']-keys['Q'];
    if (!forward && !right && !up) return;
    auto& p=demo(f).camera;
    const double c=std::cos(p.yaw),s=std::sin(p.yaw),flat=forward*std::cos(p.pitch);
    const double dx=flat*c-right*s,dy=flat*s+right*c,dz=up+forward*std::sin(p.pitch);
    const double step=(keys[VK_SHIFT]?100.:22.)*std::min(dt,.1)/std::max(1.,std::hypot(dx,dy,dz));
    p.x+=dx*step;
    p.y+=dy*step;
    const auto& track=*demo(f).simulation->race().settings().track->circuit;
    p.z=std::max(track.heightAt(p.x,p.y)+.35,p.z+dz*step);
}
} // namespace

void startDemo(Front& f) {
    const bool japan=f.circuit.originalSuzuka();
    f.run(japan?"Preparing Suzuka '89":"Preparing Adelaide '89",[&f,japan](std::stop_token stop)->Action {
        std::shared_ptr<research::Exhibition> sim;
        if (japan) sim=suzuka::demonstration(Course::from(f.circuit),f.ground.drivers());
        else {
            auto actor=research::Model::load(f.root/"data"/"demo_1989.npz");
            if (stop.stop_requested()) return {};
            sim=std::make_shared<research::Simulation>(std::move(actor),research::schedule(generation),
                f.ground.drivers(),research::Physics::v3,true);
        }
        if (stop.stop_requested()) return {};
        return [&f,sim=std::move(sim)] {
            auto& show=demo(f);
            show.simulation=sim;
            resetCamera(show);
            f.raceAudio.reset();
            f.held.fill(false);
            f.accumulator=0;
            f.paused=false;
            f.go("demo");
        };
    });
}

void lookFreeCamera(Front& f,double dx,double dy) {
    auto& show=demo(f);
    if (show.cameraMode!=DemoCamera::free) return;
    auto& p=show.camera;
    p.yaw=std::remainder(p.yaw+dx*.0025,2*std::numbers::pi);
    p.pitch=std::clamp(p.pitch-dy*.0025,-1.55,1.55);
}
void demoKey(Front& f,int key) {
    if (key==VK_ESCAPE) f.go("garage");
    else if (key==VK_SPACE) {
        f.paused=!f.paused;
        f.held.fill(false);
        f.accumulator=0;
    } else if (key=='R') {
        auto& show=demo(f);
        show.cameraMode=DemoCamera::free;
        resetCamera(show);
    } else if (key==VK_F3 && engine(f)) {
        auto& mode=demo(f).cameraMode;
        mode=mode==DemoCamera::alongside?DemoCamera::feed:DemoCamera::alongside;
    } else if (key=='M') f.toggleMute();
}

void updateDemo(Front& f,double dt) {
    auto& show=demo(f);
    if (show.cameraMode==DemoCamera::free) moveFreeCamera(f,dt);
    if (f.paused) return;
    auto& sim=*show.simulation;
    f.accumulator+=std::min(dt,.2);
    while (f.accumulator+1.e-10>=tickSeconds) {
        f.accumulator-=tickSeconds;
        if (show.countdown) {--show.countdown;continue;}
        sim.step();
        if (sim.done()) {
            show.result=sim.result();
            f.held.fill(false);
            f.go("demo-result");
            return;
        }
    }
}

void drawDemo(Front& f,int width,int height) {
    auto* renderer=engine(f);
    auto& show=demo(f);
    const auto& race=show.simulation->race();
    if (!renderer) {
        auto& b=f.b;
        const auto& circuit=*race.settings().track->circuit;
        b.begin(width,height);
        b.header(circuit.suzuka()?"SUZUKA '89":"ADELAIDE '89",1989,f.paused?"PAUSED":clockText(race.elapsed));
        const Box area{22,84,1236,624};
        b.rect(area,dark);
        Outline map(circuit,area.inset(35));
        map.draw(b,circuit,10,field,dark,false);
        for (const auto& car:race.cars) if (!car.retired) {
            const auto at=map.point({car.x,car.y});
            b.ellipse(at,6,6,card);
            b.ellipse(at,4,4,tv::scene::team(car.number).base);
        }
        b.label(51,727,"SPACE   PAUSE / RESUME     ESC   GARAGE",13,ink);
        b.label(1229,727,"SOFTWARE VIEW",13,teal,Face::mono,170,Align::right);
        return;
    }
    View view;
    view.phase=show.countdown?Phase::lights:f.paused?Phase::paused:Phase::running;
    view.lights=show.countdown?std::min(5,1+(360-show.countdown)/60):0;
    view.laps=race.lapCount();
    view.focus=leaderIndex(race);
    view.lens=show.cameraMode==DemoCamera::free?Lens::freeCamera:Lens::helicopter;
    view.freeCamera=show.camera;
    view.automatic=true;
    view.hud=false;
    renderer->prepareAircraft(race.elapsed-show.countdown*tickSeconds,show.cameraMode==DemoCamera::alongside);
    renderer->draw({race.cars,race.elapsed,&race,nullptr,nullptr,show.simulation.get()},view,width,height);
    f.b.begin(width,height,false);
    if (f.paused) {
        f.b.rect({352,26,576,38},dark);
        f.b.label(640,39,"PAUSED    SPACE  Resume    F3  Helicopter    R  Free camera    ESC  Exit",12,card,Face::mono,552,Align::centre);
    }
}

void demoSound(Front& f,double dt) {
    if (!f.output) return;
    const auto& show=demo(f);
    const auto& sim=*show.simulation;
    const auto& race=sim.race();
    const auto& camera=show.camera;
    RaceListener ear{camera.x,camera.y,camera.z,camera.yaw,Microphone::trackside,0};
    if (auto* renderer=engine(f); renderer && show.cameraMode!=DemoCamera::free) {
        if (const auto point=renderer->aircraftPosition(race)) {
            const auto focus=std::size_t(leaderIndex(race));
            const auto& car=race.cars[focus];
            ear={(*point)[0],(*point)[1],(*point)[2],std::atan2(car.y-(*point)[1],car.x-(*point)[0]),
                 Microphone::helicopter,focus};
        }
    }
    auto frame=f.raceAudio.sample(race,ear,f.paused || f.muted,nullptr,nullptr,dt);
    frame.radio.reset();
    for (int i=0;i<research::driversCount;++i) {
        const auto& pit=sim.pit(i);
        if (pit.phase!=research::PitPhase::service) continue;
        const auto& car=race.cars[i];
        const double gain=1./(1.+std::hypot(ear.x-car.x,ear.y-car.y,ear.z-car.z)/8.);
        frame.ambience.service=std::max(frame.ambience.service,.5*gain);
        for (int k=0;k<4;++k) {
            const double t=sim.service(i).cornerPhase(k,pit.timer);
            if ((t>=.15 && t<.235) || (t>=.75 && t<.855)) frame.ambience.wheelGun+=.23*gain;
        }
    }
    f.output->update(std::move(frame));
}

void demoResults(Front& f) {
    auto& b=f.b;
    const auto* renderer=engine(f);
    const auto& result=*demo(f).result;
    std::array<const research::DriverResult*,research::driversCount> order;
    std::ranges::transform(result.drivers,order.begin(),[](const auto& d){return &d;});
    std::ranges::stable_sort(order,{},[](const auto* d){
        return d->classifiedPosition?d->classifiedPosition:research::driversCount+1;
    });
    b.header("RACE   /   CLASSIFICATION",1989,f.circuit.originalSuzuka()?"SUZUKA":"ADELAIDE");
    b.title(51,99,"CHEQUERED FLAG",36,ink);
    b.label(1229,114,"26 CARS   /   5 LAPS   /   1 MANDATORY STOP",13,teal,Face::mono,550,Align::right);
    constexpr int rows=research::driversCount/2;
    for (int col=0;col<2;++col) {
        float x=50+600.f*col;
        b.rect({x,157,580,34},teal);
        auto head=[&](float dx,std::string_view s) {b.label(x+dx,168,s,11,card,Face::mono);};
        head(12,"POS");head(69,"CAR");head(132,"CONSTRUCTOR");head(324,"LAPS");head(385,"STOPS");head(461,"RACE TIME");
        for (int j=0;j<rows;++j) {
            const auto& d=*order[col*rows+j];
            const auto& fallback=tv::scene::team(d.number);
            const auto team=renderer?renderer->entry(d.number):Team{std::string(fallback.name),fallback.base,fallback.trim};
            const float y=194+35.f*j;
            b.rect({x,y,580,34},j%2?field:card);
            b.rect({x,y,5,34},team.base);
            b.rect({x+5,y,3,34},team.trim);
            b.label(x+14,y+10,d.classifiedPosition?digits(d.classifiedPosition):"NC",14,teal,Face::bold);
            b.label(x+69,y+10,"#"+digits(d.number),13,ink,Face::mono);
            b.label(x+132,y+10,upper(team.name),13,ink,Face::bold,180);
            b.label(x+335,y+10,std::to_string(d.laps.size()),13,ink,Face::mono);
            b.label(x+401,y+10,std::to_string(d.pit.stops),13,ink,Face::mono);
            b.label(x+461,y+10,d.classifiedPosition?clockText(*d.finish):d.finish?"NO STOP":"DNF",
                    13,d.classifiedPosition?teal:red,Face::mono,112);
        }
    }
    auto exit=[&f]{f.go("garage");};
    f.button({"exit-results","ESC   BACK",VK_ESCAPE,Style::soft,{}},{50,687,200,44},exit);
    f.primary("continue",{837,680,390,55},"TEAM GARAGE",exit);
}
} // namespace df::ui
