#include "capture.hpp"
#include "exhibition.hpp"
#include "grid_networks.hpp"
#include "live.hpp"
#include "personnel_internal.hpp"
#include "scene_worker.hpp"
#include "weekend.hpp"
#include "window.hpp"

#include <iostream>
#include <limits>

namespace {
using namespace df;
using namespace df::personnel::detail;
namespace fs=std::filesystem;
using desktop::width;
using desktop::height;

void sceneWorkers()
{
    using graphics::SceneWorker;
    SceneWorker worker(2),fallback(std::numeric_limits<unsigned>::max());
    for (auto* lane:{&worker,&fallback}) {
        int value=0;
        try {
            SceneWorker::Job first(*lane,true,[&]{value=1;});
            throw std::runtime_error("Interrupted render");
        } catch (const std::runtime_error&) {}
        if (value!=1) throw std::runtime_error("Scene job outlived its frame.");
        try {
            SceneWorker::Job failed(*lane,true,[]{throw std::invalid_argument("Bad pose");});
            failed.finish();
            throw std::runtime_error("Lost scene worker exception.");
        } catch (const std::invalid_argument&) {}
        SceneWorker::Job skipped(*lane,false,[&]{value=0;});
        SceneWorker::Job next(*lane,true,[&]{++value;});
        next.finish();
        if (value!=2) throw std::runtime_error("Scene worker did not recover.");
    }
}

View closeup(Vec eye,Vec target)
{
    const auto delta=target-eye;
    View view;
    view.phase=Phase::running;view.lens=Lens::freeCamera;
    view.hud=false;view.muted=true;
    view.freeCamera={eye.x,eye.y,eye.z,std::atan2(delta.y,delta.x),
        std::atan2(delta.z,std::hypot(delta.x,delta.y))};
    return view;
}

struct Review {
    desktop::Window window{GetModuleHandleW(nullptr),true};
    Renderer renderer;
    fs::path output;

