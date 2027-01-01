#include "window.hpp"
#include "broadcast.hpp"
#include "personnel.hpp"
#include "capture.hpp"
#include "display.hpp"
#include "grid_networks.hpp"
#include <algorithm>
#include <chrono>
#include <iostream>
#include <thread>

using namespace df;
namespace fs=std::filesystem;
namespace {
void require(bool okay,const std::string& problem) { if (!okay) throw std::runtime_error(problem); }
}
int main(int argc,char** argv) try {
    std::cout.setf(std::ios::unitbuf);
    require(argc>=3,"broadcast-tests <asset directory> <packed Adelaide> [wet|dry|both] [captures]");
    fs::path root=fs::absolute(argv[1]),out=argc>4?fs::absolute(argv[4]):fs::current_path();
    std::string choice=argc>3?argv[3]:"both";
    const bool pictures=argc>4;
    const auto isolated=out/("coverage-test-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    fs::create_directories(isolated);
    auto model=drivers::loadModel(root/"Adelaide.dfai",root/"data");
    desktop::Window window(GetModuleHandleW(nullptr),true);
    Renderer renderer(argv[2]);
    std::cout<<glGetString(GL_RENDERER)<<"  "<<glGetString(GL_VERSION)<<'\n';
    ui::Front f(root,isolated,model,true,true);
    ui::engine(f)=&renderer;
    for (size_t n=0;n<f.circuits.size();++n) if (f.circuits[n].stem()=="Goldstone") {f.loadTrack(n);break;}
    require(f.circuits.at(f.circuitIndex).stem()=="Goldstone","No Goldstone circuit");
    for(bool wet:{false,true}) {
        std::string kind=wet?"wet":"dry";
        if (choice!="both" && choice!=kind) continue;
        auto dest=out/kind;
        if (pictures) fs::create_directories(dest);
        auto show=[&](std::string name={}) {
            auto timeout=std::chrono::steady_clock::now()+std::chrono::minutes(2);
            while (f.busy()) {
                f.tick(0);
                require(std::chrono::steady_clock::now()<timeout,"Simulation did not return to the pit board.");
                std::this_thread::sleep_for(std::chrono::milliseconds(1));
            }
            require(f.error.empty(),"Before "+name+"   "+f.error);
            f.render(1280,768);
            require(f.error.empty(),name+"   "+f.error);
            require(glGetError()==GL_NO_ERROR,"GL failure on "+f.page+"  "+name);
            if (!name.empty()) {
                if (pictures) desktop::capturePng(dest/(name+".png"),1280,768);
                std::cout<<kind<<" "<<f.page<<" "<<name<<'\n';
            }
            window.flip();
        };
        auto key=[&](int code,std::string name={}) {
            f.key(code);f.held[code]=false;show(name);
        };
        show();
        key(wet?'4':'3',"Starting grid");
        require(f.page=="live" && f.recording && ui::tv(f).area.w>0,"3D preview not reached");
        auto& report=f.recording->weekend();auto& race=report.race();
        require(report.spec().track=="Goldstone" && report.spec().laps==3,"Wrong exhibition");
        require(report.spec().weather==(wet?"rain":"dry"),"Wrong forecast");
        std::cout<<"seed "<<report.spec().seed<<" countdown "<<report.countdown()<<" water "<<race.environment()->water<<" grid ";
        for (auto i:report.report().grid) std::cout<<race.cars[i].number<<" ";
        std::cout<<'\n';
        require(report.report().grid==career::Positions{3,4,2,0,1,5},"Reference seed grid changed");
        auto& circuit=*report.venue().course.physics->circuit;
        personnel::Frame people;
        personnel::sample(race,*race.live(),0,people);
        int posts=0;
        for (const auto& actor:people.instances) if (actor.role==personnel::Role::marshal && actor.mesh.part==personnel::Part::torso) {
            auto p=actor.model.axis(3);
            require(!circuit.racingSurfaceAt(p.x,p.y,p.z),"Marshal on the racing surface");
            ++posts;
        }
        require(posts>0,"No marshal posts on Goldstone");
        key('V',"Chase");key('Z',"Expanded");key('Z',"Grand Prix");key('V',"Overhead");
        key('C',"North");key('C');key('V',"Trackside");
        require(ui::tv(f).listening==renderer.microphone(),"The trackside feed microphone did not follow its lens");
        key('V',"Cockpit");key('Z',"Cockpit full");
        require(renderer.rearImage()!=0 && ui::tv(f).lens==5,"No rear feed");
        key('Z',"Return to desk");key('V',"Helicopter");key(VK_TAB,"Map view");
        require(f.recording->view.overview,"Map key");key(VK_TAB);key('V');
        require(!f.recording->view.overview && ui::tv(f).lens==1,"Return from map");
        key('6');require(f.recording->view.focus==5,"Watch driver 6");key('1');
        key(VK_SPACE);f.tick(.2);require(f.paused && report.clocks()==0,"Pause advanced simulation");key(VK_SPACE);
        for (auto [code,index,what]:{std::tuple<int,int,const char*>{VK_F2,11,"Brakes"},{VK_F4,12,"Clutch"},{VK_HOME,13,"Steering"}}) {
            key(code,what);require(f.page=="wall-hardware" && f.selection==index,"Wrong instrument report");
            key(VK_ESCAPE);key(VK_ESCAPE);require(f.page=="live","Report did not return to race");
        }
        key('Q');require(report.report().orders[0].pace==0,"Driver one pace");
        f.click(1280,768,1214,644);show("Team order");
        require(report.report().orders[1].mixture==2,"Second car mixture");
        key('W');key('F');require(ui::tv(f).autoPause,"Auto pause toggle");key('F');
        key(VK_RIGHT);require(f.recording->view.rate==2,"Simulation rate");key(VK_LEFT);
        for(int k=0;k<35;++k) f.tick(.1);
        const auto& commentary=ui::tv(f).commentary;
        require(commentary.speaker()=="Bert Vale" && commentary.text()=="Off they go!","The period race booth missed lights out.");
        show("Race commentary");
        key('J',"Race without commentary");require(!commentary.enabled() && commentary.text().empty(),"Commentary did not turn off.");
        key('J');require(commentary.enabled(),"Commentary did not turn back on.");
        for(int k=35;k<80;++k) f.tick(.1);
        require(f.error.empty() && report.clocks()==960,"Step count after launch");
        show("Racing");
        auto& tyres=const_cast<Race&>(race).vehicle(0).wheels.state;
        const auto previousTyres=tyres;
        tyres.tyreAge=2.;
        for (auto& wheel:tyres.tyres) {
            wheel.air=79;wheel.pressure=wheel.targetPressure+3.6;
            wheel.tread[0].temperature=88;wheel.tread[1].temperature=102;wheel.tread[2].temperature=87;
        }
        tyres.tyres[0].tread[1].blister=.68;
        f.openWall("wall-hardware");f.seat=0;f.selection=0;
        show("Single-car telemetry");
        f.go("live");show();
        key('Y',"Tyre tread comparison");require(f.page=="tyre-review","Missing live two-car tyre review.");
        key('U',"Tyre condition comparison");key('O',"Tyre pressure comparison");
        key('7',"Tyre pressure single car");key('9');
        key(VK_ESCAPE);require(f.page=="live","Tyre review did not return to live coverage.");
        tyres=previousTyres;
        // Install and remove a fixed visual fixture without advancing the journal.
        auto& visit=const_cast<Weekend&>(report).pits().visits[0];
        visit=PitVisit{};
        visit->phase=PitVisit::Phase::service;
        visit->progress=.45;
        visit->jam.pending=true;
        visit->jam.corner=0;
        show("Automatic pit box");
        require(ui::tv(f).pitShot=="WHEEL JAM","Pit box did not cut to wheel service");
        visit.reset();
        show();
        require(ui::tv(f).pitShot.empty(),"Coverage did not return after the stop");
        key('V',"Following");key('V');key('V');key('V',"At speed");key('V');key('V');
        key('P');require(report.choice().seat==0,"Player control");
        auto start=race.cars[0];f.key('W');f.key('D');f.tick(.1);f.held.fill(false);
        require(race.cars[0].x!=start.x || race.cars[0].y!=start.y,"Manual car did not move");
        key('P');require(!report.choice().seat,"Return to driver");
        key('L',"Race log");key('L');
        key('B',"Pit plan");require(f.page=="race-plan" && f.seat==0,"Car 07 pit plan");
        key(VK_ESCAPE);if(f.page=="wall")key(VK_ESCAPE);
        require(f.page=="live","Return from strategy");
        f.recording->act(journal::Command::crewAuto,0,true);
        int samples=0;
        while(!report.done() && report.clocks()<40000) {
            f.tick(.1);
            require(f.page=="live" || f.page=="result","Unexpected stop at "+f.page);
            require(f.error.empty() && (!f.paused || report.done()),"Paused after race start "+f.error);
            if (!report.done() && report.clocks()%120<12) {
                for(int i:report.report().order) if(i!=report.report().order.front()) {
                    auto gap=race.interval(i,report.report().order.front());
                    if(gap) {require(*gap>=0 && *gap<=race.elapsed,"Impossible gap");++samples;}
                }
            }
        }
        require(samples>0 && report.done() && f.page=="result","No timing gaps or race incomplete");
        require(!commentary.verdict().empty(),"Classification lost the booth’s closing verdict.");
        std::cout<<"Classified after "<<report.clocks()<<" ticks, "<<samples<<" gaps, "<<race.elapsed<<" s, "<<race.live()->events.size()<<" events\n";
        show("Result");key('Y',"Post-race tyre debrief");key(VK_ESCAPE);key(VK_RETURN);
        require(f.page=="garage" && !f.recording && !f.book,"Exhibition wrote career");
    }
    f.issue("dry");
    const auto limit=std::chrono::steady_clock::now()+std::chrono::minutes(2);
    while (f.busy() && std::chrono::steady_clock::now()<limit) {
        f.tick(0);
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    require(!f.busy() && f.page=="live" && f.recording && f.error.empty(),"Missing the live display recovery fixture.");
    f.tick(.2);
    const auto* live=f.recording.get();
    const auto clocks=live->weekend().clocks();
    if (pictures) {
        f.render(1280,768);
        desktop::capturePng(out/"OpenGL race.png",1280,768);
    }
    ui::switchToSoftware(f,window,"Simulated display interruption.");
    f.render(1280,768);
    require(f.b.software() && !ui::engine(f) && f.error.empty() && f.recording.get()==live &&
            live->weekend().clocks()==clocks && f.page=="live","Changing the display backend interrupted the race.");
    if (pictures) desktop::capturePng(out/"Software race.png",1280,768,f.b.pixels());
    window.present(f.b);
    f.tick(.2);
    require(live->weekend().clocks()>clocks,"The race did not keep running after returning to software.");
    auto& meeting=f.recording->weekend();
    while (meeting.countdown()) f.tick(.2);
    auto& race=const_cast<Race&>(meeting.race());
    const auto driver=std::size_t(f.recording->view.focus);
    auto& loss=race.live()->entries[driver].health.lost.emplace();
    loss.elapsed=race.elapsed;
    race.live()->retire(race,driver,"Loose wheel");
    f.tick(.1);
    require(std::size_t(f.recording->view.focus)==driver,"Coverage cut away before the wheel-loss shot.");
    for (int i=0;i<14;++i) f.tick(.2);
    const auto target=std::size_t(f.recording->view.focus);
    require(target!=driver && !race.cars[target].retired && !race.cars[target].finished,
        "Coverage did not hand off to a running driver.");
    f.close();std::cout<<"PASS\n";
} catch (const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
