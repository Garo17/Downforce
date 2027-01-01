#include "journal.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <tuple>

namespace df {
namespace {
std::string version(const std::filesystem::path& path) {
    // Course geometry can come from multiple local files, not just the layout.
    std::string stamp;
    for (auto suffix:{"",".hills.npz",".csv",".edits.json",".route.json",".height.png",
                      ".surface.png",".bumps.png",".drainage.png",".geometry.json"}) {
        auto p=path;
        if (*suffix) p.replace_extension(suffix);
        if (std::filesystem::is_regular_file(p)) stamp+="/"+std::to_string(std::filesystem::last_write_time(p).time_since_epoch().count())
                                                   +"."+std::to_string(std::filesystem::file_size(p));
        else stamp+="/-";
    }
    return stamp;
}
}
ReferenceLap Weekend::trial(const Course& course,DriverModel model,double pace,std::stop_token stop) {
    auto pack=std::make_shared<drivers::PackSettings>();
    pack->launch=false;
    pack->assignments.push_back({pace});
    auto car=VehicleSetup::club();car.engine.clutch=false;
    RaceSettings s;s.track=course.physics;s.pack=pack;s.entries={car};
    Race race(course.nodes,1,1,std::move(model),s);
    // This is the rival in the original two-slot shakedown, starting alone.
    const auto slot=drivers::startingGrid(course.nodes,course.physics.get(),2,race.length(),true).back();
    auto& c=race.cars[0];
    auto& d=race.drivers_[0];
    c.x=slot.x;c.y=slot.y;c.heading=slot.heading;c.offset=slot.offset;
    c.z=course.nodes.at(slot.station).z;
    d.segment=slot.station;d.lane=slot.offset;
    c.trackDistance=race.segments_[d.segment].start;d.progress=c.trackDistance-race.length();
    race.pack_->reset(race.cars);
    ReferenceLap result{pace};
    int maximum=std::min(54000,int(120*(12+race.length()/12)));
    for (int tick=0;tick<maximum;++tick) {
        if (!(tick%64) && stop.stop_requested()) return {};
        race.step({},true);
        result.contacts+=c.touching;
        result.offroad+=!course.physics->circuit->racingSurfaceAt(c.x,c.y,c.z);
        if (c.finished || race.timers_[0].invalid || race.pack_->driver(0).recoveries>1) break;
    }
    result.lap=c.last;
    return result;
}
Venue TrainingGround::train(Course course,std::stop_token stop) {
    return train(std::move(course),stop,nullptr);
}
Venue TrainingGround::train(Course course,std::stop_token stop,double* learningSeconds) {
    if (stop.stop_requested()) return {};
    auto out=std::make_shared<PreparedTrack>();
    double pace=1;
    std::optional<ReferenceLap> best;
    for (int attempt=0;attempt<3;++attempt) {
        auto result=Weekend::trial(course,model_,pace,stop);
        if (stop.stop_requested()) return {};
        out->trials.push_back(result);
        if (result.clean()) {
            if (!best || result.lap<best->lap) best=result;
            if (attempt>0) break;
            pace+=.055;
        } else if (best) break;
        else pace*=.84;
    }
    if (!best) for (const auto& r:out->trials) if (r.lap>0 && (!best ||
        std::tie(r.contacts,r.offroad,r.lap)<std::tie(best->contacts,best->offroad,best->lap))) best=r;
    const auto learningStart=learningSeconds ? std::chrono::steady_clock::now() : std::chrono::steady_clock::time_point{};
    auto policy=practice_.train(course,model_,stop);
    if (learningSeconds)
        *learningSeconds=std::chrono::duration<double>(std::chrono::steady_clock::now()-learningStart).count();
    if (!policy || stop.stop_requested()) return {};
    out->policy=std::move(*policy);
    out->plan=std::make_shared<drivers::Plan>(course.nodes,course.physics.get());
    out->course=std::move(course);
    out->nominal=best ? best->lap : double(out->course.nodes.size())/25;
    out->scale=best ? std::min(1.,best->pace) : .76;
    return out;
}
Venue TrainingGround::survey(const career::SessionSpec& spec,std::stop_token stop) {
    if (stop.stop_requested()) return {};
    if (spec.path.empty()) throw std::invalid_argument("Resolve the circuit file before practice.");
    const auto stamp=version(spec.path);
    const auto street=spec.path.stem()=="Adelaide_1995";
    const auto load=[&](int level) -> Venue {
        for (auto it=layouts_.begin();it!=layouts_.end();++it)
            if (it->path==spec.path && it->level==level && it->revision==stamp) {
                std::rotate(it,it+1,layouts_.end());return layouts_.back().venue;
            }
        auto course=Course::load(spec.path,street,street && !level ? std::nullopt : std::optional<unsigned>(level));
        auto result=train(std::move(course),stop);
        if (!result || stop.stop_requested()) return {};
        if (stamp!=version(spec.path)) throw std::runtime_error("Layout changed while practising. Run the shakedown again.");
        if (layouts_.size()>=16) layouts_.pop_front();
        layouts_.push_back({spec.path,stamp,level,result});
        return result;
    };
    if (street && spec.layout && journal::native(spec.checkpoint)) {
        // Older editions raced the base Adelaide course even with registered runoff.
        const auto base=load(0);
        if (!base || spec.checkpoint["circuit"]==journal::identity(Weekend(spec,base,model_))) return base;
    }
    return load(spec.layout);
}
} // namespace df
