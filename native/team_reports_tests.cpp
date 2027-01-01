#include "window.hpp"
#include "capture.hpp"
#include "broadcast.hpp"
#include "exhibition.hpp"
#include "factory.hpp"
#include "front.hpp"
#include "render.hpp"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>

namespace {
using namespace df;
using journal::Command;
namespace fs=std::filesystem;

void require(bool ok,std::string_view message) {
    if (!ok) throw std::runtime_error(std::string(message));
}

struct Review {
    ui::Front& app;
    desktop::Window& window;
    fs::path out;
    void frame(std::string_view image={}) {
        const auto limit=std::chrono::steady_clock::now()+std::chrono::minutes(2);
        while (app.busy()) {
            app.tick(0);
            require(std::chrono::steady_clock::now()<limit,"Race operation timed out");
            std::this_thread::sleep_for(std::chrono::milliseconds(3));
        }
        require(app.error.empty(),app.error);
        app.render(desktop::width,desktop::height);
        gl::check("Team report frame");
        require(app.error.empty(),app.error);
        if (!image.empty()) {
            const auto target=out/(std::string(image)+".png");
            if (!fs::exists(target)) desktop::capturePng(target,desktop::width,desktop::height);
        }
        window.flip();
    }
    void key(int code,std::string_view page) {
        app.key(code);app.held[code]=false;frame();
        require(app.page==page,"Key "+std::to_string(code)+" reached "+app.page+", expected "+std::string(page));
    }
    void click(std::string_view id,std::string_view page) {
        const auto link=std::ranges::find(app.b.links,id,&ui::Link::id);
        require(link!=app.b.links.end() && link->bounds.w>0,"Missing control "+std::string(id)+" on "+app.page);
        const auto box=link->bounds;
        require(app.b.action({box.cx(),box.cy()})==id,"Overlapping control "+std::string(id));
        app.click(desktop::width,desktop::height,int(box.cx()),int(box.cy()));frame();
        require(app.page==page,"Click "+std::string(id)+" reached "+app.page);
    }
    void advance(unsigned n) {
        for (unsigned i=0;i<n;++i) app.recording->step();
        frame();
    }
    bool control(std::string_view id) const {
        return std::ranges::find(app.b.links,id,&ui::Link::id)!=app.b.links.end();
    }
};

career::Career team() {
    auto options=career::defaultsFor(career::Mode::Quick);
    options.seed=331;options.laps=5;options.weather="dry";
    auto book=career::Career::create(options);
    factory::testSample(book,1,0);
    factory::buildTub(book,0,1,0);
    for (int seat=0;seat<2;++seat) {
        const auto roster=book.roster();
        if (std::ranges::any_of(roster,[&](const auto& driver){return driver.seat==seat;})) continue;
        const auto next=std::ranges::min_element(roster,{},[](const auto& driver){return driver.seat?1000:driver.asking;});
        require(next!=roster.end() && !next->seat,"No available driver");
        const auto offer=book.quote(seat,next->id,next->asking,0,1);
        require(book.sign(seat,next->id,offer.counter,0,1).accepted,"Driver rejected the quoted offer");
    }
    book.registerSeason();
    return book;
}

std::string read(const fs::path& path) {
    std::ifstream file(path,std::ios::binary);
    if (!file) throw std::runtime_error("Missing fixture "+path.string());
    return std::string(std::istreambuf_iterator<char>(file),{});
}

#ifdef DF_TEAM_REPORTS_BASELINE
void baseline(Review& r,const career::SessionSpec& spec,Venue venue,DriverModel model) {
    auto adjusted=spec;
    adjusted.qualifyingRequired=false;
    auto& f=r.app;
    f.recording=std::make_unique<journal::Recording>(adjusted,venue,model);
    auto& recording=*f.recording;
    f.go("weekend");
    r.frame("04-before-entry");r.key(VK_F9,"weekend");
    r.key(VK_F12,"weekend");r.frame("07-before-garage-ignition");
    SessionChoice choice;
    choice.run=Run::practice;
    choice.laps=1;
    recording.start(choice);
    f.go("live");
    recording.view.camera=1;
    r.advance(810);
    r.frame("01-before-chassis");
    r.key(VK_BACK,"live");
    r.key(VK_F9,"wall-hardware");
    require(f.selection==8,"F9 baseline didn't open the ignition pane");
    r.frame("02-before-combustion");
    r.key(VK_ESCAPE,"wall");r.key(VK_ESCAPE,"live");
    r.key(VK_F12,"wall-hardware");r.frame("03-before-ignition");
    recording.act(Command::mixture,0,2);
    recording.act(Command::ignition,0,-1);
    const auto live=recording.snapshot();
    std::ofstream(r.out/"old-live.json")<<live.dump();
    recording.act(Command::practiceEnd);
    choice.run=Run::race;
    recording.start(choice);
    const auto after=recording.snapshot();
    require(recording.weekend().race().vehicle(0).engine.setup().mixtureTrim==0,"Old trim persisted between runs");
    std::ofstream(r.out/"old-transition.json")<<after.dump();
    f.go("live");r.advance(1210);
    r.key(VK_F12,"wall-hardware");r.frame("08-before-retirement");
    std::cout<<"Captured the previous C++ build and its live and later-outing journals.\n";
}
#else
void restoreOld(const fs::path& out,career::SessionSpec spec,Venue venue,DriverModel model) {
    if (!fs::exists(out/"old-live.json")) return;
    spec.qualifyingRequired=false;
    for (const auto file:{"old-live.json","old-transition.json"}) {
        const auto original=Json::parse(read(out/file));
        auto restored=journal::Recording::restore(spec,venue,model,original);
        require(restored.snapshot()==original,"Historical journal changed");
    }
    std::cout<<"Restored and reproduced both previous-build journals.\n";
}

void fuelEffects(career::SessionSpec spec,Venue venue,DriverModel model) {
    spec.qualifyingRequired=false;
    journal::Recording standard(spec,venue,model),adjusted(spec,venue,model);
    adjusted.act(Command::combustionTrim,0,Json::array({2,-2}));
    SessionChoice practice;
    practice.run=Run::practice;practice.laps=1;
    standard.start(practice);adjusted.start(practice);
    for (int tick=0;tick<1800;++tick) {standard.step();adjusted.step();}
    const auto& a=standard.weekend().race().vehicle(0).engine.state;
    const auto& b=adjusted.weekend().race().vehicle(0).engine.state;
    require(b.fuel<a.fuel && b.combustion && b.combustion->fuel==1.06,
            "Enriching a timed car did not increase its simulated fuel use.");
    require(b.life.kilometres!=a.life.kilometres,"Spark and fuel trims left the same driving performance.");
    std::cout<<"After 15 s of practice: standard tank "<<a.fuel<<", enriched tank "<<b.fuel
             <<", combustion fuel multiplier "<<b.combustion->fuel<<'\n';
}

void ignitionCosts(career::SessionSpec spec) {
    const auto initial=*factory::inspectIgnitionWorkshop(spec,0);
    require(!initial.allowed[1] && !initial.allowed[3] && !initial.allowed[4],"Factory charged for fresh, unchanged ignition stock.");
    factory::serviceIgnitionWorkshop(spec,0,factory::IgnitionWork::cold);
    auto& pool=spec.setup["factory"]["engines"];
    auto& plug=pool["units"].at(0).at(0)["ignition"]["plugs"].at(3);
    plug["damage"]=.23;plug["wear"]=.25;plug["fouling"]=.33;plug["misses"]=8;
    pool["units"].at(0).at(0)["ignition"]["wiring"]=.27;
    factory::serviceIgnitionWorkshop(spec,0,factory::IgnitionWork::electrics);
    auto quote=*factory::inspectIgnitionWorkshop(spec,0);
    require(quote.engine.ignition.wiring==0. && quote.engine.ignition.plugs[3].wear==.25 &&
            quote.funds==initial.funds-1200 && quote.minutes==initial.minutes-30,"Renewing electrics damaged or replaced the plugs.");
    factory::serviceIgnitionWorkshop(spec,0,factory::IgnitionWork::plugs);
    quote=*factory::inspectIgnitionWorkshop(spec,0);
    const auto& renewed=quote.engine.ignition.plugs[3];
    require(renewed.damage==.23 && renewed.wear==0. && renewed.fouling==0. && renewed.misses==0 &&
            quote.engine.plugGrade==0 && quote.funds==initial.funds-1500 && quote.minutes==initial.minutes-40,
            "A billed plug replacement changed the bore or grade.");
    require(factory::startingEngine(spec,0,factory::SessionRole::qualifying)->plugGrade==0,"Serviced serial was silently switched out.");
    pool["funds"].at(0)=299;
    require(!factory::inspectIgnitionWorkshop(spec,1)->allowed[0],"The second car ignored the shared budget.");
    pool["funds"].at(0)=300;pool["minutes"].at(0)=9;
    require(!factory::inspectIgnitionWorkshop(spec,1)->allowed[0],"Preparation time was ignored.");
    pool["minutes"].at(0)=10;
    require(factory::inspectIgnitionWorkshop(spec,1)->allowed[0],"Exact workshop allowance was refused.");
    pool["away"]=Json::array({initial.serial});
    const auto unavailable=*factory::inspectIgnitionWorkshop(spec,0);
    require(std::ranges::none_of(unavailable.allowed,[](bool choice){return choice;}),"The workshop serviced a serial away for rebuild.");
    Repairs electrics;
    electrics.set(unsigned(Work::electrics));
    require(repairTime(electrics)==10,"Race ignition electrics service should take ten seconds.");
}

void stockWorkshop(Venue venue,DriverModel model) {
    const auto spec=exhibition(*venue->course.physics->circuit,1967,331,3,"dry");
    require(!spec.setup.contains("factory"),"Expected a weekend without a career engine register");
    journal::Recording run(spec,venue,model);
    SessionChoice choice;
    choice.run=Run::practice;choice.laps=1;
    run.start(choice);
    for (int i=0;i<900;++i) run.step();
    run.act(Command::practiceEnd);
    const auto& w=run.weekend();
    const auto quote=*factory::inspectIgnitionWorkshop(w.fitted(),0,&w.race());
    require(quote.allowed[4] && quote.funds==24000 && quote.minutes==360,"Standalone workshop lost actual practice wear");
    run.act(Command::ignitionWorkshop,0,int(factory::IgnitionWork::electrics));
    run.act(Command::ignitionWorkshop,1,int(factory::IgnitionWork::hot));
    const auto cp=run.snapshot();
    auto reopened=journal::Recording::restore(spec,venue,model,cp);
    const auto fresh=*factory::inspectIgnitionWorkshop(reopened.weekend().fitted(),0);
    require(fresh.funds==22800 && fresh.minutes==330 && fresh.engine.ignition.coil==0.,
            "Standalone reload lost ignition work or its shared budget");
    choice.run=Run::race;
    reopened.start(choice);
    require(reopened.weekend().race().vehicle(1).engine.setup().plugGrade==2,
            "Standalone race lost the serviced plug grade");

    auto disabled=spec;
    disabled.reliability="off";
    journal::Recording trial(disabled,venue,model);
    trial.act(Command::faultTrial,0,true);
    trial.start(choice);
    const auto& race=trial.weekend().race();
    require(std::ranges::all_of(career::carOrder,[&race](int i){return race.vehicle(i).engine.setup().failures;}),
            "An explicitly requested Fault Trial retained the damage-off engine settings.");
}

void flows(Review& r,const career::SessionSpec& spec,Venue venue,DriverModel model,bool repairBefore) {
    auto& f=r.app;
    restoreOld(r.out,spec,venue,model);
    fuelEffects(spec,venue,model);
    ignitionCosts(spec);
    stockWorkshop(venue,model);
    f.go("weekend");
    r.frame("04-after-entry");
    r.key(VK_F12,"wall-ignition");
    const auto inspection=[&f](int driver) {
        return *factory::inspectIgnitionWorkshop(f.recording->weekend().fitted(),driver);
    };
    const auto base=inspection(0);
    require(!r.control("spark-electrics-0"),"Fresh ignition leads should not need renewal");
    r.click("spark-cold-0","wall-ignition");
    r.click("spark-hot-1","wall-ignition");
    r.click("spark-hot-1","wall-ignition");
    require(inspection(0).engine.plugGrade==0 && inspection(1).engine.plugGrade==2 &&
            inspection(0).funds==base.funds-600 && inspection(1).minutes==base.minutes-20,
            "Plug grades did not debit the two cars' shared allocation exactly once each");
    r.frame("07-after-garage-ignition");
    r.key(VK_ESCAPE,"weekend");r.key(VK_ESCAPE,"calendar");
    f.startWork(0);r.frame();
    require(f.page=="weekend" && inspection(0).engine.plugGrade==0 && inspection(1).engine.plugGrade==2 &&
            inspection(0).funds==base.funds-600 && inspection(1).minutes==base.minutes-20,
            "Reopening the garage lost plug orders or charged them twice");
    r.key(VK_F9,"wall-combustion");
    r.frame("04-after-entry-f9");
    r.click("comb-mixture-0-up","wall-combustion");
    r.click("comb-ignition-0-down","wall-combustion");
    require(f.recording->weekend().combustionTrims(0)==std::array{1,-1},"Entry trims are not persistent");
    r.key(VK_ESCAPE,"weekend");
    r.key('P',"weekend");r.key('U',"run-setup");
    r.key(VK_F9,"wall-combustion");
    require(!r.control("comb-map-1-0"),"Timed setup allowed a race fuel map");
    r.click("comb-mixture-1-down","wall-combustion");
    r.key(VK_ESCAPE,"run-setup");
    r.key(VK_ESCAPE,"weekend");
    r.key('B',"race-plan");r.key(VK_F9,"wall-combustion");
    r.click("comb-map-1-0","wall-combustion");
    r.key(VK_ESCAPE,"race-plan");
    r.click("fuel-size","race-plan");
    r.key(VK_RETURN,"weekend");
    require(f.plan.strategy.mixtures[1]==0,"Race-plan map was not applied");
    r.key(VK_RETURN,"live");
    require(f.recording->weekend().race().vehicle(0).engine.setup().mixtureTrim==1,"Practice lost garage trim");
    require(f.recording->weekend().race().vehicle(0).engine.setup().plugGrade==0 &&
            f.recording->weekend().race().vehicle(1).engine.setup().plugGrade==2,"Purchased grades did not reach the actual engines");
    r.advance(810);
    const auto tick=f.recording->weekend().clocks();
    r.key(VK_BACK,"wall-chassis");r.frame("01-after-chassis");
    f.tick(.1);
    require(f.recording->weekend().clocks()==tick,"Chassis report advanced the clock");
    require(f.recording->weekend().race().vehicle(0).flex->peak>0.,"No real strain gauge data");
    r.key(VK_BACK,"live");
    r.key(VK_F9,"wall-combustion");r.frame("02-after-combustion");
    r.click("comb-mixture-0-up","wall-combustion");
    require(!r.control("comb-mixture-0-up"),"Fuel trim can exceed +6%");
    require(f.recording->weekend().race().vehicle(0).engine.setup().mixtureTrim==2,"Live trim missed the engine");
    r.key(VK_ESCAPE,"live");
    r.key(VK_TAB,"live");
    r.key(VK_BACK,"wall-chassis");r.key(VK_ESCAPE,"live");
    r.key(VK_F12,"wall-ignition");r.click("spark-cylinder-0-4","wall-ignition");
    require(!r.control("spark-cold-0") && !r.control("spark-retire-0"),"Timed ignition report offered garage service or race retirement");
    r.frame("03-after-ignition");
    r.key(VK_ESCAPE,"live");r.key('X',"result");
    r.key(VK_F9,"wall-combustion");
    require(!r.control("comb-mixture-0-down"),"Classified session still accepted trim");
    r.key(VK_ESCAPE,"result");r.key(VK_RETURN,"weekend");
    r.key(VK_F12,"wall-ignition");
    const auto used=inspection(0);
    require(used.engine.ignition.coil>0. && r.control("spark-electrics-0"),"The garage did not see the fitted coil wear from practice");
    r.click("spark-electrics-0","wall-ignition");
    const auto renewed=inspection(0);
    require(renewed.engine.ignition.coil==0. && renewed.engine.ignition.distributor==0. && renewed.engine.ignition.wiring==0. &&
            renewed.funds==used.funds-900 && renewed.minutes==used.minutes-20 && !r.control("spark-electrics-0"),
            "Ignition electrics were not renewed at the quoted price and preparation time");
    r.key(VK_ESCAPE,"weekend");
    r.key(VK_ESCAPE,"calendar");
    f.startWork(0);r.frame();
    require(f.page=="weekend" && f.recording->weekend().combustionTrims(0)==std::array{2,-1} &&
            f.recording->weekend().combustionTrims(1)==std::array{-1,0},"Rolling checkpoint lost independent trims");
    r.key(VK_RETURN,"live");
    require(f.recording->weekend().report().run==Run::qualifying,"Did not reach qualifying");
    r.advance(810);
    r.key(VK_BACK,"wall-chassis");r.frame("05-after-qualifying");
    r.key(VK_ESCAPE,"live");
    r.key(VK_RETURN,"result");r.key(VK_RETURN,"weekend");
    r.click("fault-trial","weekend");
    r.key(VK_RETURN,"live");
    const auto& w=f.recording->weekend();
    require(w.report().run==Run::race && w.faultTrial(),"Fault Trial did not reach the grid");
    require(w.race().vehicle(0).engine.state.ignition.plugs[3].wear==.93 &&
            w.race().vehicle(0).engine.state.ignition.plugs[3].fouling==.62 &&
            w.race().vehicle(0).engine.state.electrical.belt==1. && w.race().vehicle(0).rack.wear>=.78 &&
            w.race().vehicle(1).engine.state.delivery.wear>=.88 && w.race().vehicle(1).engine.state.hydraulics.leak>=.55 &&
            w.race().live()->entries[0].health.fault && w.race().live()->entries[1].health.fault,"Fault Trial hardware incomplete");
    require(w.race().vehicle(0).engine.setup().ignitionTrim==-1 && w.race().vehicle(1).engine.setup().fuelMap==0 &&
            w.race().vehicle(1).engine.setup().mixtureTrim==-1,"Race lost its two-car engine setup");
    r.key(VK_F12,"wall-ignition");
    require(!r.control("spark-retire-1"),"F12 could withdraw a car before lights out");
    r.key(VK_ESCAPE,"live");
    r.advance(2440);
    const auto& plug=w.race().vehicle(0).engine.state.ignition.plugs[3];
    require(plug.misses>0 && plug.fouling>0.,"Weak cylinder was not throwing live misfires");
    std::cout<<"Trial cylinder 4 recorded "<<plug.misses<<" missed firings, wear "<<plug.wear<<", carbon "<<plug.fouling<<'\n';
    r.key(VK_F12,"wall-ignition");r.click("spark-cylinder-0-4","wall-ignition");r.frame("06-after-fault-trial");
    r.click("spark-plugs-0","race-plan");
    const auto booked=[&w] {
        return std::ranges::any_of(w.pits().plans[0],[](const auto& stop){return stop.repairs.test(unsigned(Work::plugs));});
    };
    require(!booked(),"Unapplied ignition service leaked into pit orders");
    r.key(VK_ESCAPE,"wall");
    r.key(VK_F11,"wall-hardware");
    require(f.selection==6,"F11 did not reach hydraulic telemetry from the wall");
    r.key('8',"wall-hardware");
    r.click("hydraulics1","wall-hardware");
    require(w.race().vehicle(1).engine.setup().hydraulicMode==1,"Conserve order did not reach the manual hydraulic circuit");
    r.key(VK_ESCAPE,"wall");
    r.key(VK_BACK,"wall-chassis");r.key(VK_BACK,"wall");r.key(VK_ESCAPE,"live");
    r.key(VK_F9,"wall-combustion");
    r.click("comb-map-1-2","wall-combustion");
    r.click("comb-ignition-1-up","wall-combustion");
    require(w.race().vehicle(1).engine.setup().fuelMap==2 && w.race().vehicle(1).engine.setup().ignitionTrim==1,
            "Race fuel and spark did not reach Car 08's engine");
    r.key(VK_ESCAPE,"live");
    auto draftLater=[&r] {
        r.key(VK_F12,"wall-ignition");
        r.click("spark-plugs-0","race-plan");
        r.key(VK_RIGHT,"race-plan");
        r.click("tyre1","race-plan");
    };
    draftLater();
    if (repairBefore) {
        require(!r.control("repair-this-lap"),"Before build already contains Repair This Lap.");
        r.frame("10-before-repair-this-lap");
        return;
    }
    r.click("repair-this-lap","race-plan");
    r.frame("10-after-repair-this-lap-tyre-life");
    r.key(VK_ESCAPE,"wall");
    draftLater();
    r.click("fuel3","race-plan");
    r.frame("11-repair-this-lap-control");
    r.click("repair-this-lap","race-plan");
    r.frame("11-repair-this-lap-moved");
    r.key(VK_RETURN,"wall");
    require(booked(),"Apply Plan did not send the ignition job to the pit crew");
    require(!w.pits().delegate,"Applying explicit repairs left automatic service free to replace the requested work.");
    const auto scheduled=w.pits().plans[0];
    require(scheduled.size()>=2 && scheduled[0].lap+1==scheduled[1].lap &&
            !scheduled[0].compound && scheduled[0].fuel==0 && repairTime(scheduled[0].repairs)==6 &&
            scheduled[1].compound==TyreCompound::soft && scheduled[1].fuel==5 && scheduled[1].repairs.none(),
            "Repair This Lap changed a later tyre stop or its work instead of moving the booked plug job.");
    r.key(VK_ESCAPE,"live");
    r.key(VK_F12,"wall-ignition");
    r.click("spark-retire-1","wall-ignition");
    require(bool(f.confirmAction) && !w.race().cars[1].retired,"Retirement acted before the confirmation");
    r.frame("08-after-confirm-retirement");
    r.key(VK_ESCAPE,"wall-ignition");
    require(!f.confirmAction && !w.race().cars[1].retired,"Cancel retired car 08");
    r.click("spark-retire-1","wall-ignition");r.key(VK_RETURN,"wall-ignition");
    require(w.race().cars[1].retired && !w.race().cars[0].retired && w.report().timing[1].reason=="Team withdrawal" &&
            !r.control("spark-retire-1"),"Confirmed retirement did not affect exactly car 08");
    r.frame("09-after-team-withdrawal");
    r.key(VK_ESCAPE,"live");
    const auto before=f.recording->snapshot();
    r.key(VK_ESCAPE,"calendar");
    f.startWork(0);r.frame();
    require(f.page=="live" && f.recording->snapshot()["state"]==before["state"] &&
            f.recording->weekend().race().cars[1].retired && inspection(0).serial==base.serial,
            "Race journal did not restore retirement and the serviced engine state");
    require(f.recording->weekend().pits().plans[0][0].save()==scheduled[0].save() &&
            f.recording->weekend().pits().plans[0][1].save()==scheduled[1].save(),"Reload lost the moved repair or later tyre stop.");
    const auto& resumed=f.recording->weekend();
    const auto repaired=[&resumed] {
        return std::ranges::any_of(resumed.pits().history[0],[](const auto& receipt) {
            return receipt.stop.repairs.test(unsigned(Work::plugs)) && receipt.repairSeconds==6.;
        });
    };
    for (int step=0;step<15000 && !resumed.done() && !repaired();++step) f.recording->step();
    const auto& repairedPlug=resumed.race().vehicle(0).engine.state.ignition.plugs[3];
    require(repaired() && repairedPlug.wear<.2 && repairedPlug.fouling<.2,
            "The crew did not complete the moved 6-second plug service and renew the running hardware.");
    r.key(VK_RETURN,"result");
    const auto& classified=f.recording->weekend().result();
    require(classified.reasons[1]=="Team withdrawal","Classification discarded the requested withdrawal.");
    const auto& season=f.book->season()["engine_stock"]["pool"];
    const auto& serial=season["units"].at(0).at(0);
    require(!season.contains("ignition_pins") && serial["serial"].as_string()==base.serial &&
            serial["ignition"]["grade"].get<int>()==0 && std::ranges::any_of(serial["history"].as_array(),[](const auto& entry) {
                return entry.as_string().find("Electrics  /  £900  20m")!=std::string::npos;
            }),"Season engine register lost the serviced serial, grade or billed workshop history");
    std::cout<<"The workshop billed £1500 and 40 minutes for two grade changes and one electrical service. "
             <<"Car 08's confirmed withdrawal was classified. A moved 6-second plug service and its separate tyre stop survived reload.\n";
    std::cout<<"F9, F12 and Backspace passed in pre-session, practice, qualifying, race and classification.\n";
}
#endif
} // namespace

