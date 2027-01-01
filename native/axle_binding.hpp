#pragma once

#include "coachwork.hpp"

namespace df::coachwork {

struct AxleVertex {
    Vertex surface;
    // Upright-relative attachment and fraction along the suspension link.
    std::array<float,4> anchor;
    float corner, rigid, reflection;
};

int df89Layout(int number);
std::array<std::vector<AxleVertex>,4> df89Bindings(int layout,bool exposed);

} // namespace df::coachwork
