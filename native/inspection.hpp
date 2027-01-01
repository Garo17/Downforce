#pragma once
#include "board.hpp"
#include "vehicle.hpp"
#include <array>
#include <memory>
#include <optional>
#include <string>

namespace df::ui {
struct Front;
struct Studio;
inline constexpr Box inspectionStage{23,79,1234,454};
struct Inspection {
    std::string origin,team="Wren Racing";
    std::array<std::string,2> drivers{"Kit Arden","Luca Bellini"};
    std::array<VehicleSetup,2> cars;
    std::array<bool,2> suspended{};
    std::array<WingLoads,2> aero{};
    std::array<std::string,3> sponsors;
    std::optional<unsigned> pigment;
    std::array<int,3> progress{};
    int paint=0,year=1967,speed=200,selection=0,study=-1;
    bool under=false,aligned=false,activeFloor=false;
    double steer=0;
    float angle=159,tilt=21,zoom=1;
    Point pan{},previous{};
    int dragging=0;
    std::shared_ptr<Studio> studio;
};
Inspection inspectPair(Front& f,bool career);
void openInspection(Front& f,Inspection draft);
void inspectionPage(Front& f);
void inspectionModels(Front& f,Inspection& sheet);
bool inspectionMouse(Front& f,int event,Point cursor,int buttons);
} // namespace df::ui