int main(int argc,char** argv) try {
    require(argc==3 || (argc==4 && std::string_view(argv[3])=="--repair-before"),
            "team-reports-tests <asset directory> <capture directory> [--repair-before]");
    const auto assets=fs::absolute(argv[1]),out=fs::absolute(argv[2]);
    wchar_t configured[32768]{};
    const DWORD length=GetEnvironmentVariableW(L"DOWNFORCE_HOME",configured,DWORD(std::size(configured)));
    require(length>0 && length<std::size(configured),"Supply a fresh DOWNFORCE_HOME under the test job");
    const fs::path home(configured);
    require(home.is_absolute() && home==fs::canonical(home) && home.parent_path()==fs::canonical(out) && fs::is_empty(home),
            "Use an empty home directly under the test job");
    auto book=team();
    auto spec=*book.nextSession(assets/"circuits",home);
    auto model=drivers::loadModel(assets/"Adelaide.dfai",assets/"data");
    auto window=desktop::Window(GetModuleHandleW(nullptr),true);
    auto renderer=Renderer(assets/"Adelaide.dfpack");
    ui::Front app(assets,home,model,true,true);
    ui::engine(app)=&renderer;
    auto venue=app.ground.survey(spec);
    Review review{app,window,out};
#ifdef DF_TEAM_REPORTS_BASELINE
    baseline(review,spec,venue,model);
#else
    app.file=std::make_unique<storage::RollingFile>(home,storage::Shelf::career);
    app.file->create(book);
    app.book=std::move(book);
    app.landing();
    app.startWork(0);
    review.frame();
    require(app.page=="weekend","Could not enter the real career weekend");
    flows(review,spec,venue,model,argc==4);
#endif
    return 0;
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
