#include "research_film.hpp"
#include "grid_networks.hpp"
#include <algorithm>
#include <iostream>

using namespace df;
using namespace df::film;
namespace {
void planTest() {
    // Fabricated schedule for editorial boundary tests only, never a race result.
    Json drivers=Json::array(),grid=Json::array();
    for (int i=0;i<26;++i) {
        grid.push_back(i+7);
        drivers.push_back(Json::object({{"number",7+i},{"finish",i==25?Json(nullptr):Json(477.+i)},
            {"classified_position",i==25?Json(nullptr):Json(i+1)},{"retired_at",i==25?Json(305.):Json(nullptr)},
            {"pit",Json::object({{"attempts",1},{"rejoined",1}})}}));
    }
    Json data=Json::object({{"physics_ticks",60101},{"case",Json::object({{"grid",grid}})},{"drivers",drivers},
        {"overtakes",Json::array({Json::object({{"time",22},{"driver",17}})})},
        {"penalties",Json::array({Json::array({68.,13,"wall",5})})},
        {"collisions_log",Json::array({Json::object({{"time",55.},{"pair",Json::array({17,20})}})})},
        {"pit_events",Json::array()}});
    for (int n:{11,7}) {
        auto emit=[&](const char* name,double t) {
            data["pit_events"].push_back(Json::object({{"car",n},{"lap",1},{"event",name},{"time",t}}));
        };
        emit("box call",101.);emit("on marks",114.);emit("green",121.);emit("rejoin",133.);
    }
    const auto preview=plan(data,true);
    require(preview.size()==2 && preview.front().start==0 && preview.back().end==120 &&
            preview[1].mode=="onboard","Incorrect preview length.");
    const auto shots=plan(data,false);
    require(shots.front().start==0 && shots.back().end==30051 && shots.back().number==31,"Lost partial frame or last finisher.");
    int cursor=0,pits=0;
    for (auto& shot:shots) {
        require(shot.start==cursor && shot.end>cursor,"Non-contiguous shot.");
        if (shot.mode=="pitfront") {
            ++pits;
            require(shot.number==7 && shot.start==6842 && shot.end==7260,"Stop coverage lost the winning crew.");
        }
        cursor=shot.end;
    }
    require(pits==1 && shots.at(2).number==17,"Missing pass or pit coverage.");
    for (auto& driver:data["drivers"].as_array()) driver["classified_position"]=nullptr;
    require(plan(data,false).back().end==30051,"Unclassified race lost its closing frames.");
    std::cout<<"Replay planner passed 26 drivers, odd tick, incident cuts, service, preview and no winner.\n";
}
}

int wmain(int argc,wchar_t** argv) try {
    planTest();
    if (argc==1) return 0;
    require(argc==4 || argc==5,"Expected assets, generation, new output and optional --resimulate.");
    Options test;
    test.assets=argv[1];test.generation=argv[2];test.out=argv[3];
    if (argc==5) {
        require(std::wstring_view(argv[4])==L"--resimulate","Unexpected replay flag.");
        test.resimulate=true;
    }
    require(fs::create_directories(test.out),"Choose a new isolated test directory.");
    const auto street=drivers::loadModel(test.assets/"Adelaide.dfai",test.assets/"data");
    const auto film=replay(test,street);
    const bool expectedExact = !test.resimulate && !film.source.saved.is_null();
    require(film.exact==expectedExact,"Incorrect verification mode.");
    require(film.frames()>120 && film.shots.size()>3,"Short replay.");
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<std::endl;
    return 1;
}
