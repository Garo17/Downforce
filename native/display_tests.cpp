#include "window.hpp"
#include "capture.hpp"
#include "render.hpp"
#include "display.hpp"
#include "assets.hpp"
#include "gp_driver.hpp"
#include "live.hpp"
#include <algorithm>
#include <filesystem>
#include <iostream>

namespace {
using namespace df;
namespace fs=std::filesystem;
void require(bool condition,const char* what) {if (!condition) throw std::runtime_error(what);}
void checkScene() {
    std::vector<unsigned char> pixels(1280*768*4);
    glReadPixels(0,0,1280,768,GL_RGBA,GL_UNSIGNED_BYTE,pixels.data());
    std::array<bool,256> shades{};
    for (std::size_t i=0;i<pixels.size();i+=4) shades[pixels[i+1]]=true;
    require(std::ranges::count(shades,true)>90,"Resolved image lost the scene.");
}

void marshalRecovery(desktop::Window& window,Renderer& renderer,const DriverModel& model,const fs::path& pictures) {
    const auto& track=*model->adelaide->circuit;
    const auto crane=rescue::cranes[1];
    auto stoppedRace=[&](bool dispatch) {
        RaceSettings options;
        options.track=model->adelaide;
        options.entries={VehicleSetup::adelaide(7),VehicleSetup::adelaide(8)};
        auto live=std::make_shared<LiveSettings>();
        live->officials=false;
        live->recovery=live->marshalRecovery=dispatch;
        options.live=live;
        Race race(track.nodes(),2,3,{},options);
        for (std::size_t i=0;i<race.cars.size();++i) {
            const int station=crane.station-32+int(i)*12;
            const auto p=rescue::verge(track,crane.side,station);
            const auto n=rescue::normal(track,station);
            auto& car=race.cars[i];
            car.x=p.x;car.y=p.y;car.z=track.drivingHeight(p.x,p.y,0);
            car.heading=std::atan2(-n.x,n.y);
            race.live()->retire(race,i,"Engine stopped");
        }
        return race;
    };
    auto before=stoppedRace(false),after=stoppedRace(true);
    auto shot=[&](const char* name,int station) {
        if (pictures.empty()) return;
        const auto target=rescue::verge(track,crane.side,station);
        const auto n=rescue::normal(track,station);
        const auto eye=target-n*(12.*crane.side)-CircuitPoint{n.y,-n.x}*16.;
        View view;
        view.phase=Phase::running;view.hud=false;view.lens=Lens::freeCamera;
        view.freeCamera={eye.x,eye.y,track.drivingHeight(target.x,target.y,0)+14.,
                         std::atan2(target.y-eye.y,target.x-eye.x),-.56};
        for (const auto* state:{&before,&after}) {
            renderer.draw({state->cars,after.elapsed,state},view,1280,768);
            gl::check("Marshal push comparison");
            desktop::capturePng(pictures/(std::string(state==&before?"before-":"after-")+name+".png"),1280,768);
            window.flip();
        }
    };
    const CircuitPoint first{after.cars[0].x,after.cars[0].y};
    std::optional<CircuitPoint> paused;
    bool pushing=false,lifting=false,cleared=false;
    const auto& live=*after.live();
    for (int tick=0;tick<120*160 && !live.entries[0].recovered;++tick) {
        after.step({},true);
        if (const auto* job=live.dispatch.pushing();job && job->driver==1) {
            const CircuitPoint at{after.cars[0].x,after.cars[0].y};
            if (!paused) paused=at;
            require((at-*paused).length()<.01,"The first car moved while its crew was clearing the blocker.");
            if (!pushing && job->distance>4) {pushing=true;shot("blocker-first",crane.station-20);}
        }
        for (const auto& lift:live.dispatch.recoveries) if (lift.call.driver==1 && !lifting && after.elapsed>=lift.lift()+4) {
            lifting=true;shot("crane-lift",crane.station);
        }
        if (!cleared && live.entries[1].recovered) {cleared=true;shot("blocker-cleared",crane.station-9);}
    }
    require(paused && (*paused-first).length()>.5 && pushing && lifting && cleared &&
        live.entries[0].recovered && live.entries[1].recovered,"Adelaide marshal push, blocker switch or crane lift did not complete.");
    std::cout<<"Adelaide marshals switched targets, lifted the blocker, then recovered the first car at "<<after.elapsed<<" s.\n";
}
}
int wmain(int argc,wchar_t** argv) try {
    require(argc==3 || argc==4,"Usage: display-tests ASSETS ADELAIDE_PACK [PICTURES]");
    const fs::path root=argv[1];
    auto model=drivers::loadModel(root/"Adelaide.dfai",root/"data");
    desktop::Window window(GetModuleHandleW(nullptr),true);
    Renderer renderer(argv[2]);
    RaceSettings options;
    options.live=std::make_shared<LiveSettings>();
    Race race(renderer.route(),26,3,model,options);
    for (int i=0;i<240;++i) race.step({},true);
    const auto fixed=race.ticks();
    View view;
    view.phase=Phase::running;view.automatic=true;view.lens=Lens::cockpit;
    glDisable(GL_SCISSOR_TEST);
    glClearColor(.1f,.05f,.1f,1);
    glClear(GL_COLOR_BUFFER_BIT);
    GLint maxSamples=0;glGetIntegerv(0x8d57,&maxSamples);
    for (int level:{0,1,2,0}) {
        const auto& preset=presets[level];
        renderer.graphicsSettings(level,level);
        renderer.draw({race.cars,race.elapsed,&race},view,1280,768);
        const auto [w,h,samples,filter]=renderer.rasterSettings();
        std::cout<<preset.name<<" "<<w<<" x "<<h<<", "<<samples<<" samples, filtering "<<filter<<"x\n";
        require(w==1280*preset.percentage/100 && h==768*preset.percentage/100,"Wrong internal resolution.");
        require(samples<=maxSamples && (!level || samples>=std::min(maxSamples,preset.samples)),"Wrong multisampling.");
        require(filter==std::min(preset.filter,int(graphics::maximumAnisotropy())),"Wrong anisotropy.");
        checkScene();
        gl::check("Resolved cockpit image");
        if (argc==4) {
            fs::create_directories(argv[3]);
            desktop::capturePng(fs::path(argv[3])/(std::string(preset.name)+".png"),1280,768);
        }
        if (level) {
            auto inset=view;
            inset.left=278;inset.bottom=111;
            inset.lens=Lens::chase;inset.hud=false;
            unsigned char before[4]{},after[4]{};
            glReadPixels(25,38,1,1,GL_RGBA,GL_UNSIGNED_BYTE,before);
            renderer.draw({race.cars,race.elapsed,&race},inset,699,417);
            glReadPixels(25,38,1,1,GL_RGBA,GL_UNSIGNED_BYTE,after);
            require(std::equal(before,before+4,after),"A camera cut overwrote the pit wall outside the viewport.");
        }
        window.flip();
    }
    require(race.ticks()==fixed,"Display changes advanced the simulation.");
    std::cout<<"All three graphics modes, MSAA resolve and moving viewports passed.\n";
    // Fixture for a worker whose interrupted pickup is being handled by the
    // two dispatched responders. Test the cast at each phase, without stepping
    // the race or changing a car's telemetry to frame a photograph.
    auto& dispatch=race.live()->dispatch;
    const auto& driver=race.cars.front();
    const CircuitPoint centre{driver.x,driver.y},along{std::cos(driver.heading),std::sin(driver.heading)};
    const auto across=along.right();
    const auto& circuit=*race.settings().track->circuit;
    auto point=[&](double x,double y){
        const auto place=centre+along*x+across*y;
        return rescue::Point{place,circuit.drivingHeight(place.x,place.y,driver.z)};
    };
    rescue::Casualty hit;
    hit.struck=4;hit.started=6;hit.knock=along*.35;hit.heading=driver.heading;
    hit.path={point(.2,2.4),point(-3.5,2.6)};hit.treatment=true;hit.measure();
    WheelLoss wheel;
    rescue::Pickup incident{0,driver.number,wheel,point(.6,2.4),{hit.path.back(),hit.path.front()},1.,3.7};
    incident.recall=hit.struck;
    hit.key=incident.key();
    dispatch.pickups.push_back(incident);
    dispatch.casualties.push_back(hit);
    view.lens=Lens::inspection;view.hud=false;view.zoom=.64f;view.orbit=1.52f;view.elevation=.45f;
    auto shot=[&](double now,const char* name) {
        renderer.draw({race.cars,now,&race},view,1280,768);
        checkScene();gl::check("Marshal response");
        if (argc==4) desktop::capturePng(fs::path(argv[3])/(std::string(name)+".png"),1280,768);
        window.flip();
    };
    shot(2.6,"pickup");
    shot(hit.struck+.82,"response");
    view.orbit=2.35f;
    shot(hit.arrival()+1.2,"assessment");
    view.orbit=1.31f;view.zoom=.69f;
    shot(hit.withdraw()+.35,"evacuation");
    shot(hit.end()+.2,"cleared");
    require(race.ticks()==fixed,"Rendering treatment changed the race clock.");
    std::cout<<"OpenGL on-foot pickup, response, assessment, evacuation and withdrawal passed.\n";
    marshalRecovery(window,renderer,model,argc==4 ? fs::path(argv[3]) : fs::path{});
    return 0;
} catch (const std::exception& ex) {std::cerr<<ex.what()<<'\n';return 1;}
