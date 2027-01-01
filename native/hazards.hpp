#pragma once

#include "collision.hpp"
#include <vector>

namespace df {

enum class HitEnd { front,rear,side };
struct Strike {
    double speed=0,slide=0;
    HitEnd end=HitEnd::front;
    int side=0,axle=0; // -1 left, 0 centre, 1 right. Axle 0 front, 1 rear.
    bool wall=false;
    static Strike measured(const Car& car);
    double severity() const;
};

enum class Part { front,rear,frontWing,rearWing,shard,oil,coolant,rubber };
inline constexpr std::array<std::string_view,8> partNames{
    "nose panel","rear panel","front wing","rear wing","bodywork fragment","oil","coolant","rubber"
};
struct HazardPose {
    CircuitPoint point;
    double height=0,heading=0,tumble=0;
};
struct Flight {
    CircuitPoint origin,velocity;
    double z=0,rise=0,lift=0,heading=0,spin=0,skid=1,travel=0;
    double landing() const;
    double settles() const;
    CircuitPoint position(double age) const;
    double height(double age) const;
    HazardPose pose(double age) const;
};
struct Hazard {
    Part part=Part::shard;
    CircuitPoint target;
    double radius=0,expires=0;
    std::size_t source=0;
    double dropped=0;
    std::optional<Flight> flight;
    unsigned id=0;
    HazardPose pose(double now) const;
    bool liquid() const { return part==Part::oil || part==Part::coolant; }
};
struct WheelLoss {
    int corner=0;
    double elapsed=0;
    CircuitPoint origin,velocity;
    double z=0,lift=0,heading=0,spin=0;
    bool wet=false;
    double redirected=-1,rise=0;
    bool awaiting=false;
    double collected=-1;
    double radius() const { return corner<2 ? .306 : .344; }
    double age(double now) const { return now-std::max(redirected,elapsed); }
    double landing() const;
    bool active(double now) const;
    bool settled(double now) const;
    CircuitPoint position(double age) const;
    double height(double age) const;
    bool obstruction(const Circuit& course,double now) const;
    static WheelLoss release(collision::Body body,int corner,double now,bool wet,double impact=0);
    static std::optional<WheelLoss> crash(collision::Body body,const Strike& hit,double now,bool wet);
};

struct MovingBody {
    std::size_t driver;
    collision::Body body;
    CircuitPoint previous;
};
struct CarSweep {
    double fraction;
    CircuitPoint arm,normal;
    int corner;
};
std::optional<CarSweep> sweepCar(const Car& car,CircuitPoint previous,CircuitPoint from,CircuitPoint to,double radius);
struct DebrisContact {
    std::size_t driver;
    int corner;
    double speed;
    std::optional<Part> part; // No part for contact with a loose wheel.
    bool punctures() const { return speed>=(part==Part::shard ? 23. : 17.); }
};
struct Hazards {
    unsigned sequence=0;
    std::vector<Hazard> objects;
    void add(Hazard hazard);
    void spill(std::size_t source,CircuitPoint position,double now,Part fluid);
    double grip(std::size_t index,const Car& car,double now) const;
    void scatter(const Circuit& track,collision::Body body,std::size_t source,double now,
                 const Strike& hit,std::span<const Part> detached);
    void collect(const Circuit& track,double now,std::span<const MovingBody> cars,
                 std::vector<DebrisContact>& hits);
    static std::optional<DebrisContact> collide(const Circuit& track,double now,
                 std::span<const MovingBody> cars,std::size_t owner,WheelLoss& wheel);
};

} // namespace df
