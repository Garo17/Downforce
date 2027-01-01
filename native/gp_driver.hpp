#pragma once

#include "grid_driver.hpp"
#include "learning.hpp"
#include <functional>
#include <stop_token>

namespace df::drivers {

enum class Tactic { race,hold,yield,defend };

struct Assignment {
    double pace=1;
    int style=1;
    Tactic tactic=Tactic::race;
    std::optional<Learning> learning;
};

struct RollingStart {
    int station;
    double speedFraction;
};

struct Plan;
struct PackSettings {
    std::vector<Assignment> assignments;
    std::optional<RoutePolicy> practice;
    std::vector<RollingStart> rolling;
    std::shared_ptr<const Plan> plan;
    bool launch=true;
    bool duel=false;
    bool practiceRival=false;
    bool paceIncludesTyres=false;
    // A demonstration coach receives the same observation as the learned
    // policy. It is never enabled by model load failure or active gameplay.
    std::function<Input(const Vision&)> feedback;
};

struct Plan {
    // Metres per second, then usable lateral and braking accelerations.
    struct Pace {double topSpeed,cornering,braking;bool packed=false;};
    Road road;
    std::vector<double> limits;
    std::vector<std::array<double,2>> space;
    std::string key;
    Plan(const std::vector<Node>& nodes,const TrackProbe* terrain);
    Plan(const std::vector<Node>& nodes,const TrackProbe* terrain,Pace pace);
    double room(int station,int side) const { return space[station][side>0]; }
    int wrap(int i) const {
        const int n=int(limits.size());
        i%=n;
        return i<0 ? i+n : i;
    }
};

struct Driver {
    Assignment team;
    std::optional<std::uint64_t> seed;
    std::array<DriverNoise<6>,2> noise;
    int index=-1,side=0,cooldown=0;
    double pace=1,position=0,offset=0,along=0,lane=0,target=0,risk=0;
    double ceiling=std::numeric_limits<double>::infinity();
    int runPace=1;
    double fatigue=0,experience=.75;
    std::optional<double> armFatigue;
    double limit=std::numeric_limits<double>::infinity();
    double vx=0,vy=0,yaw=0,speed=0,progress=0,pickup=0;
    int place=0;
    unsigned ticks=0,stalled=0,reversing=0,recoveries=0,decisions=0;
    bool active=true,practice=false;
    Vision observation{};
    Input command{},control{};
};

struct LineSurface {
    std::function<double(double,double)> grip,water;
    bool wet=false;
};

class Pack {
public:
    Pack(const std::vector<Node>& nodes,const DriverModel& model,const RaceSettings& settings);
    const Plan& plan() const { return *plan_; }
    void reset(std::span<const Car> cars);
    void recover(std::size_t i,const Car& car);
    Driver& driver(std::size_t i) { return pilots_.at(i); }
    const Driver& driver(std::size_t i) const { return pilots_.at(i); }
    void capture(std::size_t i,const Car& car,double vx,double vy,double yaw,double progress,bool active);
    unsigned decide(unsigned tick,std::span<const Car> cars,std::span<const Vehicle> vehicles,
                    bool human,const LineSurface* line=nullptr,std::size_t seat=0);
    void record(std::size_t i,const Car& car,double vx,double vy,bool contact,int gain);
    void locate(Driver& p,const Car& car) const;
    static int shiftForSpeed(const Vehicle& vehicle,double speed);
private:
    int style(Driver& p,const Vision& input,bool traffic) const;
    Input predict(const Vision& input) const;
    bool wantsPass(Driver& p,const Car& car,const Driver& rival,double gap,int mode) const;
    void tactics(std::size_t i,const Car& car,int style);
    void duel(std::size_t i,std::span<const Car> cars);
    void chooseLine(Driver& p,const LineSurface& line) const;
    Vision observe(Driver& p,const Car& car,const Vehicle& vehicle) const;
    bool offroad(const Car& car) const;
    void drive(Driver& p,const Car& car,const Vehicle& vehicle);

    std::shared_ptr<const Plan> plan_;
    std::shared_ptr<const TrackProbe> terrain_;
    std::shared_ptr<const PackSettings> settings_;
    std::optional<unsigned> variation_;
    DriverRng driverRng_;
    std::shared_ptr<const Networks> weights_;
    std::vector<Driver> pilots_;
};

struct Slot {
    int station;
    double offset,x,y,heading;
};

std::vector<Slot> startingGrid(const std::vector<Node>& nodes,const TrackProbe* terrain,int count,double length,
                               bool duel=false);

std::optional<RoutePolicy> learnRoute(const std::vector<Node>& nodes,DriverModel model,
                                      std::shared_ptr<const TrackProbe> track,std::stop_token cancel={});

} // namespace df::drivers
