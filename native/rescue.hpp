#pragma once
#include "damage.hpp"
#include <map>

namespace df {
namespace legacy {struct Anchor;}
class Live;
namespace rescue {

inline constexpr std::array firePosts{-42,150,-326,506,-690,846,-994,1134,-1282,1462,-1606,1762,-1918,2070,-2250,2398,-2546,2686,-2842,3018,-3170,3330,3482,-3522};
inline constexpr std::array medicalPosts{159,-498,783,-1564,1696,-2564,2760,-3549};
// Store the parked boom pose with its mount. The two circuits have
// different numbers of cranes and different clearances to the road.
struct Crane { int station,side;double setback,slew,reach,height; };
inline constexpr std::array<Crane,5> cranes{{
    {204,1,20,-.64,8,13.5},{805,1,19,-.73,7,12},{1809,-1,21,.67,7,12.5},
    {2722,-1,22,.72,10,16},{3430,-1,19,.37,7,13.5}}};
struct Sites {
    std::span<const int> fire,medical;
    std::span<const Crane> lifts;
};
Sites sites(const Circuit& track);
struct Call {
    std::size_t driver;
    int post,station,side;
    CircuitPoint point;
    double started;
    bool retired,fire;
    int stations=3780;
    double recall=-1;
    double route() const;
    double arrival() const;
    double nozzle() const {return arrival()+.48;}
    double out() const {return nozzle()+3.6;}
    std::array<double,2> suppression(double now) const;
    double leave() const;
    double travel(double now,bool backup=false) const;
    bool clear(double now) const;
};

struct Medical {
    Call call;
    int site;
    double started;
    double arrival() const;
    double assessment() const {return arrival()+.5;}
    double ambulance() const {return assessment()+3;}
    double extract() const {return assessment()+9;}
    double lift() const {return extract()+4;}
    double loaded() const {return lift()+7;}
    double depart() const {return loaded()+2;}
    double end() const {return depart()+6;}
    static Medical schedule(const Call& call,std::span<const Medical> jobs);
};

struct Recovery {
    Call call;
    int crane;
    double started,depart;
    bool medical=false,direct=false,push=false,marshalled=false;
    double route() const;
    double duration() const;
    double along(double now) const;
    double arrival() const {return depart+duration();}
    double ready() const {return arrival()+(push?6:4);}
    double lift() const {return ready()+6;}
    double landed() const {return lift()+14;}
    double end() const {return landed()+7;}
    bool marshalsAt(double now) const {return push && now>=depart-2.5 && now<arrival()+3;}
    static Recovery schedule(const Circuit& track,const Call& call,double start,bool medical,bool rollable,
                             std::span<const Recovery> jobs);
};

struct MarshalPush {
    std::size_t driver,crane;
    int direction;
    double station,route,post,started,depart;
    CircuitPoint offset;
    double heading,distance=0;
    bool moving=false;
    double length() const {return std::max(10.,route);}
    double along(double travel) const {return station+direction*std::min(travel,route);}
    CircuitPoint point(const Circuit& track,double travel) const;
};
struct Point {
    CircuitPoint xy;
    double z=0;
};
struct Pose {
    Point point;
    double heading=0,distance=0;
    bool walking=false;
};
struct Pickup {
    std::size_t source;
    int number;
    WheelLoss wheel;
    Point target;
    std::vector<Point> path;
    double started,distance,recall=-1;
    double arrival() const {return started+std::max(1.25,distance/3.45);}
    double picked() const {return arrival()+.9;}
    double retreat() const {return recall<0 ? picked()+.65 : recall;}
    double end() const;
    std::string key(bool lookout=false) const;
    Pose lookout(const Circuit& circuit) const;
    bool carrying(double now) const {return recall<0 && picked()<=now && now<end();}
    Pose pose(double now) const;
};
struct Stop {
    unsigned hazard;
    CircuitPoint point;
    double arrival,picked;
};
struct Clearance {
    std::size_t source;
    double started;
    std::vector<Stop> stops;
    Point staging;
    double withdraw=2.5,recall=-1;
    std::string originalKey;
    double finished() const {return stops.back().picked;}
    double end() const {return (recall>=0 ? recall : finished())+withdraw;}
    Pose pose(double now) const;
    Pose worker(const Circuit& circuit,double now,int helper) const;
    std::string key(int helper) const;
};
struct CasualtyPose : Pose {
    double fallen=0;
};
struct AidPose : Pose {
    double assess=0,lift=0;
    bool carrying=false;
};
struct Casualty {
    std::string key;
    int outfit=0;
    bool wheel=false,exposed=false,treatment=false;
    double struck=0,heading=0,started=-1,recall=-1;
    CircuitPoint knock{};
    std::vector<Point> path;
    std::vector<Point> aidPath;
    double retreatDistance=0,aidDistance=0;
    void measure();
    double arrival() const;
    double lift() const;
    double withdraw() const;
    double end() const;
    double aidEnd() const;
    bool aidActive(double now) const {return started>=0 && started<=now && now<aidEnd();}
    CasualtyPose patient(double now) const;
    AidPose aid(double now) const;
};
struct Caution { double station;bool serious; };
CircuitPoint normal(const Circuit& track,int index);
CircuitPoint verge(const Circuit& track,int side,double along,double offset=-1.50);
int station(const Circuit& track,CircuitPoint point,std::optional<double> height={});

class Dispatch {
    friend struct df::legacy::Anchor;
    std::array<double,26> moved_{},hit_{};
    std::bitset<26> dispatched_;
    std::vector<MarshalPush> pushes_;
    std::optional<Call> send(const Race& race,std::size_t i,bool retired,bool fire,bool serious);
    void recover(Race& race,Live& live,const Call& call,double released,bool doctor);
    void clean(Race& race,Live& live);
    void wheels(Race& race,Live& live);
    void treat(Race& race);
    void pushStoppedCars(Race& race,Live& live);
public:
    Dispatch();
    std::map<int,Call> calls;
    std::vector<Medical> medical;
    std::vector<Recovery> recoveries;
    std::vector<Pickup> pickups;
    std::vector<Clearance> clearances;
    std::vector<Casualty> casualties;
    const MarshalPush* pushing() const {return pushes_.empty() ? nullptr : &pushes_.back();}
    bool idle() const;
    bool struck(std::string_view key,double now) const;
    void collisions(Race& race,Live& live,std::span<const MovingBody> cars);
    void advance(Race& race,Live& live,bool stopped);
    std::vector<Caution> warnings(const Race& race,const Live& live) const;
};
} // namespace rescue
} // namespace df
