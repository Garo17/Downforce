#include "track_probe.hpp"

namespace df {

Course Course::load(const std::filesystem::path& path,bool adelaide,std::optional<unsigned> venue,const Json* edits)
{
    auto circuit=Circuit::load(path,adelaide);
    if (edits) circuit.applyEdits(*edits);
    if (venue) circuit.prepareVenue(*venue);
    return from(std::move(circuit));
}

Course Course::from(Circuit circuit)
{
    if (circuit.route.size()<18 || circuit.gates.empty() || !circuit.spawn)
        throw std::invalid_argument("Trace a circuit and mark its starting line before driving.");
    auto road=std::make_shared<const Circuit>(std::move(circuit));
    auto probe=std::make_shared<TrackProbe>();
    probe->key=road->learningKey();
    probe->circuit=road;
    probe->route.reserve(road->route.size());
    for (auto p:road->route) probe->route.push_back({p.x,p.y});
    probe->contact=[road](double x,double y,double z) { return road->wheelRoad(x,y,z); };
    probe->drainage=[road](double x,double y) { return road->drainageAt(x,y); };
    return {road->nodes(),std::move(probe)};
}

std::optional<drivers::RoutePolicy> PracticeCache::train(const Course& course,DriverModel model,std::stop_token token)
{
    if (!course.physics || course.physics->key.empty()) throw std::invalid_argument("Practice requires a physical route.");
    if (token.stop_requested()) return {};
    const auto& key=course.physics->key;
    {
        std::scoped_lock lock(mutex_);
        for (auto p=completed_.begin();p!=completed_.end();++p)
            if (p->circuit==key) {
                std::rotate(p,p+1,completed_.end());
                return completed_.back();
            }
    }
    auto policy=drivers::learnRoute(course.nodes,model,course.physics,token);
    if (!policy || token.stop_requested()) return {};
    std::scoped_lock lock(mutex_);
    std::erase_if(completed_,[&](const auto& entry){ return entry.circuit==key; });
    if (completed_.size()>=32) completed_.erase(completed_.begin());
    completed_.push_back(*policy);
    return policy;
}

void PracticeCache::clear()
{
    std::scoped_lock lock(mutex_);
    completed_.clear();
}

} // namespace df
