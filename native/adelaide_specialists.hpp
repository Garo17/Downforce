#pragma once

#include "drive_ui_internal.hpp"

namespace df::adelaide {

// Both competitors use the original measured corner profiles. They share
// the DF-89 vehicle, collision solver, gate timing and 120 Hz physics.
class Specialists {
    using Driver=ui::driving::HotLap;
    std::vector<Driver> drivers_;
    unsigned seed_;
    static void place(Race& race,std::size_t seat,double offset,double stagger);
public:
    Specialists(const std::filesystem::path& data,DriverModel model,unsigned seed,bool sprint);
    Race start(DriverModel model);
    void step(Race& race);
    static Race soloTrial(const Course& course,DriverModel model,CornerModel kind,double offset,double pace=1.);
    const Driver& driver(std::size_t index) const {return drivers_.at(index);}
    bool sprint() const {return drivers_.size()==2;}
};

VehicleSetup v10CornerCar();
} // namespace df::adelaide
