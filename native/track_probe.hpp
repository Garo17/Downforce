#pragma once

#include "circuit.hpp"
#include "gp_driver.hpp"
#include <mutex>

namespace df {

// Own both the precise physical circuit and its compact render samples.
// A session captures an immutable copy so editing a layout cannot move a race.
struct Course {
    std::vector<Node> nodes;
    std::shared_ptr<const TrackProbe> physics;
    static Course load(const std::filesystem::path& path,bool adelaide=false,
                       std::optional<unsigned> venue={},const Json* edits=nullptr);
    static Course from(Circuit circuit);
};

// A bounded practice cache shared by qualifying and events. Only completed
// rollouts may enter the cache. Cancellation never installs a partial policy.
class PracticeCache {
public:
    std::optional<drivers::RoutePolicy> train(const Course&,DriverModel,std::stop_token token={});
    void clear();
private:
    std::vector<drivers::RoutePolicy> completed_;
    std::mutex mutex_;
};

} // namespace df
