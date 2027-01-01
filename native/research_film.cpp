#include "research_film.hpp"

#include <algorithm>
#include <cmath>
#include <iostream>
#include <map>
#include <set>
#include <stdexcept>

namespace df::film {
void require(bool condition,std::string_view message)
{
    if (!condition) throw std::runtime_error(std::string(message));
}

Source readSelection(const Path& folder)
{
    const auto selection=read_json(folder/"selection.json",1u<<20);
    const auto generation=selection.at("generation").get<unsigned>();
    research::raceRules=research::savedRules(selection.at("case"));
    auto schedule=research::recordedCase(selection);
    if (selection.contains("grid_source"))
        return {research::verifiedMixedGrid(folder,selection),std::move(schedule),Json(), "MIXED",
                selection.at("simulator").as_string()};
    const int winner=selection.at("winner").get<int>();
    require(winner==0 || winner==5,"The selection must name P0 or P5.");
    const auto& arms=selection.at("arms").as_array();
    require(arms.size()==2 && arms[0].at("arm")==Json(0) && arms[1].at("arm")==Json(5),
            "The selection has no matching pair of candidates.");
    const auto label="P"+std::to_string(winner);
    auto grid=research::Checkpoint::load(folder/"GRID");
    const auto candidate=research::Checkpoint::load(folder/label);
    require(grid.hash()==selection.at("grid").as_string() && candidate.hash()==grid.hash() &&
            candidate.generation()==generation && grid.generation()==generation &&
            grid.generations()==candidate.generations() && grid.hash()==arms[winner==5].at("sha256").as_string(),
            "The selected grid and winning candidate do not match.");
    auto saved=read_json(folder/label/(std::to_string(schedule.seed)+".json"));
    const auto race=research::RaceResult::from(saved);
    require(saved.at("sha256").as_string()==grid.hash() && race.raceCase.json()==schedule.json(),
            "The race uses a different checkpoint or schedule.");
    return {std::move(grid),std::move(schedule),std::move(saved),label,{}};
}

// The editor works in integer display frames. Durations span the entire
// simulation, including the final odd physics tick and every covered stop.
std::vector<Shot> plan(const Json& timing,bool preview)
{
    const int end=(timing.at("physics_ticks").get<int>()+1)/2;
    require(end>=120,"The recorded race is too short to film.");
    const auto& grid=timing.at("case").at("grid");
    if (preview) return {{0,60,grid.at(0).get<int>(),"grid"},{60,120,grid.at(2).get<int>(),"onboard"}};
    struct Event {double time; int driver,weight;};
    struct Stop {int driver;double call,marks,green,rejoin;};
    std::vector<Event> events;
    std::map<int,std::vector<Stop>> stops;
    std::array<double,33> until{};
    std::array<int,33> used{};
    int winner=0,last=0;
    for (const auto& driver:timing.at("drivers").as_array()) {
        const int n=driver.at("number").get<int>();
        require(n>=7 && n<=32,"Invalid driver in film schedule.");
        const auto& finish=driver.at("finish");
        const auto& retirement=driver.at("retired_at");
        until[n]=!finish.is_null()?finish.as_number():!retirement.is_null()?retirement.as_number():double(end)/fps;
        if (until[n]>until[last]) last=n;
        if (!driver.at("classified_position").is_null() && (!winner || until[n]<until[winner])) winner=n;
        const auto& pit=driver.at("pit");
        if (pit.at("attempts").get<int>()!=1 || pit.at("rejoined").get<int>()!=1) continue;
        std::map<std::string,double> cues;
        int lap=0;
        for (const auto& cue:timing.at("pit_events").as_array()) if (cue.at("car").get<int>()==n) {
            const auto& name=cue.at("event").as_string();
            cues[name]=cue.at("time").as_number();
            if (name=="box call") lap=cue.at("lap").get<int>();
        }
        if (!lap || !cues.contains("on marks") || !cues.contains("green") || !cues.contains("rejoin")) continue;
        Stop visit{n,cues["box call"],cues["on marks"],cues["green"],cues["rejoin"]};
        if (visit.call+7<visit.marks && visit.marks<visit.green && visit.green<visit.rejoin) stops[lap].push_back(visit);
    }
    for (const auto& move:timing.at("overtakes").as_array())
        events.push_back({move.at("time").as_number(),move.at("driver").get<int>(),3});
    for (const auto& penalty:timing.at("penalties").as_array()) if (penalty.at(2)==Json("wall"))
        events.push_back({penalty.at(0).as_number(),penalty.at(1).get<int>(),5});
    for (const auto& hit:timing.at("collisions_log").as_array()) for (const auto& n:hit.at("pair").as_array())
        events.push_back({hit.at("time").as_number(),n.get<int>(),4});
    require(last!=0,"No active driver found.");
    int start=0;
    std::vector<Shot> shots;
    auto emit=[&](int stop,int car,const char* mode) {
        stop=std::min(end,stop);
        if (stop<=start) return;
        require(car>=7 && car<=32,"Invalid camera target.");
        shots.push_back({start,stop,car,mode});
        ++used[car];start=stop;
    };
    auto cover=[&](int stop) {
        constexpr int durations[]{7,9,8,6,10};
        constexpr const char* lenses[]{"chase","onboard","air","side","onboard","chase","reverse"};
        stop=std::min(end,stop);
        while (start<stop) {
            auto j=shots.size();
            auto cut=std::min(start+fps*durations[j%5],stop);
            if (stop-cut<180) cut=stop;
            int choice=last;
            double best=-1e30;
            for (const auto& slot:grid.as_array()) {
                const int n=slot.get<int>();
                if (until.at(n)*fps<cut-60) continue;
                double value=-1.2*used[n]-5*(shots.back().number==n)+.7*(n==winner);
                for (const auto& e:events) if (e.driver==n && start+15<=e.time*fps && e.time*fps<cut) value+=e.weight;
                if (value>best) {best=value;choice=n;}
            }
            emit(cut,choice,lenses[j%7]);
        }
    };
    auto at=[](double t){return int(std::nearbyint(t*fps));};
    emit(360,grid.at(0).get<int>(),"grid");
    emit(960,grid.at(2).get<int>(),"onboard");
    const int flag=winner?at(until[winner]):end;
    for (const auto& group:stops) {
        const Stop* selected=nullptr;
        for (const auto& s:group.second) {
            if (s.call*fps<=start+660 || s.rejoin*fps>=flag-600) continue;
            if (!selected || std::pair{s.driver!=winner,s.call}<std::pair{selected->driver!=winner,selected->call}) selected=&s;
        }
        if (!selected) continue;
        const auto& s=*selected;
        cover(at(s.call-1.6));
        emit(at(s.call+2.4),s.driver,"chase");
        emit(at(s.marks+.03),s.driver,"onboard");
        emit(at(s.green),s.driver,"pitfront");
        emit(at(std::min(s.green+6,s.rejoin)),s.driver,"onboard");
        emit(at(s.rejoin+.7),s.driver,"chase");
    }
    if (winner) {cover(flag-420);emit(flag+75,winner,"chase");}
    cover(end-300);emit(end,last,"air");
    require(shots.front().start==0 && shots.back().end==end,"Film has missing frames.");
    return shots;
}

Json shotList(const std::vector<Shot>& shots)
{
    Json list=Json::array();
    for (const auto& shot:shots) list.push_back(Json::object({{"start",shot.start},{"end",shot.end},
                                                          {"car",shot.number},{"mode",shot.mode}}));
    return list;
}

Json score(Simulation& race,const Timeline& timeline,const DriverModel& street)
{
    return race.result().json(timeline.source.grid.hash(),research::versionTag(timeline.physics,street->adelaide->key));
}

Timeline replay(const Options& settings,const DriverModel& street)
{
    auto selected=readSelection(settings.generation);
    const bool mixed=selected.saved.is_null();
    const auto version=mixed?std::string{}:selected.saved.at("version").as_string();
    const bool legacy=version=="RC3";
    require(mixed || legacy || version=="df-research-1","Unsupported training result version.");
    require(!legacy || settings.resimulate,"Archived RC3 requires --resimulate. It uses a different simulation and will be labelled.");
    require(legacy || !settings.resimulate,"--resimulate applies only to archived RC3 races.");
    Timeline timeline{std::move(selected),{},{}};
    const auto& source=timeline.source;
    if (mixed) timeline.physics=research::resolvePhysics(source.simulator,street->adelaide->key);
    else if (!legacy) timeline.physics=research::resolvePhysics(source.saved.at("simulator").as_string(),street->adelaide->key);
    std::cout<<"G"<<source.grid.generation()<<' '<<source.arm<<", seed "<<source.schedule.seed
             <<(mixed?", running 26 mixed-grid drivers":", verifying 26 drivers")
             <<" and "<<research::raceRules.laps<<" laps."<<std::endl;
    auto sim=std::make_unique<Simulation>(source.grid.model,source.schedule,street,timeline.physics);
    while (!sim->done()) sim->step();
    timeline.timing=score(*sim,timeline,street);
    const auto& timing=timeline.timing;
    // Compare the complete result as stored, including all pit events,
    // classifications, contact decisions, laps and individual rewards.
    timeline.exact=!mixed && !legacy && timing.dump()==source.saved.dump();
    Json differences=Json::array();
    if (!mixed) {
        for (const auto& [key,value]:timing.as_object())
            if (!source.saved.contains(key) || value.dump()!=source.saved.at(key).dump()) differences.push_back(key);
        for (const auto& [key,value]:source.saved.as_object())
            if (!timing.contains(key)) differences.push_back(key);
    }
    auto report=Json::object({{"selection",source.grid.hash()},{"generation",source.grid.generation()},
        {"candidate",source.arm},{"seed",source.schedule.seed},{"source_format",mixed?Json():source.saved.at("version")},
        {"source_ticks",mixed?Json():source.saved.at("physics_ticks")},{"simulation",timing.at("simulator")},
        {"ticks",sim->race().ticks()},{"changed_fields",differences},{"exact_replay",timeline.exact},
        {"archived_resimulation",legacy},{"full_race_simulated",true}});
    if (mixed) report["mixed_grid"] = true;
    write_json_atomic(settings.out/"verification.json",report);
    write_json_atomic(settings.out/"timing.json",timing);
    require(timeline.exact || legacy || mixed,"Race differed from saved result. See verification.json. No footage created.");
    timeline.shots=plan(timeline.timing,settings.mode==Mode::preview);
    write_json_atomic(settings.out/"shots.json",shotList(timeline.shots));
    std::cout<<(mixed?"Mixed grid race":timeline.exact?"Exact native replay":"RC3 checkpoint in current physics, re-simulated")
             <<", "<<sim->race().ticks()<<" ticks, "<<timeline.frames()<<" frames, "
             <<timeline.shots.size()<<" planned shots."<<std::endl;
    return timeline;
}
} // namespace df::film
