#pragma once

#include "adelaide_wall.hpp"
#include "grid_walk_internal.hpp"
#include "personnel_internal.hpp"

namespace df::adelaide::wall {

using namespace personnel::detail;
using grid::Colours;
using grid::Skeleton;

constexpr std::array<double,4> seats{-1.875,-.625,.625,1.875};
constexpr double reaction=3.5, victory=7.;

enum class Action { watch, approach, radio, call, pass, win, loss };
struct Cue {Action action=Action::watch; double age=0,gaze=0;};

struct Mechanic {
    Matrix position;
    Skeleton bones;
    Matrix tool;
    std::array<Matrix,10> hose;
};

struct StaffPose {
    Skeleton bones;
    Matrix cord,watchHand;
};

struct Profile {
    unsigned skin,hair,iris;
    double jaw,nose,brow;
    unsigned cut;
    bool moustache,jacket;
    unsigned glasses;
};

struct StaffMeshes {
    graphics::Geometry torso,head,sleeve,forearm,leftHand,rightHand;
};

Colours colours(int team);
Profile profile(int team,int role);
Builder desk(Colours team,int first);
Builder display(const std::array<WallReading,2>& pair);
Builder reel();
Builder hose();
Builder cord();
Builder watchHand();
StaffMeshes staff(Colours team,int index,int role);
std::string clockText(std::optional<long long> milliseconds);

Cue event(const WallReading& reading);
const WallReading* priority(const std::array<WallReading,2>& pair);
std::array<Cue,4> cues(const std::array<WallReading,2>& pair,const std::array<Vec,2>& cars,
                       const Matrix& station,double now);
StaffPose gesture(int first,int role,double now,Cue cue);
Mechanic rehearse(double age,bool carrier);

} // namespace df::adelaide::wall
