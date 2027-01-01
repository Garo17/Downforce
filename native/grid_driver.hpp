#pragma once

#include "driver_noise.hpp"
#include "grid_networks.hpp"
#include "race.hpp"
#include <limits>

namespace df::drivers {

struct Observation {
    double station=0,x=0,y=0,heading=0,vx=0,vy=0,speed=0,yaw=0,longG=0;
    int gear=1;
    double offset=0,forward=0,lateral=0;
    std::array<double,44> instruments{};
    bool active=true;
};

struct Station {
    double x=0,y=0,dx=0,dy=0,left=0,right=0;
};

struct Road {
    std::vector<Station> points;
    explicit Road(const std::vector<Node>& nodes,const TrackProbe* terrain);
    int wrap(int i) const {
        const auto n=int(points.size());
        return i<0 ? i+n : i>=n ? i-n : i;
    }
    double wrapDistance(double d) const {
        const auto n=double(points.size());
        return d<0 ? d+n : d>=n ? d-n : d;
    }
    int nearest(double x,double y,int hint) const;
};

struct GridPilot {
    void configureReaction(unsigned driver,std::optional<unsigned> variation,std::optional<unsigned> fixedDelay);
    brain::State state{};
    brain::Inputs sensors{};
    brain::Outputs intent{};
    unsigned delay=0, decisions=0, yieldUntil=0, recoverUntil=0, resetAt=0;
    unsigned index=0;
    std::optional<std::uint64_t> seed;
    int station=-1, nearest=-1, lane=0, rival=-1, mode=0;
    std::array<DriverNoise<88>,5> noise;
    bool closingRisk=false, intentValid=false;
    double offset=0,check=0,queue=0,blend=0,previousSteer=0,rate=.10;
    Input request{},control{};
    double sensedYaw=0;
    double limit=std::numeric_limits<double>::infinity();
    PedalFeatures feature{};
    std::array<float,6> wheelFeatures{};
    void vary(unsigned tick, Channel channel,std::span<double> values,std::initializer_list<int> fixed={});
};

struct PolicyInputs {
    std::array<double,10> pedals;
    std::array<double,6> wheel;
    PedalFeatures features(int gears) const;
};

class Field {
public:
    static constexpr std::size_t count=26;
    using Snapshot=std::array<Observation,count>;
    using Index=std::array<int,count>;
    using Pilots=std::array<GridPilot,count>;
    Field(const std::vector<Node>& nodes,const DriverModel& model,const RaceSettings& settings);
    void reset(std::span<const Car> cars,unsigned tick=0);
    void recover(std::size_t i, const Car& car, unsigned tick);
    void capture(std::size_t i,unsigned tick,const Car& car, const Vehicle& vehicle,
                 double vx,double vy,double yaw,Input input,bool active=true);
    void decide(unsigned tick, std::span<const Vehicle> vehicles);
    Input advance(std::size_t i,unsigned tick);
    // The imitation learner and the race use the same projection of a delayed observation.
    PolicyInputs inputs(GridPilot& pilot,const Observation& observation,unsigned tick,const Vehicle& car) const;
    const GridPilot& pilot(std::size_t i) const { return pilots_.at(i); }
    const Observation& observation(std::size_t i) const { return fields_[i]->at(i); }
    const Observation& observation(std::size_t i,std::size_t other) const { return fields_.at(i)->at(other); }
    void restrictSpeed(std::size_t i,double limit) { pilots_.at(i).limit=limit; }
    void release(std::size_t i);
    const Road& road() const { return road_; }
    const Snapshot& snapshot(unsigned tick) const { return history_[tick%history_.size()]; }
private:
    struct Order { Index ahead{},behind{},order{}; int active=0; };
    Road road_;
    DriverModel model_;
    bool personal_=true, recurrent_=true;
    std::optional<unsigned> fixedDelay_,variation_;
    DriverRng driverRng_;
    Pilots pilots_{};
    std::array<Snapshot,25> history_{};
    std::array<const Snapshot*,count> fields_{};
    std::array<Order,25> orders_{};
    std::array<const Order*,count> order_{};
    int oldest_=0;
    const Profile& profile(const GridPilot& p,int at) const;
    void sort(unsigned tick);
    void traffic(unsigned tick);
    void sense(std::size_t i,unsigned tick);
    void command(std::size_t i,unsigned tick,const Vehicle& car);
};
} // namespace df::drivers
