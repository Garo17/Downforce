#pragma once
namespace df::legacy {struct Anchor;}

#include "federation.hpp"

namespace df::federation {

enum class RaceAction { object, release, withdraw };

struct RaceNotice {
    bool pending=false, extended=false;
    int delay=0, risk=0, minutes=0, cautions=0, stoppages=0, disputes=0, conceded=0;
    std::string message="Course open", ballot;
    std::vector<int> objectors;
};

// Controls the GP1 stewards' decision at a stopped clock. The shared race
// director still dispatches personnel and clears the route in simulated time.
class RaceControl {
    friend struct df::legacy::Anchor;
    std::uint32_t seed_;
    int protection_, facilities_;
    std::array<int,career::gridSize> caution_{}, owners_{};
    std::array<double,career::gridSize> aggression_{};
    std::array<std::string,career::gridSize> names_{};
    RaceNotice notice_;
    Json reports_=Json::array(), interventions_=Json::array();
    std::vector<int> boycotts_, withdrawn_;
    std::size_t processed_=0;
    double incidentAt_=-1, reviewAt_=-1, yellowUntil_=0;

    void log(Race& race,std::string message);
    void requestDrivers(const Race& race);
    void caution(Race& race,double seconds);
    void suspend(Race& race,int delay,std::string_view cause);
    void object(Race& race);
    void release(Race& race);
    void withdraw(Race& race);
    void regulate(Race& race) const;
public:
    explicit RaceControl(const career::SessionSpec& session);
    const RaceNotice& notice() const { return notice_; }
    const Json& reports() const { return reports_; }
    std::string_view flag(const Race& race) const;
    bool beforeStep(Race& race,bool unattended);
    void afterStep(Race& race);
    bool act(Race& race,RaceAction action);
    Json save() const;
    Json report() const;
};

} // namespace df::federation
