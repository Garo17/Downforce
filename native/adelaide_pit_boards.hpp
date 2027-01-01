#pragma once

#include "personnel.hpp"

namespace df::personnel {

// The Adelaide poster pack includes two sheets of removable pit-board cards.
inline constexpr int firstPitCardSheet=10;

class PitBoards {
    struct Reading {
        int number=0,position=0,remaining=0;
        std::string ahead="--",behind="--";
    };
    struct Display {
        Reading reading;
        bool presenting=false,working=false;
    };
    std::array<Display,26> displays_{};
    double last_=-1;
    const Circuit* course_=nullptr;
    std::size_t size_=0;
public:
    void sample(const Race&,double time,bool grandPrix,Frame&,const Floor&,const View&);
};

} // namespace df::personnel
