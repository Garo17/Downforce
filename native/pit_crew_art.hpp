#pragma once

#include "personnel.hpp"

namespace df::personnel {
struct PitArtwork {
    Frame crew;
    Matrix body;
    // One transform per physical wheel, old and fresh at each corner.
    std::array<Matrix,8> wheels;
};
void samplePitArtwork(const Race&,const Circuit&,double time,int outfit,PitArtwork&);
} // namespace df::personnel
