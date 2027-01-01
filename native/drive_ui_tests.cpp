#include "window.hpp"
#include "capture.hpp"
#include "drive_ui.hpp"
#include "drive_ui_internal.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iostream>
#include <numbers>
#include <thread>

namespace {
using namespace df;
using namespace df::ui;
using namespace df::ui::driving;
using namespace std::chrono_literals;
constexpr int width=1280,height=768;
void require(bool condition,const char* message) {if (!condition) throw std::runtime_error(message);}

struct DrivingCheck {
    Front& f;
    desktop::Window& window;
    std::filesystem::path captures;
    void draw(std::string_view name={}) {
        f.render(width,height);
        gl::check("Driving review");
        if (!captures.empty() && !name.empty()) desktop::capturePng(captures/(std::string(name)+".png"),width,height);
        if (!f.error.empty()) throw std::runtime_error(f.page+" - "+f.error);
        window.flip();
    }
    void key(int key) {
        f.key(key);
        f.held[key]=false;
        if (!f.error.empty()) throw std::runtime_error(f.error);
    }
    void time(unsigned ticks,bool accelerate=false) {
        f.held['W']=accelerate;
        for (unsigned i=0;i<ticks;++i) f.tick(tickSeconds);
        f.held['W']=false;
        if (!f.error.empty()) throw std::runtime_error(f.error);
    }
    void click(std::string_view name) {
        const auto link=std::ranges::find(f.b.links,name,&Link::id);
        require(link!=f.b.links.end(),"Missing button");
        auto p=link->bounds;
        f.click(width,height,int(p.cx()),int(p.cy()));
    }
    void prepared() {
        auto limit=std::chrono::steady_clock::now()+2min;
        while(f.busy() && std::chrono::steady_clock::now()<limit) {
            std::this_thread::sleep_for(10ms);f.tick(0);
        }
        require(!f.busy() && session(f).practice,"Duel preparation failed");
    }
};

void finishDuel(DrivingCheck& run) {
    auto& front=run.f;
    auto& s=session(front);
    auto& race=*s.race;
    auto settings=race.settings();
    settings.variationSeed.reset();
    drivers::Pack assistant(course(s).nodes(),front.ground.drivers(),settings);
    assistant.reset(race.cars);
    std::vector<Vehicle> vehicles{race.vehicle(0),race.vehicle(1)};
    std::array<CircuitPoint,2> old{{{race.cars[0].x,race.cars[0].y},{race.cars[1].x,race.cars[1].y}}};
    std::array<double,2> oldHeading{race.cars[0].heading,race.cars[1].heading};
    double gas=0,brake=0,steer=0;
    for (unsigned tick=0;tick<10000 && !s.result;++tick) {
        for (size_t i=0;i<2;++i) {
            const auto& car=race.cars[i];
            const CircuitPoint point{car.x,car.y};
            const auto v=tick?(point-old[i])*(1/tickSeconds):CircuitPoint{car.speed*std::cos(car.heading),car.speed*std::sin(car.heading)};
            assistant.capture(i,car,v.x,v.y,std::remainder(car.heading-oldHeading[i],2*std::numbers::pi)/tickSeconds,
                              race.progress(i),!car.finished && !car.retired);
            old[i]=point;oldHeading[i]=car.heading;vehicles[i]=race.vehicle(i);
        }
        assistant.decide(tick,race.cars,vehicles,false);
        const auto input=assistant.driver(0).control;
        auto pulse=[](double target,double& residual) {
            residual+=target;
            if (residual<1) return false;
            residual-=1;
            return true;
        };
        front.held['W']=pulse(input.gas,gas);front.held['S']=pulse(input.brake,brake);
        steer+=input.steer;
        front.held['D']=steer>=.5;front.held['A']=steer<=-.5;
        steer-=double(front.held['D'])-double(front.held['A']);
        if (input.shift) run.key(input.shift>0?'E':'Q');
        front.tick(tickSeconds);
        if (!front.error.empty()) throw std::runtime_error(front.error);
    }
    front.held.fill(false);
    const auto& car=race.cars[0];
    std::cout<<"Duel elapsed="<<race.elapsed<<" laps="<<race.lapTimer(0)->laps<<" best="<<car.best
        <<" rival time="<<race.finishTime(1)<<" retired="<<car.retired<<std::endl;
    require(s.result && car.finished,"Keyboard-controlled duel failed to classify the player's car");
    require(car.best>0 && front.records.best(s.record)==car.best,"Valid duel lap did not set a player record");
    storage::Records reopened(front.home);
    require(reopened.best(s.record)==car.best,"Duel personal best did not survive storage reopen");
    const auto best=car.best;
    run.draw("Duel result");
    run.click("drive-rematch");
    require(s.countdown==360 && !s.result && s.race->ticks()==0,"Rematch did not rebuild the timed grid");
    require(front.records.best(s.record)==best,"Rematch cleared the personal best");
}
}

