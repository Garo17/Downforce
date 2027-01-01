#include "window.hpp"
#include "capture.hpp"
#include "driver_ui_internal.hpp"
#include "grid_networks.hpp"
#include <algorithm>
#include <chrono>
#include <fstream>
#include <iostream>
#include <thread>

namespace {
using namespace df;
using namespace df::ui;
using namespace df::ui::driver_desk;
using namespace df::desktop;
using namespace std::chrono_literals;

void check(bool good,std::string_view message) {
    if (!good) throw std::runtime_error(std::string(message));
}
struct Review {
    Window& window;
    Front& front;
    fs::path folder;
    std::ofstream log;
    void draw(std::string_view photo={}) {
        front.render(width,height);
        gl::check("driver sheets");
        check(front.error.empty(),front.page+" / "+front.error);
        if (!photo.empty()) {
            capturePng(folder/(std::string(photo)+".png"),width,height);
            log<<photo<<"  /  "<<front.page<<"  /  "<<front.b.links.size()<<" controls\n"<<std::flush;
        }
        window.flip();
    }
    void press(int key) {
        front.key(key);
        front.held[key]=false;
    }
    void click(std::string_view id) {
        log<<"Action "<<id<<"\n"<<std::flush;
        const auto link=std::ranges::find(front.b.links,id,&Link::id);
        check(link!=front.b.links.end(),"Missing control "+std::string(id)+" on "+front.page);
        const auto bounds=link->bounds;
        check(bounds.w>0 && bounds.h>0 && front.b.action({bounds.cx(),bounds.cy()})==id,"Inaccessible control "+std::string(id));
        front.click(width,height,int(bounds.cx()),int(bounds.cy()));
        draw();
    }
    void load(int key,std::string_view page,std::string_view picture,int year) {
        if (front.recording) front.suspend();
        front.go("garage");draw();press(key);
        const auto deadline=std::chrono::steady_clock::now()+150s;
        while (front.busy() && std::chrono::steady_clock::now()<deadline) {
            std::this_thread::sleep_for(25ms);
            front.tick(0);
        }
        check(!front.busy()&&front.error.empty(),"Survey failed "+front.error);
        draw(picture);
        check(front.page==page && front.recording && run(front).spec().year==year && !run(front).started(),"Wrong exhibition route");
    }
    void race(int key,std::string_view page) {
        press(VK_ESCAPE);draw();
        check(front.page=="weekend","From the pre-grid page, Esc must return to the weekend.");
        press('R');
        check(front.page=="live" && run(front).started() && run(front).report().run==Run::race,
              "R did not start the race: "+front.error);
        draw();press(key);draw();
        check(front.page==page&&front.paused,"The live shortcut did not open a paused sheet.");
    }
    void replay(bool runState=true) {
        auto& source=*front.recording;
        const auto& w=source.weekend();
        auto restored=journal::Recording::restore(w.spec(),std::make_shared<PreparedTrack>(w.venue()),front.ground.drivers(),source.snapshot());
        if (runState) check(journal::runState(w)==journal::runState(restored.weekend()),"Journal physical replay differs.");
        check(w.fitted().setup==restored.weekend().fitted().setup,"Fitted setup changed on journal replay.");
        check(restored.commands().size()==source.commands().size(),"Journal lost commands.");
    }
};
}

