#pragma once
#include "research.hpp"

namespace df::research {

// Three linear outputs over eight recovery cues and the existing GRU state.
// Legacy checkpoints start with a conservative stop-and-back manoeuvre.
inline constexpr int reverseWidth = 8+128;
inline constexpr auto initialReverse = [] {
    std::array<float,3*reverseWidth> weights{};
    weights[0] = -1.6f;
    weights[1] = 1.f;  // stopped time in seconds
    weights[2] = .6f;  // wall
    weights[3] = .1f;  // stopped obstruction
    weights[4] = 2.f;  // backing
    weights[reverseWidth] = .30f;
    return weights;
}();

std::shared_ptr<const Model> withRecoveryInputs(std::shared_ptr<const Model> model);
using DriverScores = std::array<double,driversCount>;
struct Inheritance {
    std::shared_ptr<const Model> model;
    std::array<int,driversCount> donors{}; // Car number, zero for mutation only.
    Json labels() const { return Json::array({donors.begin(),donors.end()}); }
};
Inheritance inheritControls(std::shared_ptr<const Model> parent,const Json& lineage,unsigned generation);
std::shared_ptr<const Model> obstacleChallenger(const Model& parent,unsigned generation);

} // namespace df::research
