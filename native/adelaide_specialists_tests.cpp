#include "adelaide_specialists.hpp"
#include "grid_networks.hpp"
#include "live.hpp"
#include <algorithm>
#include <cmath>
#include <iostream>

namespace {
using namespace df;
void check(bool good,const char* error) {
    if (!good) throw std::runtime_error(error);
}
void exercise(const std::filesystem::path& data,DriverModel model,bool paired,unsigned seed) {
    adelaide::Specialists programme(data,model,seed,paired);
    auto race=programme.start(model);
    check(race.cars.size()==(paired?2u:1u) && race.lapCount()==(paired?2:0),
          "The attack demonstration used the wrong race format.");
    check(paired ? race.live() && race.live()->settings.marshalRecovery : !race.live(),
          "Marshal recovery should run in the sprint but not the timed attack.");
    const auto& a=race.cars.front();
    check(a.number==7 && race.vehicle(0).engine.spec.engine.cylinders==10,"Missing #07 V10.");
    if (paired) {
        const auto& b=race.cars.back();
        check(b.number==9 && b.position==1 && a.position==2 && race.vehicle(1).engine.spec.engine.cylinders==12,
              "The sprint pole-sitter must be #09 with its V12.");
        const auto diff=CircuitPoint{b.x-a.x,b.y-a.y};
        const auto forward=race.settings().track->circuit->gates.front().forward;
        check(std::abs(forward.dot(diff)-14.)<1e-6 && std::abs(forward.cross(diff)+3.2)<1e-6,"Sprint stagger is wrong.");
        check(programme.driver(0).target(2550)!=programme.driver(1).target(2550) ||
              programme.driver(0).offset(196)!=programme.driver(1).offset(196),"Both cars loaded the same corner plan.");
    }
    unsigned side=0,checks=0;
    std::vector<Car> sample;
    double top=0;
    auto done=[&]{return paired?race.cars[0].finished && race.cars[1].finished:race.cars[0].lap>=2;};
    while (!done() && race.ticks()<120*360) {
        programme.step(race);
        if (race.ticks()==1200) sample=race.cars;
        top=std::max(top,a.speed);
        side+=programme.driver(0).line()!=0;
        checks+=programme.driver(0).check()>0;
    }
    std::cout<<(paired?"Two-lap sprint":"Attack lap")<<", seed "<<seed<<", "<<race.ticks()<<" ticks, "
             <<race.decisions()<<" decisions, "<<side<<" side-by-side plan ticks, "<<checks<<" checks, "
             <<top*3.6<<" km/h.\n";
    for (const auto& car:race.cars)
        std::cout<<"#"<<car.number<<" P"<<car.position<<" lap "<<car.lap<<", best "<<car.best
                 <<", speed "<<car.speed<<", invalid "<<car.invalidLaps<<", station "<<car.trackDistance<<"\n";
    check(done() && top>60 && race.decisions()>100 && a.best>0,"The original corner plan did not finish.");
    check(!paired || (side && race.cars[1].best>0),"No Adelaide sprint racecraft.");
    auto restart=programme.start(model);
    for (int i=0;i<1200;++i) programme.step(restart);
    for (std::size_t i=0;i<sample.size();++i) {
        const auto& c=restart.cars[i];
        check(c.x==sample[i].x && c.y==sample[i].y && c.speed==sample[i].speed && c.rpm==sample[i].rpm &&
              c.steer==sample[i].steer && c.gear==sample[i].gear,"A rematch lost its original seed or control state.");
    }
}
}
int wmain(int argc,wchar_t** argv) try {
    if (argc!=2) throw std::invalid_argument("Expected a Windows asset directory.");
    const auto path=std::filesystem::absolute(argv[1]);
    auto model=drivers::loadModel(path/"Adelaide.dfai",path/"data");
    exercise(path/"data",model,false,1989);
    exercise(path/"data",model,true,1989);
    exercise(path/"data",model,true,0xfeafd132u);
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