int main(int argc,char** argv) try {
    check(argc==3,"Usage: driver-ui-tests ASSET_ROOT CAPTURE_DIR. Set an isolated DOWNFORCE_HOME first.");
    check(GetEnvironmentVariableW(L"DOWNFORCE_HOME",nullptr,0)>0,"Set an isolated DOWNFORCE_HOME before the review.");
    const auto assets=fs::absolute(argv[1]),frames=fs::absolute(argv[2]);
    fs::create_directories(frames);
    auto home=storage::homeDirectory();
    auto model=drivers::loadModel(assets/"Adelaide.dfai",assets/"data");
    Window window(GetModuleHandleW(nullptr),true);
    Front front(assets,home,model,true,true);
    front.founder.laps=10;front.founder.weather="showers";
    for (size_t i=0;i<front.circuits.size();++i)
        if (front.circuits[i].stem()=="Goldstone") {front.loadTrack(i);break;}
    Review review{window,front,frames,std::ofstream(frames/"test.log")};
    const auto& simulation=front;
    const auto meet=[&]() -> const Weekend& {return simulation.recording->weekend();};

    review.load(VK_END,"driver-fitness","Stint test",1986);
    check(meet().condition(0).impairment>0 && meet().condition(1).impairment==0,"Fitness fixture did not load.");
    review.click("fitness-2-0");review.click("fitness-0-1");
    review.race(VK_END,"driver-fitness");
    review.click("fitness-0-0");review.click("fitness-drink-0");
    check(meet().condition(0).size==2 && meet().condition(1).size==0 &&
          meet().condition(0).swallowed==.1 && meet().report().orders[0].pace==0,"Fitness orders did not reach race state.");
    review.draw("Driver fitness");review.replay();

    review.load(VK_INSERT,"driver-mind","Pressure test",1988);
    check(meet().team().mind(0).mood()=="Under pressure" && meet().team().mind(1).mood()=="Frustrated","Wrong pressure scenario.");
    review.race(VK_INSERT,"driver-mind");
    review.click("mind-calm-0");review.click("mind-focus-1");
    check(meet().team().mind(0).call==office::RadioCall::calm && meet().team().mind(1).call==office::RadioCall::focus,
          "Radio calls failed.");
    review.draw("Driver psychology");review.replay();
    review.click("mind-quiet-0");
    check(meet().team().mind(0).call==office::RadioCall::quiet,"Clearing driver radio failed.");

    review.load(VK_PRIOR,"driver-team","Rivalry test",1989);review.race(VK_PRIOR,"driver-team");
    review.click("team-yield-0");
    check(meet().team().signal(0)=="refuse_yield" && !front.recording->commands().back().accepted,"The player could not read the swap refusal.");
    review.draw("Order refused");
    review.click("team-talk-0");review.click("team-loan-0");
    check(meet().team().loan()==0 && meet().team().talked(0),"Loan should follow a successful talk.");
    review.draw("Team relations");review.replay();

    review.load(VK_NEXT,"driver-politics","Team politics",1991);
    review.click("politics-equal-0");review.click("politics-title-0");review.click("politics-reassure-1");
    review.draw("Driver meetings");
    review.race(VK_NEXT,"driver-politics");
    check(meet().team().leader()==-1 && meet().team().priority()==0 && meet().team().meeting(1)==office::Meeting::reassure,
          "The sporting decision was lost at the grid.");
    review.draw("Title challenge");
    review.click("driver-team");review.click("team-hold-0");review.click("driver-politics");
    check(meet().team().verdict(0)=="broken","Contradictory order did not break title backing.");
    review.draw("Broken agreement");review.replay();

    review.load('U',"driver-crew","Pit crew",1995);
    review.click("crew-mode-careful");
    check(front.plan.strategy.crew && front.plan.strategy.crew->mode==0,"Draft crew mode did not change.");
    review.click("crew-mode-normal");
    review.race('8',"driver-crew");
    check(meet().pits().staffed()&&meet().pits().crew[0].mode==1,"Pit crews did not reach the grid.");
    int activeJam=-1;
    bool queued=false,revealed=false;
    for (int tick=0;tick<36000&&!meet().done();++tick) {
        front.recording->step();
        const auto& lane=meet().pits();
        for (int i=0;i<2;i++) if (const auto& visit=lane.visits[i]) {
            if (visit->wait>0) queued=true;
            if (visit->jam.corner>=0) for (const auto& stop:lane.crew[0].history)
                if (stop.car==i && stop.lap==visit->stop.lap && stop.revealed && !stop.done) revealed=true;
            if (visit->jam.pending) activeJam=i;
        }
        if (activeJam>=0 || (revealed&&queued)) break;
    }
    review.log<<"Crew service window "<<meet().race().ticks()<<" ticks, "<<meet().pits().crew[0].history.size()
              <<" booked, jam car "<<activeJam<<", queue "<<queued<<", correction "<<revealed<<"\n"<<std::flush;
    review.draw("Crew delay");
    check(!meet().pits().crew[0].history.empty(),"No real stop booked.");
    if (activeJam>=0) review.click("crew-jam-keep-"+std::to_string(activeJam));
    if (!meet().done()) {
        review.click("crew-mode-attack");
        check(meet().pits().crew[0].mode==2,"Live crew mode did not change.");
    }
    review.replay();
    check(queued&&revealed,"The crew demonstration did not show both a correction and a queue.");

    review.load('P',"driver-strategy","Strategy grid",1996);
    check(meet().spec().laps==6 && front.plan.strategy.plans[1].at(1).lap==2,"Missing two-stop demonstration.");
    review.race('7',"driver-strategy");
    for (int tick=0;tick<1320;++tick) front.recording->step();
    review.draw("Strategy live");
    int choice=-1;
    for (int i=0;i<2;++i) if (const auto call=meet().advice(i);call&&call->call=="EXTEND") {choice=i;break;}
    check(choice>=0,"The forecast offered no useful extension.");
    auto untouched=meet().pits().target(1-choice,6);
    review.click("strategy-live-"+std::to_string(choice));
    check(meet().pits().target(choice,6)==3 && meet().pits().target(1-choice,6)==untouched,"Accepting a pit call changed the wrong plan.");
    review.draw("Split stops");review.replay();

    review.load('P',"driver-strategy",{},1996);
    review.click("strategy-live-1");
    check(front.plan.strategy.plans[1].at(1).lap==3 && front.plan.strategy.plans[0].at(1).lap==2,
          "A draft strategist call changed the wrong plan.");
    review.race('7',"driver-strategy");
    check(meet().pits().target(1,6)==3 && meet().pits().target(0,6)==2,"Draft pit order did not reach the racing weekend.");
    review.replay();

    review.load(VK_NEXT,"driver-politics",{},1991);
    review.click("politics-equal-0");review.click("politics-title-0");
    review.press(VK_ESCAPE);review.draw();
    review.click("practice");review.click("start");
    review.press(VK_END);review.draw();
    check(front.page=="driver-fitness"&&front.paused && meet().report().run==Run::practice &&
          std::ranges::find(front.b.links,"fitness-drink-0",&Link::id)==front.b.links.end(),"Practice must use inspection-only fitness.");
    review.press(VK_ESCAPE);review.draw();
    review.click("end-practice");review.click("continue");
    review.press('R');review.draw();
    check(front.page=="live" && meet().team().priority()==0,"Title backing did not survive the practice handoff.");
    for (int tick=0;tick<481;++tick) front.recording->step();
    review.press(VK_NEXT);review.draw();
    review.click("politics-reassure-1");
    check(meet().team().meeting(1)==office::Meeting::reassure,"A live private meeting failed.");
    review.replay();

    const auto engineer=[&](int i) -> const Json& {return meet().fitted().setup["office"]["engineers"].at(i);};
    review.load('9',"driver-engineers","Race engineers",1993);
    check(engineer(0).value("uid",-1)==0 && engineer(1).value("uid",-1)==1,"Wrong demonstration engineering assignment.");
    review.click("engineers-swap");
    check(engineer(0).value("uid",-1)==1 && engineer(1).value("uid",-1)==0 && engineer(0).value("chemistry",0.)==.46 &&
          engineer(1).value("chemistry",0.)==.57,"Engineering roles or chemistry did not swap.");
    review.click("engineers-use-0");
    check(front.plan.strategy.plans[0].front().pressure==Pressure{18.5,18.5,17,17} &&
          front.plan.strategy.plans[1].front().pressure==lowTyrePressure,"Engineer assigned the pressure to the wrong car.");
    review.draw("New pairing");review.replay();
    review.race('9',"driver-engineers");
    check(engineer(0).value("uid",-1)==1 && meet().race().vehicle(0).wheels.setup.tyres.coldPressure==Pressure{18.5,18.5,17,17},
          "Swapped engineer or their pressure recommendation did not reach the real grid.");
    review.draw("Pace advice");
    check(std::ranges::find(front.b.links,"engineers-use-0",&Link::id)==front.b.links.end(),
          "Supersoft life must be expressed in laps when making a pace call.");
    const auto pit=meet().pits().plans[1];
    review.click("engineers-use-1");
    check(meet().report().orders[1].pace==2 && journal::stops(meet().pits().plans[1])==journal::stops(pit) &&
          meet().report().orders[0].pace==1,"Engineer pace action changed the wrong car or pit plan.");
    review.replay();

    review.load('9',"driver-engineers",{},1993);
    review.click("engineers-swap");review.press(VK_ESCAPE);review.draw();review.click("practice");
    review.press('9');review.draw();
    check(front.page=="driver-engineers","The garage did not reopen engineer advice for practice.");
    review.click("engineers-use-0");review.press(VK_ESCAPE);review.draw();review.click("start");
    check(meet().report().run==Run::practice && meet().race().vehicle(0).wheels.setup.tyres.coldPressure==Pressure{18.5,18.5,17,17} &&
          front.plan.strategy.plans[0].front().pressure==highTyrePressure,"The engineer's practice pressures leaked into the race plan.");
    for (int tick=0;tick<9000 && meet().race().vehicle(0).wheels.state.tyreAge<.53 && !meet().done();++tick)
        front.recording->step();
    check(meet().race().vehicle(0).wheels.state.tyreAge>=.5,"Practice did not reach an engineer's clean pressure sample.");
    review.draw();review.press('9');review.draw("Engineer practice");
    check(front.page=="driver-engineers" && front.paused &&
          std::ranges::find(front.b.links,"engineers-use-0",&Link::id)==front.b.links.end(),"The engineer changed a running practice session.");
    review.press(VK_ESCAPE);review.draw();review.click("end-practice");review.click("continue");
    review.press('9');review.draw();
    check(front.page=="driver-engineers","Engineers did not reopen for the next session.");
    if (std::ranges::find(front.b.links,"engineers-use-0",&Link::id)!=front.b.links.end()) review.click("engineers-use-0");
    review.replay();
    review.log<<"PASS seven garage routes, crew correction and queue, driver meetings, strategist and engineer orders, practice and journal replay\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