int wmain(int argc,wchar_t** argv) try {
    const bool pictures=argc==5 && std::wstring_view(argv[4])==L"--captures";
    require(argc==4 || pictures,"usage: drive-ui-tests.exe ASSETS ADELAIDE_PACK WORKING_DIR [--captures]");
    const std::filesystem::path assets=argv[1],pack=argv[2],output=argv[3];
    const auto home=output/("drive-ui-home-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    std::filesystem::create_directories(output);
    std::filesystem::create_directories(home);
    const auto modelFile=std::filesystem::is_regular_file(assets/"Adelaide.dfai")?assets/"Adelaide.dfai":assets/"assets"/"Adelaide.dfai";
    const auto data=std::filesystem::is_directory(assets/"data")?assets/"data":assets/"downforce"/"data";
    auto model=drivers::loadModel(modelFile,data);
    desktop::Window window(GetModuleHandleW(nullptr),true);
    Renderer renderer(pack);
    Front f(assets,home,model,true,true);
    engine(f)=&renderer;
    DrivingCheck run{f,window,pictures?output:std::filesystem::path{}};
    run.draw();
    require(f.circuit.name=="Goldstone","Goldstone should be selected at startup");
    run.key(VK_SPACE);
    auto& s=session(f);
    require(f.page=="drive-live" && s.race && s.race->cars.size()==1,"Solo Test did not open");
    require(s.race->cars.front().gear==1 && !s.race->lapTimer(0)->active,"Bad solo starting state");
    run.draw("Solo start");run.time(145,true);run.draw("Solo launch");
    auto& player=s.race->cars.front();
    std::cout<<"Solo 145 ticks speed="<<player.speed*3.6<<" km/h; timer="<<s.race->lapTimer(0)->elapsed<<std::endl;
    require(s.race->lapTimer(0)->active,"Solo timer did not arm across the line");
    // Legacy Goldstone on the same seed, 145 fixed ticks of full throttle.
    require(std::abs(player.speed*3.6-38.24217373436755)<.015 &&
            std::abs(s.race->lapTimer(0)->elapsed-.11354552457651924)<.002,"Solo launch diverged from the legacy trace");
    run.key('V');require(s.lens==Lens::cockpit,"First camera change did not enter the cockpit");run.draw("Solo cockpit");
    const auto position=renderer.aircraftPosition(*s.race);
    require(position.has_value(),"The normal cockpit did not share an aircraft flight");
    run.key(VK_F3);require(s.lens==Lens::helicopter && s.alongside,"F3 did not cut alongside the aircraft");
    run.draw("Solo aircraft");
    require(renderer.aircraftPosition(*s.race)==position,"The alongside camera moved the aircraft instead of cutting to it");
    run.key(VK_F3);require(s.lens==Lens::helicopter && !s.alongside,"F3 did not return to the live feed");
    run.draw("Solo helicopter feed");
    require(renderer.aircraftPosition(*s.race)==position,"The gimbal camera moved the aircraft");
    run.key('V');run.key('V');require(s.lens==Lens::cockpit,"Camera cycle did not return from the aircraft");
    run.key('V');run.draw();
    require(s.lens==Lens::trackside && s.listening==renderer.microphone(),"The trackside mic did not follow the camera");
    run.key(VK_TAB);require(s.overview,"TAB did not open the course map");run.draw("Solo map");
    run.key(VK_ESCAPE);require(s.paused,"Escape did not pause solo");run.draw("Solo pause");
    const auto stopped=s.race->ticks();run.time(120,true);require(s.race->ticks()==stopped,"Paused physics advanced");
    run.click("drive-resume");require(!s.paused,"Resume button did not return to track");
    run.key('X');require(s.classic && !s.overview,"X did not select the classic view");run.draw("Solo classic");
    run.key('C');require(!s.carUp,"C did not select north up");
    run.key('X');require(!s.classic,"X did not return to 3D");
    run.key('R');require(s.race->ticks()==0 && !s.race->lapTimer(0)->active,"Solo reset did not clear the lap");
    run.key('Q');run.time(20);require(player.gear==0,"Q did not shift to neutral");
    run.key('Q');run.time(20);require(player.gear==-1,"Q did not reach reverse");
    run.key('R');run.key('I');require(s.ignitionOff,"Ignition switch did not change state");
    run.time(1,true);require(!s.ignitionOff,"Throttle did not restore ignition");
    f.blur();require(s.paused && !f.held['W'],"Focus loss did not pause and clear throttle");
    run.key('G');require(f.page=="garage","Pause did not return to the garage");
    run.draw();run.key('H');run.prepared();run.draw("Duel setup");
    require(f.page=="duel-setup" && s.race==nullptr,"Head to Head did not open its own setup");
    require(std::ranges::any_of(s.practice->trials,[](const ReferenceLap& lap){return lap.lap>0;}),"Rival did not set a real shakedown lap");
    run.key(VK_RIGHT);require(s.pace==2,"Rival pace could not change");
    run.draw();run.key(VK_LEFT);require(s.pace==1,"Rival pace could not revert");
    run.draw();
    run.key(VK_UP);require(s.distance==1,"Duel race length could not change");
    run.draw();run.key(VK_DOWN);require(s.distance==0,"Duel race length could not revert");
    run.draw();run.key(VK_RETURN);require(f.page=="drive-live" && s.race->cars.size()==2,"Duel did not form a two-car grid");
    require(s.race->cars[1].number==9 && s.race->lapCount()==1,"Wrong duel rival or distance");
    run.time(288,true);require(s.countdown==72 && s.race->ticks()==0,"Grid throttle bypassed the lights");
    run.draw("Duel grid");run.time(312,true);
    require(s.race->lapTimer(0)->active && s.race->lapTimer(1)->active,"Both duel cars must cross the timing line");
    std::cout<<"Duel practice scale="<<s.practice->scale<<" active laps="<<s.race->elapsed<<std::endl;
    run.draw("Duel launch");run.key('V');run.draw("Duel cockpit");
    finishDuel(run);
    run.key(VK_ESCAPE);run.key('G');require(f.page=="garage","Duel did not return to garage");
    const auto adelaide=std::ranges::find_if(f.circuits,[](const auto& p){return p.stem()=="Adelaide_1995";});
    require(adelaide!=f.circuits.end(),"Adelaide circuit missing");
    f.loadTrack(size_t(adelaide-f.circuits.begin()));run.draw();run.key('5');
    require(s.hotLap && s.lens==Lens::cockpit,"Original Adelaide V10 did not open in the cockpit");
    const auto trace=[&] {
        run.time(600);
        const auto& c=s.race->cars.front();
        return std::array{c.x,c.y,c.speed,c.gas,c.brake,c.steer};
    };
    auto first=trace();run.key('R');require(trace()==first,"V10 restart did not replay the driver inputs");
    const auto* timer=s.race->lapTimer(0);
    for (int i=0;i<2400 && timer->laps<2;++i) run.time(12);
    std::cout<<"V10 laps="<<timer->laps<<" best="<<timer->best.value_or(0)<<" invalid="<<timer->invalid<<std::endl;
    require(timer->laps>=2 && !timer->invalid,"V10 did not finish two valid laps by 245 seconds");
    // Original Adelaide V10 plan and matching deterministic variation seed.
    require(std::abs(timer->best.value_or(0)-105.09185699966214)<.50,"V10 best differs by more than half a second from the legacy run");
    require(!f.records.best(f.recordId),"V10 demonstration altered the player record");
    run.draw("V10 cockpit");
    run.key('X');run.draw("V10 classic");run.key('X');
    run.key(VK_ESCAPE);run.key('G');
    const auto same=f.circuit.route[f.circuit.route.size()/4];
    f.circuit.setStart(same.x,same.y,true);
    f.recordId=f.circuit.recordKey();
    f.issue("v10");
    require(!f.error.empty() && f.page=="garage","V10 demonstration accepted a reversed layout");
    f.error.clear();
    f.close();
    std::cout<<"Driving check passed."<<std::endl;
    return 0;
} catch (const std::exception& ex) {std::cerr<<ex.what()<<'\n';return 1;}
