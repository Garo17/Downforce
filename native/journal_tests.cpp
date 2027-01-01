#include "journal.hpp"
#include "factory.hpp"
#include "save_files.hpp"
#include "academy_internal.hpp"
#include <algorithm>
#include <chrono>
#include <iostream>

using namespace df;
using namespace df::career;
using namespace df::journal;
namespace fs=std::filesystem;
namespace {
void require(bool ok,std::string_view issue) {if (!ok) throw std::runtime_error(std::string(issue));}
void reject(auto operation,std::string_view what) {
    try {operation();} catch(const std::exception&) {return;}
    throw std::runtime_error("Accepted "+std::string(what));
}
void sign(Json& data) {
    data.as_object().erase("digest");data["digest"]=academy::hashBytes(data.dump());
}
void tapes() {
    Tape tape;
    tape.push({0,0,0,0,true,1},9);tape.push({0,0,0,0,true,1},3);
    tape.push({});tape.push({1,0,-.124,1,false,{}});
    auto stream=tape.save();
    require(tape.size()==14 && stream.size()==3 && Tape::load(stream,14).save()==stream,"Input run-length encoding failed.");
    reject([&]{Tape::load(stream,13);},"wrong input length");
    reject([&]{tape.push({1.01});},"gas above full throttle");
    reject([&]{tape.push({0,0,-1.1});},"invalid wheel input");
    reject([&]{tape.push({},tickLimit);},"unbounded replay");
}
void same(const Recording& active,const Recording& restored) {
    require(active.snapshot()==restored.snapshot() && active.weekend().clocks()==restored.weekend().clocks(),
            "Session changed on save/load.");
}
void practice(Career c,TrainingGround& g,const fs::path& assets,const fs::path& folder) {
    auto spec=*c.nextSession(assets);auto v=g.survey(spec);auto model=g.drivers();
    Recording live(spec,v,model);
    live.act(Command::reserve,0,Json::array({7,2}));
    live.act(Command::bottle,1,Json::array({2,false}));
    SessionChoice p;p.run=Run::practice;p.sky=Sky::rain;p.seat=1;p.laps=1;
    live.start(p);live.view={1,4,1,true};
    require(live.weekend().race().settings().driverRng==DriverRng::lehmer,"New weekend has legacy noise.");
    Recording prior(spec,v,model,{},true,DriverRng::legacy);
    prior.start(p);
    for (int tick=0;tick<160;++tick) prior.step({});
    const auto saved=prior.snapshot();
    require(saved.at("simulation").as_string()==legacySimulation,"Legacy checkpoint changed simulation.");
    auto replay=Recording::restore(spec,v,model,saved);
    same(prior,replay);
    require(replay.weekend().race().settings().driverRng==DriverRng::legacy,"Legacy weekend changed driver noise.");
    live.act(Command::mode,1,2);
    live.act(Command::bite,1,55);
    double top=0;
    for (int t=0;t<381;++t) {
        if (t==60) live.act(Command::shift,1,1);
        if (t==160) live.act(Command::drink,1);
        if (t==210) live.act(Command::engine,1,2);
        live.step({t<240 ? .84:.0,t>=240 ? .57:.0,t<150 ? .002:0.,0,false});
        top=std::max(top,live.weekend().race().cars[1].speed);
    }
    std::cout<<"Manual car peak "<<top<<" m/s, current "<<live.weekend().race().cars[1].speed<<" m/s.\n";
    require(top>2 && live.inputs().frames().size()==3,"Manual input lost.");
    live.act(Command::mixture,1,-1);
    live.act(Command::ignition,1,1);
    live.act(Command::order,0,orders({2,1,drivers::Tactic::race,false}));
    live.checkpoint(c);
    auto checkBook=[](const Career& candidate){if (auto s=candidate.nextSession()) journal::check(*s);};
    storage::RollingFile file(folder,c.mode()==Mode::Championship ? storage::Shelf::season : storage::Shelf::career,checkBook);
    file.create(c);
    auto disk=file.open().book;
    auto open=*disk.nextSession(assets);
    auto reopened=Recording::resume(open,g.survey(open),model);
    same(live,reopened);
    const auto& restored=reopened.weekend();
    require(restored.race().vehicle(1).engine.setup().mixtureTrim==-1 &&
            restored.report().orders[0].pace==2 && restored.race().waiting(0),"Orders on saved tick lost.");
    auto cp=live.snapshot();
    auto bad=cp;bad["commands"].at(0).at(0)=500;
    reject([&]{Recording::restore(spec,v,model,bad);},"edited journal");
    sign(bad);
    reject([&]{Recording::restore(spec,v,model,bad);},"out-of-sequence order");
    bad=cp;bad["inputs"].at(0).at(1)=.21;sign(bad);
    reject([&]{Recording::restore(spec,v,model,bad);},"divergent car state");
    bad=cp;bad["simulation"]="unavailable";sign(bad);
    reject([&]{Recording::restore(spec,v,model,bad);},"changed simulation");
    bad=cp;bad["circuit"]="unavailable";sign(bad);
    reject([&]{Recording::restore(spec,v,model,bad);},"changed track");
    auto other=spec;other.seed+=1;
    reject([&]{Recording::restore(other,v,model,cp);},"changed seed");
    std::stop_source stop;stop.request_stop();
    reject([&]{Recording::resume(open,v,model,stop.get_token());},"cancelled replay");
    for (auto* game:{&live,&reopened}) {
        game->act(Command::seat,0,Json{});
        for (int t=0;t<123;++t) game->step();
        game->act(Command::practiceEnd);
        SessionChoice q;q.run=Run::qualifying;q.release={1,2};
        game->start(q);
        for (int t=0;t<1030;++t) game->step();
        game->act(Command::order,0,orders({1,1,drivers::Tactic::race,false}));
    }
    same(live,reopened);
    reopened.checkpoint(disk);
    file.save(disk);
    auto copy=file.open().book;
    auto q=*copy.nextSession(assets);
    auto again=Recording::resume(q,g.survey(q),model);
    same(live,again);
    require(again.weekend().race().waiting(1) && again.weekend().report().run==Run::qualifying,"Release queue lost.");
    if (!copy.ironman()) {
        restart(copy);
        require(copy.nextSession()->checkpoint.is_null(),"Restart failed.");
    }
    std::cout<<"Manual rain practice, timed orders, "<<again.inputs().size()<<" ticks including qualifying and the release queue verified.\n";
    if (c.mode()==Mode::GP1) {
        require(again.weekend().race().pack()->driver(5).team.learning.has_value(),"Missing personal profile.");
        again.delegate();live.delegate();
        same(live,again);
        require(live.weekend().complete(),"GP1 delegation failed");
        disk.submit(q,again.weekend().result());
        require(disk.rounds()==1 && disk.season()["checkpoint"].is_null(),"GP1 checkpoint was not cleared by classification.");
        std::cout<<"Original-source GP1 save, interrupted native practice and qualifying, actual race and scoring verified.\n";
    }
}
void weekendSetup(TrainingGround& ground,const fs::path& tracks) {
    auto config=defaultsFor(Mode::Championship);
    config.laps=3;config.seed=1967;config.reliability="off";config.weather="dry";
    auto book=Career::create(config);
    const auto spec=*book.nextSession(tracks);
    const auto venue=ground.survey(spec);auto model=ground.drivers();
    Recording journal(spec,venue,model);
    const auto& w=journal.weekend();
    auto brake=[](int bias){return Json::object({{"bias",bias},{"pressure",95},{"front",3},{"rear",4}});};
    auto change=[&](const Json& pair){journal.act(Command::setupPair,0,Json::array({"brake_setup",pair}));};
    require(w.canEditSetup() && !w.bestSheet(0,false),"Practice notes exist before the first run.");
    reject([&]{change(Json::array({brake(40),brake(59)}));},"out-of-range bias");
    reject([&]{journal.act(Command::setupPair,0,Json::array({"factory",nullptr}));},"editing factory condition from a setup");
    require(w.fitted().setup==spec.setup,"Invalid adjustment altered the entry.");
    const auto dry=Json::array({brake(60),brake(57)});
    const auto wet=Json::array({brake(55),brake(58)});
    change(dry);
    auto rack=factory::fit(w.fitted(),0).rack;
    journal.act(Command::steering,0,Json::array({0,rack.mode}));
    require(w.spec().setup==spec.setup,"Weekend adjustment changed signed entry.");
    journal.checkpoint(book);
    same(journal,Recording::resume(*book.nextSession(tracks),venue,model));
    SessionChoice p;p.run=Run::practice;p.laps=1;p.sky=Sky::dry;
    journal.start(p);
    require(w.race().vehicle(0).wheels.setup.brakes.bias==60 && w.race().vehicle(0).rack.index==0,"Garage settings not fitted.");
    reject([&]{change(wet);},"setup during practice");
    journal.drive();
    require(w.bestSheet(0,false) && !w.bestSheet(0,true),"Dry practice did not record a clean lap.");
    change(wet);p.sky=Sky::rain;journal.start(p);journal.drive();
    auto copy=Recording::restore(spec,venue,model,journal.snapshot());
    same(journal,copy);
    const auto* d=copy.weekend().bestSheet(0,false);
    const auto* r=copy.weekend().bestSheet(0,true);
    require(d && r && (*d)["brake_setup"]==dry[0] && (*r)["brake_setup"]==wet[0],"Dry and rain sheets crossed.");
    const auto selected=Json::array({(*d)["brake_setup"],wet[1]});
    change(nullptr);
    require(!w.fitted().setup.contains("brake_setup"),"Reset did not remove the override.");
    change(selected);
    SessionChoice q;q.run=Run::qualifying;journal.start(q);journal.drive();
    require(w.qualified() && !w.canEditSetup(),"Garage still open on confirmed grid.");
    reject([&]{change(wet);},"setup after qualifying");
    reject([&]{journal.act(Command::steering,0,Json::array({1,0}));},"rack replacement after qualifying");
    journal.start(SessionChoice{});journal.drive();
    auto tampered=w.result();tampered.hardware["garage"]["factory"]=Json::object();
    reject([&]{book.submit(spec,tampered);},"modifying unrelated hardware at classification");
    book.submit(spec,w.result());
    require(book.season()["records"][0]["brake_setup"]==selected && book.nextSession()->setup["brake_setup"]==selected,
            "The race and following round must carry the chosen setup.");
    auto later=spec;
    later.year=1994;later.rules=periodRules(1994);
    Recording powered(later,venue,model);powered.start(SessionChoice{});
    powered.act(Command::steering,1,Json::array({-1,2}));
    for (int i=0;i<400;++i) powered.step();
    auto restored=Recording::restore(later,venue,model,powered.snapshot());
    same(powered,restored);
    const auto& v=restored.weekend().race().vehicle(1);
    require(v.rack.mode==2 && v.engine.setup().steeringAssist,"Powered steering lost on replay.");
    std::cout<<"Garage, dry and wet setup recall, grid lock, classification and live steering replay verified.\n";
}

void formation(TrainingGround& ground,const fs::path& tracks) {
    auto config=defaultsFor(Mode::Championship);config.laps=3;config.seed=1967;
    config.reliability="off";config.weather="dry";
    auto c=Career::create(config);auto spec=*c.nextSession(tracks);
    auto track=ground.survey(spec);auto model=ground.drivers();
    SessionChoice start;start.seat=0;start.formation=true;
    start.launch[0]=LaunchPlan{0,4250,45};start.launch[1]=LaunchPlan{2,5750,55};
    Recording race(spec,track,model);
    race.draft=Recording::Draft{start,true};
    race.checkpoint(c);
    auto copy=Recording::resume(*c.nextSession(tracks),track,model);
    same(race,copy);
    require(copy.draft && copy.draft->timedRain && choice(copy.draft->selection)==choice(start),"Pre-grid plan lost.");
    auto bad=choice(start);bad["start"].at(1).at(1).at(1)=3001;
    reject([&]{(void)choice(bad);},"invalid launch speed");
    auto previous=choice(start);previous.as_object().erase("start");
    require(choice(choice(previous))==previous && !choice(previous).gridSequence,"Old start format changed.");
    race.start(start);
    auto& weekend=race.weekend();auto& field=weekend.race();
    auto boxes=field.cars;
    const auto initial=field.vehicle(0).engine.state.fuel;
    int end=weekend.formationEnd();
    require(weekend.forming() && end>1410 && weekend.countdown()==360,"Formation clock missing.");
    auto first=weekend.report().grid[0],last=weekend.report().grid[5];
    for (int n=0;n<120;++n) race.step();
    require(field.cars[first].speed>1 && field.cars[last].speed==0,"Formation release did not stagger the cars.");
    for (int n=120;n<720;++n) race.step();
    race.checkpoint(c);copy=Recording::resume(*c.nextSession(tracks),track,model);same(race,copy);
    for (int n=720;n<end;++n) {race.step();copy.step();}
    same(race,copy);
    require(!weekend.forming() && weekend.formationTick()==end && !field.ticks() &&
            field.elapsed==0 && weekend.countdown()==360,"Warm-up advanced the Grand Prix clock.");
    for (int i=0;i<6;++i) {
        auto& car=field.cars[i];auto& box=boxes[i];
        require(car.x==box.x && car.y==box.y && car.heading==box.heading && !car.speed,"Lost the starting box.");
        auto& tyres=field.vehicle(i).wheels.state;
        require(std::abs(tyres.tyreAge-1)<1e-6 && tyres.tyres[0].tread[0].temperature>40,"Tyres stayed cold.");
    }
    const auto& safe=field.vehicle(0).wheels.state.tyres[0].tread[0];
    const auto& attack=field.vehicle(1).wheels.state.tyres[0].tread[0];
    require(std::abs(initial-field.vehicle(0).engine.state.fuel-.28)<1e-6 &&
            attack.temperature>safe.temperature && attack.wear>safe.wear,"Formation style did not reach the tyres or tank.");
    for (int t=0;t<210;++t) race.step(Input{.7});
    require(field.cars[0].rpm>field.cars[1].rpm && field.elapsed==0,"Throttle did not reach the staging motor.");
    race.checkpoint(c);copy=Recording::resume(*c.nextSession(tracks),track,model);same(race,copy);
    for(int t=0;t<540;++t) {race.step(Input{1});copy.step(Input{1});}
    same(race,copy);
    require(field.elapsed>3 && field.cars[0].speed>1,"Manual car did not leave the line.");
    std::cout<<"Warm-up "<<end<<" ticks, dry fuel "<<initial-field.vehicle(0).engine.state.fuel
             <<", replay and manual lights passed.\n";
}
void blackFlags(TrainingGround& ground,const fs::path& tracks) {
    auto settings=defaultsFor(Mode::Championship);
    settings.laps=3;settings.seed=1967;settings.reliability="off";settings.weather="dry";
    auto c=Career::create(settings);auto spec=*c.nextSession(tracks);
    auto track=ground.survey(spec);auto model=ground.drivers();
    Recording rec(spec,track,model);
    SessionChoice choice;choice.seat=0;
    rec.start(choice);
    require(!rec.act(Command::blackFlag,0,4),"Could black-flag a driver during the countdown.");
    while (!rec.weekend().race().ticks()) rec.step(Input{1});
    require(rec.act(Command::blackFlag,0,4) && !rec.act(Command::blackFlag,0,4),"Opponent flag replay.");
    require(rec.act(Command::blackFlag,0,0) && !rec.act(Command::acknowledgeFlag,1) &&
            rec.act(Command::acknowledgeFlag,0) && !rec.act(Command::acknowledgeFlag,0),"Manual flag acknowledgement.");
    rec.checkpoint(c);
    auto replay=Recording::resume(*c.nextSession(tracks),track,model);
    same(rec,replay);
    auto& w=replay.weekend();
    require(w.race().live()->director.stewards[0].boxRequested,"Checkpoint lost the manual return request.");
    replay.act(Command::seat,0,Json{});
    bool boxed=false;
    for (int t=0;t<120*350 && !w.done();++t) {
        replay.step();
        boxed|=w.pits().visits[4].has_value();
        if (w.race().cars[4].retired && w.race().cars[0].retired) break;
    }
    require(boxed && w.race().live()->entries[4].reason=="Disqualified" &&
            w.race().live()->entries[0].reason=="Disqualified","Black flags did not direct the cars to the garage.");
    std::cout<<"Two recorded black flags, one human request, resume and return to the pits passed.\n";
}
void service(TrainingGround& ground,const fs::path& tracks) {
    auto settings=defaultsFor(Mode::Championship);settings.laps=3;settings.seed=1967;
    settings.reliability="off";settings.weather="dry";
    auto c=Career::create(settings);auto spec=*c.nextSession(tracks);
    auto track=ground.survey(spec);auto model=ground.drivers();
    Recording race(spec,track,model);
    SessionChoice start;
    for (auto& plan:start.strategy.plans) plan={{0,TyreCompound::soft,2},{1,TyreCompound::hard,5,lowTyrePressure,{},1}};
    race.start(start);
    race.act(Command::meet,0,int(office::Meeting::reassure));
    race.act(Command::talk,1);
    race.act(Command::order,0,orders({1,1,drivers::Tactic::defend,false}));
    race.act(Command::radio,1,int(office::RadioCall::calm));
    race.act(Command::pitPlan,0,stops(Strategy{{1,TyreCompound::hard,5,lowTyrePressure,{},1}}));
    for (int t=0;t<12000 && !race.weekend().done();++t) {
        auto& visits=race.weekend().pits().visits;
        if ((visits[0] && visits[0]->phase==PitVisit::Phase::service) || (visits[1] && visits[1]->phase==PitVisit::Phase::service)) break;
        race.step();
    }
    require(!race.weekend().done() && (race.weekend().pits().visits[0] || race.weekend().pits().visits[1]),"Service stop missing.");
    race.act(Command::ignition,0,1);race.act(Command::engine,1,0);
    race.checkpoint(c);
    auto saved=Json::parse(c.document().dump());
    auto resumed=Career::load(saved);auto next=*resumed.nextSession(tracks);
    auto copy=Recording::resume(next,track,model);
    same(race,copy);
    std::cout<<"Resumed a live service at "<<copy.inputs().size()<<" ticks.\n";
    race.drive();copy.drive();
    same(race,copy);
    require(!copy.weekend().pits().history[0].empty() && !copy.weekend().pits().history[1].empty(),"Lost pit receipts.");
    resumed.submit(next,copy.weekend().result());c.submit(spec,race.weekend().result());
    require(c.document()==resumed.document(),"Interrupted and uninterrupted classifications differ.");
}
void iron(TrainingGround& ground,const fs::path& tracks) {
    auto options=defaultsFor(Mode::GP1);options.ironman=true;options.seed=1967;
    auto c=Career::create(options);auto spec=*c.nextSession(tracks);
    auto track=ground.survey(spec);auto model=ground.drivers();
    Recording first(spec,track,model);
    SessionChoice race;race.strategy.delegate=true;
    first.start(race);
    for (int n=0;n<902;++n) first.step();
    first.checkpoint(c);
    auto copy=Career::load(Json::parse(c.document().dump()));
    reject([&]{restart(copy);},"Ironman rewind");
    auto again=*copy.nextSession(tracks);auto replay=Recording::resume(again,track,model);
    same(first,replay);
    first.drive();replay.drive();same(first,replay);
    c.submit(spec,first.weekend().result());copy.submit(again,replay.weekend().result());
    require(c.document()==copy.document() && copy.nextSession()->checkpoint.is_null(),"Ironman support race changed on resume.");
}
}
int main(int argc,char** argv) try {
    require(argc>=3,"Supply native asset root and isolated home.");
    fs::path root=argv[1],tracks=root/"circuits";
    auto folder=fs::path(argv[2])/("journal-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    TrainingGround g(drivers::loadModel(root/"Adelaide.dfai",root/"data"));
    tapes();
    auto config=defaultsFor(Mode::Championship);config.laps=3;config.seed=1967;config.reliability="off";
    practice(Career::create(config),g,tracks,folder/"season");
    weekendSetup(g,tracks);
    formation(g,tracks);service(g,tracks);iron(g,tracks);blackFlags(g,tracks);
    if (argc>=4) practice(Career::open(fs::path(argv[3])/"legacy-gp1-opening-season.json"),g,tracks,folder/"gp1");
    std::cout<<"Checkpoint identity, input integrity, live strategy, pit service and Ironman heat recovery passed.\n";
    return 0;
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
