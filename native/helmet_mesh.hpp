#pragma once

#include "coachwork.hpp"

namespace df::helmet_export {

// Helmet-local metres, +X forward, +Y right, +Z up.
inline constexpr std::array<double, 3> hinge{.004, 0, -.009};
inline constexpr int animationFrames = 25;
inline constexpr int animationFps = 24;
inline constexpr double raisedDegrees = 45;

struct Helmet {
    std::vector<coachwork::Vertex> shell;
    std::vector<coachwork::Vertex> rim;
    std::vector<coachwork::Vertex> visor;
};

Helmet makeHelmet();

} // namespace df::helmet_export