    Review(const fs::path& assets,fs::path photos):renderer(assets/"Adelaide.dfpack"),output(std::move(photos)) {
        if (!output.empty()) fs::create_directories(output);
    }
    void shot(Frame frame,const View& view,std::string label) {
        const auto tick=frame.simulation->ticks();
        renderer.draw(frame,view,width,height);
        gl::check(label.c_str());
        if (frame.simulation->ticks()!=tick) throw std::runtime_error("The renderer advanced the race.");
        if (!output.empty()) desktop::capturePng(output/(label+".png"),width,height);
        window.flip();
    }
};

void boards(Review& review,const Course& course)
{
    const auto& circuit=*course.physics->circuit;
    RaceSettings settings;
    settings.track=course.physics;
    settings.live=std::make_shared<LiveSettings>();
    Race field(course.nodes,26,3,{},settings);
    const auto road=circuit.baseRoute();
    const auto i=road.size()-190;
    const auto along=unit(xyz(road[i+1]-road[i-1]));
    const auto side=xyz(-along.y,along.x);
    auto verge=xyz(road[i])+side*8.39f;
    verge.z=float(circuit.heightAt(verge.x,verge.y));
    auto& car=field.cars[0];
    const auto position=xyz(road[i])-along*14.f;
    car.x=position.x;car.y=position.y;
    car.z=circuit.heightAt(car.x,car.y);
    car.heading=std::atan2(along.y,along.x);
    car.position=1;
    field.elapsed=5;
    auto view=closeup(verge-along*6.f-side*4.3f+xyz(0,0,2.1),verge-side*.7f+xyz(0,0,1.7));
    review.shot({field.cars,field.elapsed,&field},view,"pit-board");
}

void service(Review& review,const Course& course,DriverModel model)
{
    const auto& circuit=*course.physics->circuit;
    auto spec=exhibition(circuit,1969,1969,3,"dry","off");
    TrainingGround ground(model);
    Weekend weekend(spec,ground.survey(spec),ground.drivers());
    weekend.start(SessionChoice{});
    auto& race=weekend.race();
    const auto road=circuit.baseRoute();
    const unsigned i=unsigned(road.size()-152);
    const auto along=unit(xyz(road[i+1]-road[i-1]));
    const auto side=xyz(-along.y,along.x);
    auto box=xyz(road[i])+side*15.f;
    box.z=float(circuit.heightAt(box.x,box.y));
    auto& car=race.cars[0];
    car.x=box.x;car.y=box.y;car.z=box.z;
    car.heading=std::atan2(along.y,along.x);car.speed=0;
    auto& visit=weekend.pits().visits[0].emplace();
    visit.phase=PitVisit::Phase::service;
    visit.service=10;
    visit.progress=.53;
    visit.added=40;
    race.elapsed=25;
    const auto frame=[&]{return Frame{race.cars,race.elapsed,&race,&weekend};};
    review.shot(frame(),closeup(box-along*3.6f-side*5.7f+xyz(0,0,2.15),box-side*.8f+xyz(0,0,.75)),"fuel-coupling");
    visit.added=0;visit.progress=.37;
    visit.stop.repairs.set(unsigned(Work::frontWing));
    visit.repairs=workTime[unsigned(Work::frontWing)];
    race.live()->entries[0].health[Work::frontWing]=.46;
    race.elapsed=29;
    review.shot(frame(),closeup(box+along*6.2f-side*4.4f+xyz(0,0,2.1),box+along*1.7f+xyz(0,0,.85)),"front-wing");
    visit.stop.repairs.reset();visit.stop.repairs.set(unsigned(Work::rearWing));
    visit.repairs=workTime[unsigned(Work::rearWing)];
    race.live()->entries[0].health[Work::rearWing]=.49;
    race.elapsed=32;
    review.shot(frame(),closeup(box-along*5.1f-side*4.6f+xyz(0,0,2.2),box-along*1.6f+xyz(0,0,1)),"rear-wing");
}

void spectators(Review& review,const Course& course,const fs::path& assets)
{
    RaceSettings settings;
    settings.track=course.physics;
    Race field(course.nodes,26,3,{},settings);
    const auto& track=*course.physics->circuit;
    const auto terrain=[&](double x,double y){return track.heightAt(x,y);};
    const auto stands=read_json(assets/"data"/"grandstand-motion.json");
    const auto& ticket=stands["tickets"].at(0);
    const auto& flight=ticket["flights"].at(3);
    const auto& basis=ticket["basis"];
    const double localX=flight["x"].as_number(),localY=flight["y"].as_number()-1.0;
    const double vx=basis.at(2).as_number(),vy=basis.at(3).as_number();
    const double x=basis.at(0).as_number()+vy*localX+vx*localY;
    const double y=basis.at(1).as_number()-vx*localX+vy*localY;
    const double offset=ticket["departure"].as_number()+ticket["absence"].as_number();
    const auto period=ticket["period"].as_number();
    field.elapsed=offset+std::ceil(-offset/period)*period+ticket["ends"].at(2).as_number()+2.5;
    const auto place=xyz(x,y,terrain(x,y)+1.2);
    auto view=closeup(place+xyz(4*vx+3*vy,4*vy-3*vx,1.55),place);
    review.shot({field.cars,field.elapsed,&field},view,"grandstand-aisle");

    const auto people=read_json(assets/"data"/"public-footpaths.json");
    const auto& walkers=people["walkers"].as_array();
    const auto vendor=std::ranges::find_if(walkers,[](const auto& v) {
        return v["role"].as_string()=="vendor" && v["key"].as_string().find("booth/")!=std::string::npos &&
               !v["sales"].as_array().empty();
    });
    if (vendor==walkers.end()) throw std::runtime_error("Missing Adelaide concession route.");
    const auto& sale=vendor->at("sales").at(0);
    const double clock=std::lerp(sale["beats"].at(4).as_number(),sale["beats"].at(5).as_number(),.66);
    const auto& ends=vendor->at("ends").as_array();
    const auto at=std::size_t(std::ranges::upper_bound(ends,clock,{},[](const Json& j){return j.as_number();})-ends.begin());
    const auto& legs=vendor->at("legs");
    const auto& standing=legs.at(at);
    const auto& following=legs.at((at+1)%legs.size());
    auto where=xyz(following["x"].as_number(),following["y"].as_number());
    where.z=float(terrain(where.x,where.y));
    const auto heading=standing["facing"].as_number();
    const auto a=xyz(std::cos(heading),std::sin(heading)),b=xyz(-a.y,a.x);
    field.elapsed=clock-vendor->at("phase").as_number();
    if (field.elapsed<0) field.elapsed+=ends.back().as_number();
    view=closeup(where+a*4.1f+b*.8f+xyz(0,0,1.78),where+b*.63f+xyz(0,0,1.05));
    review.shot({field.cars,field.elapsed,&field},view,"drink-handover");
}
}

int wmain(int argc,wchar_t** argv) try {
    if (argc<2 || argc>3) throw std::invalid_argument("adelaide-scenes ASSETS [CAPTURE_FOLDER]");
    sceneWorkers();
    const auto root=fs::absolute(argv[1]);
    const auto course=Course::load(root/"circuits"/"Adelaide_1995.json",true);
    const auto model=drivers::loadModel(root/"Adelaide.dfai",root/"data");
    Review review(root,argc==3?fs::absolute(argv[2]):fs::path());
    boards(review,course);
    service(review,course,model);
    spectators(review,course,root);
    std::cout<<"Adelaide pit boards, fuel, wings, aisle and vendor scenes rendered at fixed simulation times.\n";
    return 0;
} catch(const std::exception& error) {
    std::cerr<<error.what()<<'\n';
    return 1;
}
