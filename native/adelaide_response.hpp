#pragma once

#include "personnel_internal.hpp"
#include "render.hpp"
#include <optional>

namespace df::adelaide {
struct Response {
    std::string_view label;
    Matrix base;
    Vec aim,offset;
    float span=0;
    Camera camera(float aspect,Vec& origin) const;
};
Response direction(const personnel::detail::Scene& world,const df::View& view);
void responseType(personnel::detail::Builder& geometry,std::string_view text,Vec centre,Vec width,Vec height,unsigned colour);
} // namespace df::adelaide
