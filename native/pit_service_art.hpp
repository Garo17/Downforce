#pragma once

#include "personnel.hpp"

namespace df::personnel {
struct WingBounds {
    Vec centre;
    float halfWidth=0,halfHeight=0;
    std::array<Vec,4> worn{},fresh{};
};
struct WingService {
    bool exchanging=false;
    Matrix removed,replacement;
};

WingBounds wingBounds(std::span<const coachwork::Vertex> fresh,std::span<const coachwork::Vertex> worn,bool front);

// The body matrix is the one used to draw the car, including jacking and
// suspension. All fittings and carried assemblies use the same body origin.
std::array<WingService,2> samplePitService(const Race&,const PitLane&,std::size_t,
    double time,const Matrix& body,const coachwork::Spec&,std::span<const WingBounds,2>,
    Frame&,const Floor&,const View&);
} // namespace df::personnel
