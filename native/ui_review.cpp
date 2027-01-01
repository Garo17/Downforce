#include "window.hpp"
#include "capture.hpp"
#include "ui_review.hpp"
#include "demo.hpp"
#include "hud.hpp"
#include "factory.hpp"
#include "inspection.hpp"
#include "works_ui.hpp"
#include <algorithm>
#include <cmath>
#include <fstream>

namespace df::desktop {
namespace fs=std::filesystem;
namespace {
void check(bool ok,std::string message) {
    if (!ok) throw std::runtime_error(std::move(message));
}
struct Script {
    Window& window;
    fs::path folder;
    ui::Front& f;
    std::ofstream& log;
    void draw(std::string image={}) {
        f.render(width,height);
        gl::check("UI scene");
        if (!image.empty()) {
            capturePng(folder/(image+".png"),width,height);
            log<<image<<"   /   "<<f.page<<"   /   "<<f.b.links.size()<<" controls\n"<<std::flush;
        }
        if (!f.error.empty()) {
            capturePng(folder/"error.png",width,height);
            throw std::runtime_error(f.page+" - "+f.error);
        }
        window.flip();
    }
    void page(std::string_view expected) {
        check(f.page==expected,"Expected "+std::string(expected)+", reached "+f.page+". "+f.error);
    }
    void settle() {
        const auto deadline=std::chrono::steady_clock::now()+std::chrono::minutes(10);
        while (f.busy() && std::chrono::steady_clock::now()<deadline) {
            std::this_thread::sleep_for(std::chrono::milliseconds(5));
            f.tick(0);
        }
        check(!f.busy(),"Race operation timed out.");
        draw();
    }
    void key(int k) {
        log<<"  "<<f.page<<" key "<<k<<"\n"<<std::flush;
        f.key(k);
        f.held.at(k)=false;
        settle();
    }
    void click(std::string id) {
        log<<"  "<<f.page<<" click "<<id<<"\n"<<std::flush;
        auto it=std::ranges::find(f.b.links,id,&ui::Link::id);
        check(it!=f.b.links.end(),"Missing control "+id+" in "+f.page);
        auto box=it->bounds;
        check(box.w>0 && box.h>0 && f.b.action({box.cx(),box.cy()})==id,"Unreachable control "+id);
        f.click(width,height,int(box.cx()),int(box.cy()));
        settle();
    }
};

void checkFinalAgreement(Window& window,const fs::path& assets,const fs::path& home,
                         const fs::path& folder,DriverModel model,std::ofstream& log) {
    auto config=career::defaultsFor(career::Mode::Championship);
    config.seed=1967;config.laps=1;config.weather="dry";config.reliability="off";
    auto spec=*career::Career::create(config).nextSession(assets/"circuits");
    spec.setup["exhibition"]=true;
    ui::Front f(assets,home,std::move(model),false,true);
    Script s{window,folder,f,log};
    f.recording=std::make_unique<journal::Recording>(spec,f.ground.survey(spec),f.ground.drivers());
    f.plan.gridSequence=false;
    f.launchSession();
    f.tick(tickSeconds);
    const auto& w=f.recording->weekend();
    const auto& race=w.race();
    const int lender=race.cars[0].position<race.cars[1].position?0:1;
    check(f.recording->order(lender,OrderField::tactic,int(drivers::Tactic::yield),true),"Could not lend the place.");
    while (!w.done() && f.error.empty() && race.elapsed<200) f.tick(.1);
    check(w.complete() && f.page=="result" && f.finalRadio,"The classification dropped the teammate's reply.");
    auto& radio=f.raceAudio.radio();
    const auto* call=radio.active();
    check(call && call->number==lender+7 && call->role==RadioRole::driver &&
          call->text.ends_with("WE HAD A DEAL."),"The wrong final radio call played.");
    const auto bank=RadioBank::load(assets/"data"/"radio_clips.npz");
    check(!bank->prepare(*call)->recording.empty(),"The final radio call has no playable recording.");
    s.draw("final-radio");
    s.key('H');s.page("result-damage");
    f.updateSound(.1);
    check(f.finalRadio && radio.active(),"Opening the damage report interrupted the final reply.");
    for (int i=0;i<50 && f.finalRadio;++i) f.updateSound(.2);
    check(!f.finalRadio && !radio.active(),"The final radio reply did not clear after playback.");
    f.close();
}
}
void review(Window& window,const fs::path& root,const fs::path& folder,DriverModel model,const fs::path& reference) {
    fs::create_directories(folder);
    std::ofstream log(folder/"ui.log");
    auto home=folder/("test-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    fs::create_directories(home);
    ui::Front app(root,home,model,true,true);
    Script s{window,folder,app,log};
    s.draw("garage");
    {
        Renderer renderer(root/"Adelaide.dfpack");
        ui::engine(app)=&renderer;
        s.click("demo");s.page("demo");s.draw("demo-grid");
        auto& show=ui::demo(app);
        const auto& race=show.simulation->race();
        check(!app.paused && !app.recording && race.cars.size()==26 && race.lapCount()==5 &&
              race.settings().track->circuit->adelaide && app.spectating() && app.b.links.empty(),
              "Demo did not start the full Adelaide race in spectator mode.");
        for (int i=0;i<26;++i) {
            const auto& car=race.vehicle(i);
            check(car.engine.spec.year==1989 && car.setup.df89 && race.cars[i].number==i+7 &&
                  !renderer.entry(i+7).name.empty(),"Missing 1989 Adelaide car.");
        }
        for (int key:{'P','B','T','7','V','X'}) s.key(key);
        s.key(VK_TAB);s.key(VK_F5);s.key(VK_RETURN);s.page("demo");
        check(!app.recording && !app.paused && app.b.links.empty(),"Demo allowed driving or team controls.");
        const auto& camera=show.camera;
        const auto start=camera;
        s.key(VK_SPACE);
        auto fly=[&](int key) {app.key(key);app.tick(.1);app.held[key]=false;};
        auto distance=[&]{return std::hypot(camera.x-start.x,camera.y-start.y,camera.z-start.z);};
        fly('W');check(distance()>2,"Forward flight failed.");
        fly('S');check(distance()<1.e-6,"Backward flight failed.");
        fly('A');check(distance()>2,"Left strafe failed.");
        fly('D');check(distance()<1.e-6,"Right strafe failed.");
        fly('Q');check(camera.z<start.z-2,"Descent failed.");
        fly('E');check(distance()<1.e-6,"Ascent failed.");
        app.key(VK_SHIFT);fly('E');app.held[VK_SHIFT]=false;
        ui::lookFreeCamera(app,32,112);
        check(camera.z>start.z+9 && camera.pitch<start.pitch && camera.yaw!=start.yaw && race.ticks()==0,
              "Fast flight or mouse look failed while paused.");
        s.key(VK_SPACE);s.draw("demo-above");
        s.key('R');check(distance()<1.e-6,"Camera did not return to the grid.");
        const auto route=race.settings().track->circuit->baseRoute();
        const auto heading=route[1]-route.back();
        const auto along=heading*(1/heading.length());
        const auto eye=route.front()-along*187+along.right()*13.;
        const auto target=route.front()-along*172+along.right()*18.4;
        const auto direction=target-eye;
        show.camera={eye.x,eye.y,race.settings().track->circuit->heightAt(eye.x,eye.y)+3.1,
                     std::atan2(direction.y,direction.x),-.15};
        s.draw("garage-rounds");
        show.camera=start;
        for (int i=0;i<102;++i) app.tick(.1);
        s.key('R');s.draw("demo-racing");
        const auto freeView=renderer.microphone();
        const auto cameraTick=race.ticks();
        check(renderer.aircraftPosition(race).has_value(),"No broadcast helicopter in the free-camera scene.");
        s.key(VK_F3);s.draw("demo-aircraft");
        const auto aircraftView=renderer.microphone();
        check(show.cameraMode==ui::DemoCamera::alongside && aircraftView!=freeView,
              "F3 did not cut alongside the demo helicopter.");
        app.key(VK_F3,true);
        check(show.cameraMode==ui::DemoCamera::alongside,"Holding F3 changed the demo camera.");
        s.key(VK_F3);s.draw("demo-helicopter-feed");
        check(show.cameraMode==ui::DemoCamera::feed && renderer.microphone()!=aircraftView,
              "F3 did not switch to the demo helicopter's live feed.");
        s.key(VK_F3);
        check(show.cameraMode==ui::DemoCamera::alongside && renderer.microphone()==aircraftView,
              "F3 did not return alongside the demo helicopter.");
        s.key('R');
        check(show.cameraMode==ui::DemoCamera::free && renderer.microphone()==freeView && race.ticks()==cameraTick,
              "Returning to the demo free camera changed the view or race clock.");
        bool service=false;
        for (int i=0;i<12000 && app.spectating();++i) {
            app.tick(.1);
            if (!app.error.empty()) throw std::runtime_error(app.error);
            const auto& pit=show.simulation->pit(0);
            if (!service && pit.phase==research::PitPhase::service && pit.timer>=2.) {
                const auto& car=race.cars[0];
                const auto c=std::cos(car.heading),sn=std::sin(car.heading);
                show.camera={car.x-6*c+5*sn,car.y-6*sn-5*c,car.z+3.6,car.heading+.70,-.38};
                s.draw("demo-service");
                service=true;
            }
        }
        s.page("demo-result");s.draw("demo-result");
        check(service && !app.spectating() && app.b.links.size()==2,"Demo service or return controls missing.");
        for (const auto& driver:show.result->drivers) {
            log<<"  demo car "<<driver.number<<" laps "<<driver.laps.size()<<" stops "<<driver.pit.stops
               <<" rejoins "<<driver.pit.rejoined<<" place "<<driver.classifiedPosition<<"\n";
            check(driver.classifiedPosition && driver.laps.size()==5 && driver.pit.stops==1 && driver.pit.rejoined==1,
                  "Expected five laps, one pit service and a rejoin for every Adelaide entry.");
        }
        ui::engine(app)=nullptr;
    }
    s.key(VK_RETURN);s.page("garage");
    check(!app.book && !app.recording && !app.states.contains("demo") && app.circuit.name=="Goldstone",
          "Demo changed the garage or created a championship.");
    app.issue("campaign");s.page("charter");s.draw();s.key(VK_ESCAPE);s.page("found");
    s.key(VK_ESCAPE);s.page("garage");
    s.key(VK_F10);s.page("graphics");s.draw("graphics");
    s.key('3');s.click("pit-outfit2");s.draw("ultra");
    std::string display,pit;
    std::ifstream(home/"graphics.txt")>>display;
    std::ifstream(home/"pit_crew.txt")>>pit;
    check(display=="Ultra" && pit=="schoolgirls","Quality and crew settings not persisted.");
    s.key('1');s.key('4');s.key(VK_ESCAPE);s.page("garage");
    s.key('J');s.page("inspect");s.draw("workshop");
    s.key('W');s.key('W');s.draw("comparison");
    auto& study=app.state<ui::Inspection>("inspection");
    check(study.selection==2 && study.cars[0].wing.stage==2 && !study.cars[1].wing.stage,
          "Inspection did not compare the 1968 wings against the bare car.");
    s.key(VK_RIGHT);s.key(VK_UP);s.key(VK_OEM_PLUS);
    check(study.zoom>1 && study.tilt==26 && study.angle==169,"Inspection rotation and zoom failed.");
    ui::inspectionMouse(app,WM_RBUTTONDOWN,{640,305},MK_RBUTTON);
    ui::inspectionMouse(app,WM_MOUSEMOVE,{680,310},MK_RBUTTON);
    ui::inspectionMouse(app,WM_RBUTTONUP,{680,310},0);
    check(study.pan.x>0,"Right drag did not pan the view.");
    s.key('R');s.key('T');s.draw("inspection-side");s.key(VK_ESCAPE);
    {
        ui::Front formula(root,home/"formula",model,true,true);
        Script bench{window,folder,formula,log};
        bench.draw();bench.key('F');bench.page("ground");bench.click("year-1982");
        bench.key('8');bench.click("floor-ride2");bench.key('7');bench.draw("ground-effect");
        bench.key(VK_F2);bench.page("brakes");bench.key('2');bench.key('8');bench.key('3');
        bench.draw("brake-presets");bench.key('7');bench.key(VK_RETURN);bench.page("ground");
        check(ui::worksExhibition(formula,0).wheels.brakes.pressure==110 &&
              ui::worksExhibition(formula,1).wheels.brakes.frontDuct==5,"Two brake presets were not fitted.");
        bench.key('S');bench.page("suspension");bench.key('3');bench.key('C');bench.key('8');bench.key('1');
        bench.key(VK_DOWN);bench.key(VK_RIGHT);bench.draw("spring-presets");
        bench.key('J');bench.key('T');bench.key('3');bench.draw("spring-pair");
        auto& view=formula.state<ui::Inspection>("inspection");
        const auto& front=view.cars[0].wheels.suspension.front;
        const auto& rear=view.cars[1].wheels.suspension.rear;
        check(front.spring==85 && front.height==26 && rear.height==54 && rear.spring==60,
              "1982 suspension presets no longer match the setup desk.");
        for (auto loads:view.aero) log<<"  tunnel + wings   "<<loads.front+loads.rear<<" N   "<<loads.drag<<" N drag\n";
        const auto measured=[&](int i,int down,int drag) {
            const auto& loads=view.aero[i];
            return std::lround(loads.front+loads.rear)==down && std::lround(loads.drag)==drag;
        };
        check(std::lround(view.cars[0].spec.peakHorsepower())==670 && measured(0,5872,596) && measured(1,4935,623),
              "1982 peak power or settled bench readings differ from the original game.");
        bench.key(VK_ESCAPE);bench.key('L');bench.page("geometry");
        bench.key('3');bench.key('7');bench.key('2');
        for (int i=0;i<3;++i) bench.key('D');
        bench.key(VK_DOWN);bench.key(VK_DOWN);bench.draw("alignment-presets");
        bench.key('J');bench.key('3');bench.draw("alignment-pair");
        check(view.aligned && view.steer==15 && view.cars[0].wheels.suspension.geometry &&
              view.cars[1].wheels.suspension.geometry && view.cars[0].wheels.suspension.geometry->caster==600 &&
              view.cars[1].wheels.suspension.geometry->caster==800,"Draft caster or wheel angles differ from 1982.");
        bench.key('T');bench.key('T');bench.draw("caster-pair");
        bench.key('Z');bench.key('T');bench.key('T');bench.draw("toe-pair");
        bench.key(VK_ESCAPE);bench.key(VK_RETURN);bench.page("ground");
        bench.key('J');bench.page("inspect");bench.draw("wing-car");
        check(view.aligned && view.cars[0].wheels.suspension.front.height==26 &&
              view.cars[1].wheels.suspension.rear.height==54,"Era inspection lost the committed suspension.");
        bench.key('U');check(view.under,"Inverted ground effect view unavailable.");bench.draw("underfloor");
        bench.key('J');bench.page("ground");bench.key(VK_ESCAPE);bench.page("garage");
        bench.key(VK_RIGHT);bench.key('D');bench.page("demo");
        check(ui::demo(formula).simulation->race().cars.size()==26 && !formula.recording &&
              ui::worksExhibition(formula,0).spec.year==1982,
              "Demo failed to isolate the selected garage formula.");
        bench.key(VK_ESCAPE);bench.page("garage");
        check(!formula.states.contains("demo") && formula.circuit.name=="Mizuki","Leaving Demo changed the selected track.");
        formula.close();
    }
    s.key('A');s.page("guide");s.draw("guide");
    s.key(VK_RIGHT);check(app.circuit.name=="Mizuki","Next track failed.");
    s.key('3');s.page("live");
    const auto& selected=app.recording->weekend().spec();
    check(selected.track=="Mizuki" && selected.laps==3 && selected.year==1968 && !app.recording->weekend().pits().owesStop(0) &&
          (selected.weather=="dry" || selected.weather=="DRY"),"Circuit guide launched the wrong exhibition.");
    s.key(VK_ESCAPE);s.page("garage");s.key('A');s.page("guide");
    s.key(VK_LEFT);s.key(VK_ESCAPE);s.page("garage");
    for (size_t n=0;n<app.circuits.size();++n) {
        if (app.circuits[n].stem()=="Adelaide_1995") {app.loadTrack(n);break;}
    }
    check(app.circuit.adelaide,"Adelaide not offered.");
    s.draw("adelaide");
    s.key('6');check(app.requested==ui::Return::attack,"Adelaide attack driver unreachable.");
    s.key('7');check(app.requested==ui::Return::pair,"Adelaide two-car race unreachable.");
    s.key('8');check(app.requested==ui::Return::watch,"Adelaide exhibition unreachable.");
    s.key('0');check(app.requested==ui::Return::sprint,"Adelaide driving grid unreachable.");
    app.requested=ui::Return::none;app.loadTrack(0);
    s.key('B');s.page("sound");s.draw("sound");
    s.key('T');s.draw("tune");s.click("level1");
    check(app.soundLab.geometry().redlineRpm==12000,"Engine slider failed.");
    s.key('R');s.key('T');s.key('U');s.draw("turbo");
    s.key('C');s.key('I');s.key(VK_SPACE);
    for (int i=0;i<155;++i) app.updateSound(.04);
    check(app.soundLab.turbo()==SoundLabTurbo::large && app.soundLab.turboOnly() && app.soundLab.boostBar()>1.0 &&
          std::abs(app.soundLab.pressure()*2.4-app.soundLab.boostBar())<1e-8,
          "Turbo pressure did not build.");
    s.draw("turbo-history");
    s.key('0');s.key('U');s.key('1');s.key('F');
    check(app.soundLab.fitted() && app.soundLab.fitted()->family==EngineFamily::i4,"Lab motor not fitted.");
    s.key('F');s.key('6');s.key('H');app.updateSound(.016);
    check(!app.soundLab.fitted() && app.soundLab.rpm()==6000,"Engine hold or restore failed.");
    s.key('H');s.key('M');s.key('C');
    for (int i=0;i<100;++i) app.updateSound(.033);
    s.draw("engine-sweep");s.key('M');
    for (int i=1;i<13;++i) {
        s.key(VK_TAB);s.draw("sound"+std::to_string(i));
        check(int(app.soundLab.tab())==i,"Sound test selection failed.");
        s.key('3');app.updateSound(.1);
        check(app.soundLab.looping() && app.soundLab.preset()==2,"Test loop selection failed.");
        s.key('V');s.key('R');s.key(VK_SPACE);
        check(!app.soundLab.running(),"Test stop failed.");
    }
    s.key(VK_ESCAPE);s.page("garage");
    s.key('K');s.page("found");s.draw("found");
    s.key(VK_F4);s.page("charter");s.draw("charter");
    s.key('2');check(app.founder.ironman,"Ironman selection lost.");
    s.key(VK_RIGHT);s.key(VK_DOWN);s.key(VK_ESCAPE);s.page("found");
    s.click("name");
    for (auto c:std::wstring_view(L"Test Team")) app.character(c);
    s.key(VK_RETURN);
    s.click("paint1");s.click("origin1");s.click("laps1");s.click("showers");
    s.key(VK_RETURN);s.page("office");s.draw("quick");
    s.key('J');s.page("inspect");s.draw("quick-inspection");s.key(VK_ESCAPE);s.page("office");
    check(app.book && app.book->teams().front()=="Test Team" && app.book->raceDistance()==1,"Career options lost.");
    s.key(VK_F12);s.page("files");s.key('S');s.draw("files");
    s.click("restore0");s.key(VK_RETURN);s.page("office");
    s.key(VK_ESCAPE);s.page("garage");
    app.issue("campaign");s.page("office");s.draw();
    check(app.book && app.book->teams().front()=="Test Team","The campaign switch ignored the existing career.");
    s.key(VK_ESCAPE);s.page("garage");
    s.key('C');s.page("new-season");s.draw("championship");
    s.click("showers");s.click("off");s.click("laps3");s.key(VK_RETURN);s.page("calendar");s.draw("calendar");
    s.key(VK_RETURN);s.page("weekend");s.draw("weekend");
    s.key('S');s.page("suspension");s.click("frontspring+");s.draw("weekend-suspension");
    s.key('J');s.page("inspect");s.key('T');s.key('3');s.draw("suspension-compare");s.key('J');s.page("suspension");
    s.key('L');s.page("geometry");s.click("front_toe+");s.key('D');s.draw("weekend-geometry");
    s.key('J');s.page("inspect");
    check(study.aligned && study.steer==5 && study.angle==90,"Draft alignment lost at inspection.");
    s.key('3');s.draw("geometry-compare");s.key('D');s.key('Z');s.key('T');s.key('T');s.draw("caster");
    s.key(VK_ESCAPE);s.page("geometry");
    s.key(VK_RETURN);s.page("weekend");
    s.key(VK_HOME);s.page("steering");s.click("rack-ratio00");s.draw("weekend-steering");
    s.key(VK_ESCAPE);s.page("weekend");
    s.key(VK_F2);s.page("brakes");s.click("bias+");s.draw("weekend-brakes");s.key(VK_RETURN);s.page("weekend");
    s.key(VK_F5);s.page("starts");s.click("grid-0bite+");s.click("grid-1bite+");s.key(VK_ESCAPE);
    s.page("weekend");
    const auto firstBite=app.plan.launch[0]->bite,secondBite=app.plan.launch[1]->bite;
    s.key(VK_F3);s.page("gears");s.key('G');s.key('D');s.key(VK_OEM_MINUS);s.draw("weekend-gears");
    s.key(VK_RETURN);s.page("weekend");
    auto fitted=factory::fit(app.recording->weekend().fitted(),0);
    check(fitted.engine.gearbox && app.plan.launch[0]->bite==fitted.engine.gearbox->bite &&
          app.plan.launch[0]->bite<firstBite && app.plan.launch[1]->bite==secondBite,
          "Clutch change must update only the affected starting order.");
    check(fitted.rack.index==0 && fitted.wheels.suspension.geometry,"Rack or chassis adjustment missing.");
    s.key('B');s.page("race-plan");s.draw("race-plan");
    s.key('I');s.page("run-tyres");s.draw("pre-store");s.key(VK_ESCAPE);s.page("race-plan");
    s.click("add-stop");s.click("tyre3");s.click("psi0+");s.click("fuel-size");s.draw("one-stop");
    s.key('W');s.page("wall-repairs");s.click("work2");s.draw("wall-repairs");s.key(VK_RETURN);
    s.key(VK_RETURN);s.page("weekend");
    auto& planned=app.plan.strategy.plans[0];
    check(planned.size()==2 && planned.back().pressure[0]==18.5 && planned.back().repairs[2] &&
          planned.back().compound==TyreCompound::wet,"Stint changes lost.");
    auto proposed=journal::choice(app.plan);
    s.key(VK_ESCAPE);s.page("calendar");s.key(VK_RETURN);s.page("weekend");
    check(proposed==journal::choice(app.plan),"Suspending before a timed session lost the race plan.");
    auto restoredSetup=factory::fit(app.recording->weekend().fitted(),0);
    check(restoredSetup.rack.index==0 && restoredSetup.wheels.brakes.bias==fitted.wheels.brakes.bias &&
          restoredSetup.engine.gearbox->count==fitted.engine.gearbox->count,"Suspending lost the car setup.");
    s.key('P');s.click("rain");s.key('8');s.key('U');s.page("run-setup");s.key('8');
    s.click("bottle2");s.click("run-pace2");s.click("pressure2");s.draw("run-setup");
    s.key('I');s.page("run-tyres");s.click("serial10");s.key('R');s.click("serial11");s.key(VK_RETURN);
    s.page("run-setup");s.key(VK_RETURN);s.key(VK_RETURN);s.page("live");
    check(app.recording->weekend().stock().fitted[1]==11 &&
          app.recording->weekend().stock().sets[1][10].reserve==Run::race &&
          app.recording->weekend().condition(1).size==2 &&
          app.recording->weekend().race().vehicle(1).wheels.setup.tyres.coldPressure==highTyrePressure,
          "Selected tyre and bottle did not reach practice.");
    app.held['W']=true;
    for (int i=0;i<39;++i) app.tick(1./12);
    app.held['W']=false;
    s.draw("practice");
    check(app.recording->weekend().choice().seat==1 && app.recording->inputs().size()==390,"Player could not practise.");
    auto before=app.recording->snapshot();
    s.key(VK_ESCAPE);s.page("calendar");s.key(VK_ESCAPE);s.key('C');s.key(VK_RETURN);
    s.page("live");check(app.paused && app.recording->snapshot()==before,"Reopened practice differs.");
    check(app.plan.strategy.plans[0].size()==2 && app.timedRain && app.plan.set[1]==11,
          "Reopening the practice journal discarded weekend settings.");
    s.key('X');s.page("result");s.key(VK_RETURN);s.page("weekend");
    s.key('Q');s.key('U');s.key('8');s.click("departure2");s.key(VK_RETURN);s.key(VK_RETURN);
    check(app.recording->weekend().choice().release[1]==2,"Late release ignored.");
    s.key(VK_RETURN);s.page("result");s.draw("qualifying");
    s.key(VK_RETURN);s.key('0');s.key('R');s.key('U');s.draw("pre-race");
    s.key('S');s.page("run-setup");s.key(VK_HOME);s.page("steering");s.draw("weekend-locked");
    s.key(VK_ESCAPE);s.page("run-setup");
    s.key(VK_F5);s.page("starts");s.click("grid-0style0");s.click("grid-1style2");
    s.click("grid-1rpm+");s.click("grid-1bite+");s.click("grid-formation");s.draw("launch-board");
    s.key(VK_ESCAPE);s.page("run-setup");
    s.key(VK_RETURN);s.key(VK_RETURN);s.page("live");
    for(int n=0;n<60;++n) app.tick(.1);
    s.draw("formation");
    check(app.recording->weekend().formationTick()==720,"Missing formation lap.");
    s.key(VK_F5);s.page("starts");s.click("grid-1rpm+");s.draw("warm-up");s.key(VK_ESCAPE);
    auto warm=app.recording->snapshot();
    const auto warmRpm=app.plan.launch[1]->rpm;
    check(warmRpm==5500,"Warm-up rev change ignored.");
    s.key(VK_ESCAPE);s.page("calendar");s.key(VK_RETURN);s.page("live");
    check(app.recording->snapshot()==warm,"Warm-up journal changed on re-opening.");
    check(app.recording->weekend().race().vehicle(1).engine.state.launch.plan.rpm==warmRpm,
          "Launch order did not reach the engine after reopening.");
    s.key(VK_SPACE);
    app.recording->view.rate=16;
    while (app.recording->weekend().forming() && !app.paused && app.page=="live") app.tick(.1);
    check(app.recording->weekend().countdown()==360 && app.recording->view.rate==1,
          "Accelerated warm-up carried time into the start lights.");
    app.recording->view.rate=16;
    app.tick(.5);
    for (int i=0;i<15;++i) app.tick(.1);
    check(app.recording->weekend().countdown()==120,"The start lights ran faster than real time.");
    app.recording->view.rate=1;
    s.draw("lights");
    for (int i=0;i<150;++i) {
        try {app.tick(1./15);app.updateSound(1./15);}
        catch (const std::exception& e) {
            throw std::runtime_error("On the grid at frame "+std::to_string(i)+" - "+e.what());
        }
    }
    s.key('R');check(app.raceAudio.radio().channel()==7,"No 07 radio channel.");
    s.draw("timing");
    s.key('T');s.page("wall");s.draw("wall");s.key('7');s.click("pace0");s.click("mixture0");s.click("oil-save");
    check(!app.recording->weekend().pits().delegate && app.recording->weekend().report().orders[0].pace==0,
          "Pace control did not take priority.");
    s.key(VK_INSERT);s.page("wall-people");s.draw("radio-desk");s.key(VK_ESCAPE);
    s.key('G');s.page("wall-track");s.draw("weather");s.key('2');s.draw("surface");s.key('3');
    s.draw("temperature");s.key('4');s.draw("marshal-map");s.key(VK_ESCAPE);
    s.key(VK_F8);s.page("wall-hardware");
    for(int n=0;n<14;++n) {
        if (n==8) {
            s.click("report-wall-ignition");s.page("wall-ignition");
            s.click("spark-cylinder-0-4");
            const auto& plug=app.recording->weekend().race().vehicle(0).engine.state.ignition.plugs[3];
            check(std::isfinite(plug.temperature) && plug.wear>=0 && plug.fouling>=0,"Invalid cylinder telemetry.");
            s.draw("systems8");s.key(VK_ESCAPE);s.page("wall-hardware");
            s.key(VK_F9);s.page("wall-combustion");s.draw("systems-combustion");
            s.key(VK_ESCAPE);s.page("wall-hardware");
            continue;
        }
        s.click("report"+std::to_string(n));s.draw("systems"+std::to_string(n));
        if(n==1)s.click("mode0");
        if(n==4)s.click("bite+");
        if(n==5)s.click("pump1");
    }
    const auto& device=app.recording->weekend().race().vehicle(0).engine.setup();
    check(device.pumpMode==1 && device.engineMode==0 && device.gearbox &&
          device.gearbox->bite==fitted.engine.gearbox->bite+5,
          "Telemetry edits ignored.");
    s.key(VK_ESCAPE);s.key('B');s.page("race-plan");s.draw("live-plan");s.click("now");s.click("tyre3");
    s.key('I');s.click("serial10");s.key(VK_RETURN);s.key(VK_RETURN);s.page("wall");
    check(!app.recording->weekend().pits().plans[0].empty() &&
          app.recording->weekend().pits().plans[0].at(0).set==10,"Wet stop did not reach pit lane.");
    s.key(VK_ESCAPE);s.page("live");auto orders=app.recording->snapshot();
    s.key(VK_ESCAPE);s.page("calendar");s.key(VK_RETURN);s.page("live");
    check(orders==app.recording->snapshot(),"Team or pit orders changed after replay.");
    s.key(VK_SPACE);bool served=false;
    for(int tick=0;tick<1810 && app.page=="live";++tick) {
        app.tick(.05);
        if(app.page=="wall"){s.draw();s.click("resolve1");s.key(VK_ESCAPE);}
        if(!app.recording->weekend().pits().history[0].empty()){served=true;break;}
    }
    check(served,"The first manual stop was never serviced.");
    s.draw();s.key('T');s.draw("receipt");s.key(VK_ESCAPE);
    s.key(VK_RETURN);s.page("result");s.draw("race-result");
    s.key('B');s.page("result-pits");s.draw("pit-report");
    check(std::ranges::any_of(app.b.links,[](const auto& link){return link.id=="receipt-0";}),
          "The result lost the completed stop.");
    auto& classified=const_cast<Weekend&>(app.recording->weekend());
    auto& stops=classified.pits().history[0];
    const auto actualStops=stops.size();
    const auto receipt=stops.back();
    stops.insert(stops.end(),8,receipt);
    s.draw();s.key(VK_RIGHT);
    check(app.offset==1 && std::ranges::any_of(app.b.links,[](const auto& link){return link.id=="receipt-8";}),
          "The pit ledger did not reach the next page of receipts.");
    stops.resize(actualStops);
    s.key('H');s.page("result-damage");s.draw("damage-report");
    auto& classifiedRace=classified.race();
    auto& logbook=*classifiedRace.live();
    const auto prior=logbook.mechanicalEvents().size();
    for (int n=0;n<8;++n) logbook.event(classifiedRace,0,LiveEvent::Kind::warning,"Mechanical report fixture");
    for (int n=0;n<2048;++n) logbook.event(classifiedRace,0,LiveEvent::Kind::radio,"Radio feed fixture");
    check(logbook.mechanicalEvents().size()==prior+8 &&
          logbook.mechanicalEvents()[prior].text=="Mechanical report fixture",
          "Rolling the race-control feed discarded the mechanic's log.");
    s.draw();s.key(VK_RIGHT);
    check(app.offset==1,"The damage report did not reach the next page of the mechanic's log.");
    s.key(VK_ESCAPE);s.page("result");
    s.key(VK_RETURN);s.page("calendar");
    check(app.book->rounds()==1 && !app.recording,"Race was not scored.");
    s.key('T');s.page("table");s.draw("standings");
    app.close();
    check(AudioPreferences::load(home/"Native"/"audio.txt").channel==7,"Radio selection did not persist.");
    checkFinalAgreement(window,root,home/"finish-radio",folder,model,log);
    if (!reference.empty()) for (auto name:{"opening-season","second-winter"}) {
        auto original=reference/("legacy-gp1-"+std::string(name)+".json");
        check(fs::exists(original),"Missing legacy UI fixture.");
        auto dir=home/name;
        fs::create_directories(dir);fs::copy_file(original,dir/"career.json");
        ui::Front legacy(root,dir,model,true,true);
        Script ref{window,folder,legacy,log};
        ref.draw();ref.key('K');ref.page("office");legacy.message.clear();
        ref.draw(legacy.book->winter()?"winter":"office");
        ref.key('J');ref.page("inspect");ref.draw(legacy.book->winter()?"winter-inspection":"gp1-inspection");
        ref.key(VK_ESCAPE);ref.page("office");
        legacy.close();
    }
    if (!reference.empty() && fs::exists(reference/"original-historical-heat-live.json")) {
        const auto dir=home/"original-heat";
        fs::create_directories(dir);
        const auto original=reference/"original-historical-heat-live.json";
        fs::copy_file(original,dir/"career.json");
        ui::Front early(root,dir,model,true,true);
        Script heat{window,folder,early,log};
        heat.draw();heat.key('K');heat.page("calendar");
        check(early.next && !early.next->checkpoint.is_null() && !early.book->founded(),"Interrupted heat missing.");
        heat.key(VK_RETURN);heat.draw("heat-convert");
        check(early.confirmAction && early.confirmText.find("office")!=std::string::npos,
              "The original heat's return destination was not offered.");
        heat.key(VK_ESCAPE);
        check(!early.confirmAction && !early.book->founded(),"Cancelling a conversion advanced the career.");
        heat.key(VK_RETURN);heat.key(VK_RETURN);heat.page("office");
        check(early.book->founded() && early.book->year()==1967 && early.book->rounds()==0,
              "The interrupted historical season did not return to the office in 1967.");
        heat.draw("heat-recovered");early.close();
        std::ifstream source(original,std::ios::binary),saved(dir/"career.json",std::ios::binary);
        check(source && saved && std::equal(std::istreambuf_iterator<char>(source),{},std::istreambuf_iterator<char>(saved),{}),
              "Support conversion overwrote the original career.");
    }
    log<<"PASS\n";
}
} // namespace df::desktop
