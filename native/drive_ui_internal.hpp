#pragma once

#include "broadcast.hpp"
#include "corner_plan.hpp"
#include <deque>

namespace df::ui::driving {

enum class Mode { solo,duel,v10 };

struct HotLap {
    using Tune=adelaide::CornerModel;
    HotLap(const adelaide::CornerPlan& plan,DriverModel model,const Course& course,
           std::optional<std::uint64_t> seed,Tune tune=Tune::v10);
    Input next(const Race& race,std::size_t seat=0,const HotLap* reference=nullptr);
    int line() const { return side_; }
    double check() const { return check_; }
    double target(int at) const { return targets_.at(at); }
    double offset(int at) const { return offsets_.at(at); }
    void moved(const Car& car);
    void reset(const Car& car);

private:
    DriverModel model_;
    drivers::Plan road_;
    std::vector<double> targets_,offsets_;
    Tune tune_;
    std::optional<std::uint64_t> seed_;
    unsigned ticks_=0;
    std::array<int,2> bumper_{-1,-1};
    int side_=0;
    bool follow_=false;
    double check_=0;
    void planDuel(const Car& car,const Car* other);
    int index_=-1;
    double lane_=0,vx_=0,vy_=0,yaw_=0,heading_=0;
    CircuitPoint position_;
    drivers::DriverNoise<6> sensors_,actuators_;
    Input command_,control_;
};

struct ClassicMap;
struct IgnitionCue {double rpm,starter,firing,rundown,electrics;};
struct SkidMark {CircuitPoint a,b;float width,opacity;};

struct Session {
    Mode mode=Mode::solo;
    bool watchingV10() const {return mode==Mode::v10;}
    std::shared_ptr<Race> race;
    std::shared_ptr<ClassicMap> map;
    std::optional<HotLap> hotLap;
    std::optional<std::array<float,4>> listening;
    std::deque<SkidMark> skids;
    std::array<std::optional<std::array<CircuitPoint,2>>,26> wheelPaths;
    Venue practice;
    std::string record;
    std::string courseKey;
    int pace=1,distance=0,countdown=0,shift=0;
    std::size_t focus=0;
    bool classic=false,overview=false,carUp=true,paused=false,automatic=false,ignitionOff=false,alongside=false;
    bool leftGrid=false,result=false,showScene=false;
    float zoom=1;
    Lens lens=Lens::chase;
    double accumulator=0,ignitionAge=0,barrierUntil=0,contactUntil=0;
    double toastUntil=0;
    std::string notice;
};

inline Session& session(Front& f) {return f.state<Session>("drive");}
inline const Circuit& course(const Session& s) {return *s.race->settings().track->circuit;}
inline constexpr std::array<std::string_view,3> paceNames{"CLUB","SPORT","GRAND PRIX"};
inline constexpr std::array<int,3> distances{1,3,5};
inline constexpr Colour orange=0xfa6639,silver=0xbac4b1,mint=0x62e2ae;

void entryPage(Front& f,Session& s);
void runningPage(Front& f,Session& s);
void drawClassic(Front& f,Session& s,int width,int height);
void trackRubber(Session& s);
std::optional<IgnitionCue> engineCue(const EngineGeometry& motor,double age,bool off);
void drawGate(Front& f,Session& s);
void reset(Front& f,Session& s);
void leave(Front& f,Session& s,bool setup=false);
void pause(Front& f,Session& s);
void explain(Front& f,Session& s,std::string caption,double duration=2.2);
std::string_view cameraName(Lens lens);
std::optional<IgnitionCue> ignitionCue(const Session& s,std::size_t seat=0);
}
