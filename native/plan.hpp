#pragma once
#include "board.hpp"
#include "circuit.hpp"
#include <array>

namespace df::ui {
constexpr std::array<Colour,6> liveries{teal,0x603372,0x9d4f13,0x354149,0xdb3427,0x174e98};
struct Plate {
    int number=7;
    Colour paint=teal;
    bool front=false,rear=false,ground=false;
    float yaw=3.14159265f,steer=0,phase=0;
    unsigned missing=0;
    std::array<std::string,3> sponsors{};
};
void carPlan(Board& b,Point origin,float scale,const Plate& spec);
struct Outline {
    Point origin;
    float scale=1;
    Point point(CircuitPoint p) const;
    CircuitPoint world(Point p) const;
    Outline(const Circuit& course,Box box);
    void draw(Board& b,const Circuit& course,float thickness=7,Colour track=ink,Colour gates=paper,
              bool arrows=true) const;
};
void trackPlan(Board& b,const Circuit& c,Box box,bool profile=true);
} // namespace df::ui
