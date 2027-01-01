#include "weekend.hpp"
#include "factory.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <iostream>

using namespace df;
using namespace df::career;
namespace fs=std::filesystem;

namespace {
void require(bool ok,std::string detail) {if (!ok) throw std::runtime_error(std::move(detail));}

void trace(const Weekend& w) {
    std::cout<<runNames[int(w.report().run)]<<" "<<w.report().ticks<<" ticks "<<w.race().elapsed<<" s order";
    for (auto i:w.report().order) std::cout<<" "<<i+7;
    std::cout<<"\n";
    for (int i=0;i<6;++i) {
        auto& t=w.report().timing[i];
        auto& v=w.race().vehicle(i);
        std::cout<<7+i<<" start "<<t.released<<", "<<t.valid()<<" laps, best "<<t.best.value_or(0)
                 <<", finish "<<w.race().finishTime(i)<<", fuel "<<v.engine.state.fuel
                 <<", distance "<<w.race().progress(i)<<", "<<t.reason<<"\n";
    }
    std::cout<<std::flush;
}
void chronology() {
    std::array<Timing,6> times;
    times[0].laps={33.00000002,35,{}};
    times[1].laps={33.00000001,35,{}};
    times[4].laps={33.00000001,34,37};
    times[2].laps={33.00000001,35,36};
    auto order=timingOrder(times,1967);
    require(order[0]==4 && order[1]==2 && order[2]==1 && order[3]==0,"Qualifying countback");
    auto wet=Forecast(Sky::rain,1,50,60);
    auto s=historicalPowertrain(1986,EngineFamily::v6,500000,true);
    auto row=suggestion(50,wet,0,s);
    require(row.size()>=3 && row[0].compound==TyreCompound::wet && row[0].fuel==30 &&
            row[1].fuel==0 && row[2].fuel==0,"One tank strategy");
    auto plans=basicStrategy(50,1);
    require(plans.size()==3 && plans[2].lap==40 && plans[2].compound==TyreCompound::supersoft,"50 lap plan");
}
void qualifying(TrainingGround& ground,const fs::path& assets,const Json& reference) {
    auto f=defaultsFor(Mode::Championship);
    f.seed=1967;f.weather="dry";f.reliability="off";f.laps=3;
    auto c=Career::create(f);
    auto spec=*c.nextSession(assets);
    auto track=ground.survey(spec);
    std::cout<<"Circuit "<<spec.track<<", seed "<<spec.seed<<", nominal "<<track->nominal<<", pace "<<track->scale<<'\n';
    for (auto& lap:track->trials) std::cout<<"Trial "<<lap.pace<<" time "<<lap.lap<<" offroad "<<lap.offroad<<" hits "<<lap.contacts<<"\n";
    require(spec.track=="Goldstone" && spec.seed==1967 && track->nominal>25 && track->nominal<50,"Invalid shakedown.");
    Weekend w(spec,track,ground.drivers());
    w.reserve(0,7,Run::race);
    SessionChoice q;q.run=Run::qualifying;q.release={1,2};
    w.start(q);
    require(w.race().waiting(0) && w.race().waiting(1) && w.releaseWait(1)>=track->nominal*1.5,"Release windows");
    w.drive();trace(w);
    require(w.qualified() && !w.complete(),"Qualifying did not close");
    for (auto& t:w.report().timing) {
        require(t.valid()==3 && t.bestSectors[0] && t.bestSectors[1] && t.bestSectors[2],"Missing flying lap or sector.");
        require(std::abs(*t.best-(*t.bestSectors[0]+*t.bestSectors[1]+*t.bestSectors[2]))<1e-8,"Missing sector time");
    }
    require(w.stock().sets[0][7].history.empty() && w.stock().sets[0][8].age>3.8,"Reserved tyre spent or out lap discarded.");
    if (!reference.is_null()) {
        double worst=0;
        auto& orig=reference["qualifying"];
        for (int i=0;i<6;++i) worst=std::max(worst,std::abs(*w.report().timing[i].best-orig["best"].at(i).as_number()));
        std::cout<<"Largest qualifying difference against original "<<worst<<" s.\n";
        require(worst<.1 && w.report().order.front()==orig["order"].at(0).get<int>(),"Goldstone qualifying reference drift.");
        require(std::abs(track->nominal-reference["survey"].at(1)["lap"].as_number())<.02,"Reference shakedown drift.");
        require(std::abs(w.race().elapsed-orig["elapsed"].as_number())<.2,"Release or timing clock drift.");
    }
    SessionChoice race;
    w.start(race);w.drive();trace(w);
    auto result=w.result();
    require(std::ranges::all_of(result.learning,[](const auto& row){return row.is_null();}),"Standalone championship learned GP1 skills.");
    require(std::ranges::all_of(result.finish,[](const auto& t){return t && *t>0.;}),"Dry race retirement.");
    require(result.grid==w.history().front().order && result.qualified && result.fastest && result.clocks>10000,"Missing weekend timing.");
    require(result.hardware.contains("race") && result.archive.contains("buildSheets"),"No fitted vehicle report.");
    c.submit(spec,result);
    require(c.rounds()==1 && c.standings().front().wins==1 && c.standings(true).front().points>=9,"Scoring");
    require(Career::load(Json::parse(c.document().dump())).standings().front().name==c.standings().front().name,"Lost result after reload.");
}
void rainCalls(TrainingGround& ground,const fs::path& assets) {
    auto f=defaultsFor(Mode::Championship);f.seed=1967;f.weather="showers";f.reliability="off";f.laps=3;
    auto c=Career::create(f);
    auto spec=*c.nextSession(assets);
    Weekend w(spec,ground.survey(spec),ground.drivers());
    SessionChoice start;start.strategy.delegate=true;
    w.start(start);w.drive();
    // Original intelligence.Desk on a fresh three-lap Goldstone race. Each
    // driver requests wets. Two rushed crews fit the wrong sets.
    constexpr int original[]{25,25,25,25,26,25};
    std::array<unsigned,6> count{};
    double maxDelta=0;
    for (const auto& entry:w.strategyHistory()) {
        auto& decision=entry.advice;
        ++count.at(entry.car);
        if (entry.lap==1) {
            require(decision.call=="WET TYRES" && decision.actionable,"Missed the leading edge of the shower.");
            maxDelta=std::max(maxDelta,std::abs(entry.elapsed-original[entry.car]));
        } else if (entry.lap==2) require(decision.call=="ON PLAN" && !decision.actionable,"Spurious second stop.");
        else require(!decision.actionable && decision.call=="STAY OUT","Final lap stop.");
    }
    constexpr std::array actual{"H02","W01","W01","W01","SS02","W01"};
    for (int i=0;i<6;++i) {
        auto& receipts=w.pits().history[i];
        require(count[i]>=2 && count[i]<=3 && receipts.size()==1,"Wrong number of approach decisions or weather stops.");
        const auto& service=receipts.front();
        require(service.stop.set>=0 && setCodes.at(service.stop.set)==std::string_view(actual[i]) && service.stop.lap==1,
            "The staged tyre set differs from the original receipt.");
        require(service.intended==((i==0 || i==4)?10:-1),"Failed to preserve original crew errors.");
    }
    require(maxDelta<=2.01,"Wet tyre advice more than two sampling intervals late or early.");
    std::cout<<"Six matching wet tyre calls and single services, peak timing error "<<maxDelta<<" s.\n";
}
void practice(TrainingGround& ground,const fs::path& assets) {
    auto f=defaultsFor(Mode::Championship);f.seed=1967;f.weather="showers";f.reliability="off";f.laps=3;
    auto c=Career::create(f);auto spec=*c.nextSession(assets);
    Weekend w(spec,ground.survey(spec),ground.drivers());
    SessionChoice p;p.run=Run::practice;p.seat=1;p.laps=1;
    w.start(p);
    require(!w.race().waiting(1) && w.race().waiting(0),"Second driver did not leave first.");
    for (int i=0;i<300;++i) w.step(Input{.85});
    require(w.race().cars[1].speed>3 && !w.race().cars[0].speed,"Player controls missed the second seat.");
    w.endPractice();
    require(w.done() && !w.learned()[0] && !w.learned()[1] && w.stock().sets[0][3].history.empty(),"Returned unused tyre or partial learning credit");
    p.seat.reset();p.sky=Sky::rain;
    w.start(p);w.drive();trace(w);
    require(w.learned()[0]==1 && w.learned()[1]==1,"Practice credit");
    for (auto& timed:w.report().timing) require(timed.valid()==1 && timed.best,"No wet lap");
    double grip=w.race().environment()->lineRubber();
    SessionChoice race;race.strategy.delegate=true;
    w.start(race);
    require(std::abs(w.race().environment()->lineRubber()-grip)<1e-6,"Surface continuity");
    w.drive();trace(w);
    require(w.result().weather=="MIXED" && w.race().environment()->peak>.5 && w.complete(),"Unclassified shower.");
    c.submit(spec,w.result());
}
}
int main(int argc,char** argv) try {
    if (argc<2) throw std::invalid_argument("Supply the asset root.");
    fs::path root=argv[1];
    TrainingGround training(drivers::loadModel(root/"Adelaide.dfai",root/"data"));
    auto circuits=root/"circuits";
    chronology();
    qualifying(training,circuits,argc>2 ? read_json(argv[2]) : Json{});
    practice(training,circuits);
    rainCalls(training,circuits);
    std::cout<<"Shakedown, out laps, three-flyer qualifying, practice, wet and dry results passed.\n";
    return 0;
} catch (const std::exception& e) {std::cerr<<e.what()<<"\n";return 1;}
