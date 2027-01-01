#include "allocation.hpp"
#include "mechanics.hpp"
#include "strategy.hpp"
#include "suzuka.hpp"
#include "five_race.hpp"
#include <algorithm>
#include <cmath>
#include <iostream>

using namespace df;
namespace {
void check(bool ok,const std::string& what) {if (!ok) throw std::runtime_error(what);}
void compare(const Json& a,const Json& b,std::string path={}) {
    if (a==b) return;
    if (a.is_array() && b.is_array() && a.size()==b.size()) {
        for (std::size_t i=0;i<a.size();++i) compare(a.at(i),b.at(i),path+"/"+std::to_string(i));
    } else if (a.is_object() && b.is_object() && a.size()==b.size()) {
        for (auto& [k,v]:a.as_object()) compare(v,b[k],path+"/"+k);
    } else if (!(a.is_number() && b.is_number() && std::abs(a.as_number()-b.as_number())<1e-10))
        throw std::runtime_error("Mismatch in "+path+" "+a.dump().substr(0,90)+" vs "+b.dump().substr(0,90));
}
void stock(const Json& reference) {
    Allocation a;
    a.reserve(1,1,Run::race);
    check(a.choose(1,TyreCompound::hard,Run::race)==1 && a.choose(1,TyreCompound::hard,Run::practice,1)==-1,
          "Reservation failed");
    WheelSystem test;
    a.fit(3,test,4,Run::practice,standardTyrePressure);
    auto& w=test.state;
    w.tyres[0].tread[2].wear=.22;w.tyreAge=.6;w.heated=true;w.tyreDistance=1500;
    w.tyres[1].spot=.07;
    a.store(3,test,Run::practice);
    check(a.choose(3,TyreCompound::soft,Run::practice)==4 && a.choose(3,TyreCompound::soft,Run::race)==3,
          "Practice set preference");
    check(a.sets[3][4].status()=="Scrubbed","Heat cycle");
    if (!reference.is_null()) compare(a.save(),reference["stock"]);
    auto round=Allocation::load(Json::parse(a.save().dump()));
    compare(a.save(),round.save());
    a.fit(3,test,4,Run::qualifying,{15,15.5,17,17});
    check(w.tyres[0].tread[2].wear==.22 && w.tyres[1].pressure==15.5 && w.tyres[1].spot==.07,
          "Tyres lost damage or inflation during refit");
    w.tyres[1].punctured=true;
    a.store(3,test,Run::qualifying);
    check(a.choose(3,TyreCompound::soft,Run::race,4)==-1,"Punctured tyre returned to stock");
    auto bad=round.save();
    bad["sets"].at(2)["S01"]["pressure"]["psi"].at(1)=41.;
    bool caught=false;
    try {Allocation::load(bad);} catch (const std::exception&) {caught=true;}
    check(caught,"Unsafe tyre record allowed");
}
void crew(const Json& reference) {
    int jams=0,backup=0;
    for (auto seed:{1u,2u,3u,4u,5u,10u,17u,28u,71u,100u,1967u,3221989u}) {
        auto c=Mechanics::build(seed);c.train(Drill::drill);c.mode=2;
        double free=0;
        Json incidents=Json::array();
        for (int i=0;i<2;++i) {
            double t=117.325+1.75*i,wait=std::max(0.,free-t);
            auto& r=c.book(seed,i,10,t+wait,wait,true,9.23,0,true);
            auto j=c.wheelJam(seed,r,9.23,0);
            if (j.corner>=0) {++jams;backup+=j.needsBackup;}
            incidents.push_back(j.corner<0 ? Json{} : Json::array({std::array{"FL","FR","RL","RR"}.at(j.corner),j.needsBackup}));
            free=r.start+r.service;
        }
        for (auto& r:c.history) {r.revealed=r.error>=0;c.complete(r);}
        auto copy=Mechanics::load(Json::parse(c.save().dump()),0,true);
        compare(copy.save(),c.save());
        if (!reference.is_null()) for (auto& row:reference["cases"].as_array()) if (row["seed"].as_unsigned()==seed) {
            compare(incidents,row["jams"]); compare(c.save(),row["crew"]);
        }
        copy.between(true);
        check(!copy.trained && copy.mode==1 && !copy.members[0].fatigue && copy.history.empty(),"Winter crew recovery");
    }
    check(jams==9 && backup==5,"Seeded jam sequence differs");
}
void drive(const Course& course,DriverModel model,bool street,bool mistake=false) {
    auto gp=std::make_shared<drivers::PackSettings>();
    auto weather=std::make_shared<WeatherSettings>();
    weather->lapSeconds=street ? 112. : 42.5;
    auto live=std::make_shared<LiveSettings>();
    live->reliability=Reliability::off;
    RaceSettings s;
    s.seed=mistake ? 1967 : 1968;s.pack=gp;s.track=course.physics;s.weather=weather;s.live=live;
    constexpr int laps=3;
    Forecast forecast(weather->sky,s.seed,laps,weather->lapSeconds);
    for (int i=0;i<6;++i) {
        auto car=VehicleSetup::grandPrix(1967,i/2,false,false);
        car.engine.failures=false;
        s.entries.push_back(car);
        gp->assignments.push_back({.978-.006*i,1,drivers::Tactic::race,drivers::Learning{}});
    }
    StrategySettings options;
    options.crew=Mechanics::build(1967);
    for (int i=0;i<2;++i) {
        options.plans[i]={{0,TyreCompound::soft,2},{1,TyreCompound::hard,5,lowTyrePressure,{},1}};
        if (!i) options.plans[i][1].repairs.set(unsigned(Work::front));
    }
    PitLane lane;
    Allocation rack;
    auto tyres=lane.grid(options,rack,forecast,laps,s.seed,s.entries);
    Race race(course.nodes,6,laps,model,s);
    lane.start(race,rack,tyres);
    check(lane.mapped()==street,"Wrong pit route");
    auto& h=race.live()->entries[0].health;
    h[Work::front]=.28;h.updatePace();
    bool held=false,queued=false,corrected=false;
    int inLaneTicks=0;
    double highest=0;
    const bool japan=course.physics->circuit->originalSuzuka();
    while (race.elapsed<(japan?825:550) && std::ranges::any_of(race.cars,[](auto& c){return !c.retired && !c.finished;})) {
        lane.before(race,rack,{});
        race.step({},true);
        lane.after(race,rack);
        if (mistake && lane.mismatch[0]>=0) {
            check(!corrected && lane.mismatch[0]==1 && rack.fitted[0]==5,"Unexpected crew mix-up");
            lane.decideMismatch(race,rack,0,true);
            check(lane.plans[0].front().lap==2 && lane.plans[0].front().set==1,"Wrong correction");
            corrected=true;
        }
        for (int i=0;i<2;++i) if (lane.visits[i]) {
            auto& v=*lane.visits[i];
            if (japan) {
                const auto& car=race.cars[i];
                check(course.physics->circuit->surfaceAt(car.x,car.y,car.z)==DrivingSurface::road,
                      "A guided Suzuka pit visit left the paved branch");
            }
            ++inLaneTicks;
            if (race.elapsed>v.arrived+tickSeconds) highest=std::max(highest,race.cars[i].speed);
            held|=v.phase==PitVisit::Phase::service && race.cars[i].speed<.1;
            queued|=v.phase==PitVisit::Phase::queue;
        }
    }
    std::cout<<course.physics->circuit->name<<" at "<<race.elapsed<<" s, guided ticks "<<inLaneTicks
             <<", max "<<highest<<" m/s\n";
    for (int i=0;i<6;++i) {
        auto& car=race.cars[i];
        std::cout<<car.number<<" completed "<<car.lap-!car.finished<<" laps, "<<race.finishTime(i)
            <<" s, invalid "<<car.invalidLaps<<", "<<race.live()->entries[i].reason
            <<", tyre "<<setCodes.at(rack.fitted[i])<<", pit loss "
            <<(lane.history[i].empty() ? 0. : lane.history[i].front().loss)<<" s\n";
    }
    check(held && queued && inLaneTicks>2000,"Shared box was not exercised");
    check(corrected==mistake && lane.history[0].size()==(mistake ? 2u : 1u) && lane.history[1].size()==1,"Missing pit receipt");
    for (int i=0;i<2;++i) {
        auto& r=lane.history[i][0];
        check(r.added>3 && r.fuel>=4.999 && r.stop.set==(mistake && !i ? 5 : 1) && rack.fitted[i]==1 &&
              rack.sets[i][3].age>0 && race.vehicle(i).wheels.setup.tyres.coldPressure==lowTyrePressure,
              "Booked tyre, fuel or pressure did not reach car");
    }
    check(h[Work::front]<.1 && !h.repairs.empty(),"Suspension was not serviced");
    check(std::ranges::all_of(race.cars,[](auto& c){return c.finished && !c.invalidLaps;}),"Finish after service failed");
    check(highest<(street ? 32. : .001),"Implausible lane teleport");
}
}
int main(int argc,char** argv) try {
    const auto source=argc>2 ? read_json(argv[2]) : Json{};
    stock(source);crew(source);
    std::cout<<"78 tyre sets and 24 double-stack services including nine wheel jams passed.\n";
    if (argc>1) {
        const std::filesystem::path assets=argv[1];
        const auto model=drivers::loadModel(assets/"Adelaide.dfai",assets/"data");
        drive(Course::load(assets/"circuits"/"Goldstone.png"),model,false);
        drive(Course::load(assets/"circuits"/"Goldstone.png"),model,false,true);
        drive(Course::load(assets/"circuits"/"Adelaide_1995.json",true),model,true);
        const auto japan=Course::load(assets/"circuits"/"Suzuka_1989.json");
        drive(japan,model,true);
        auto demo=suzuka::demonstration(japan,model);
        while (!demo->done()) demo->step();
        const auto result=demo->result();
        for (const auto& car:result.drivers) {
            check(car.classifiedPosition && car.laps.size()==5 && car.pit.stops==1 && car.pit.rejoined==1,
                  "Incomplete five-lap Suzuka race for #"+std::to_string(car.number));
        }
        std::cout<<"Suzuka five-lap pit service and classification passed.\n";
    }
    return 0;
} catch (const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
