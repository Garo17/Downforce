#pragma once
#include "adelaide_driver_view.hpp"

namespace df::graphics::adelaide_driver {
// Original DF-89 packs store a triangle list per constructor. These offsets
// keep the coat, gloves and steering gear separate from the repaired tub.
struct Layout {
    unsigned wings=0,jacket=0,rim=0,cover=0,left=0,right=0,blades=0,total=0;
    bool sigma=false;
    static Layout read(std::span<const Vertex> original,int number);
};
struct Assembly {
    Layout layout;
    Vertices original;
    void load(std::span<const float> values,unsigned stride,int number);
    Vertices panels(const coachwork::Damage& health) const;
    struct Pose {
        Matrix wheel,hands[2];
        std::array<Matrix,2> blades;
        std::array<Vertices,2> sleeve;
        std::array<Vertices,2> fingers;
    };
    void pose(Pose& result,const Car& car,Gesture gesture) const;
};
struct Body {
    Assembly shape;
    Assembly::Pose movement;
    Geometry repaired,sleeve[2],fingers[2];
    bool dirty=true,changed=false;
    coachwork::Damage state{};
    void draw(const Mesh& shell,GLint model,const Matrix& body,const Car& car,
              const coachwork::Damage& damage,Gesture gesture,bool occupied);
};
} // namespace df::graphics::adelaide_driver
