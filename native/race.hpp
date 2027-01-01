#pragma once

#include "adelaide_driver_pose.hpp"

#include "vehicle.hpp"
#include <array>
#include <cstddef>
#include <functional>
#include <memory>
#include <span>
#include <string>
#include <vector>

namespace df {

namespace brain { struct Model; }
namespace legacy { struct Anchor; }
namespace research { class Simulation; class Exhibition; }
namespace suzuka { class DemoRace; }
namespace adelaide { class Specialists; }
namespace rescue { class Dispatch; }
namespace drivers { class Field; class Pack; struct PackSettings; }
using DriverModel = std::shared_ptr<const brain::Model>;

inline constexpr double tickSeconds = 1.0 / 120.0;
inline constexpr unsigned simulationVersion = 4;

// Horizontal coordinates follow the circuit's overhead view. Positive heading,
// steering and lateral offset point clockwise. Elevation is measured upward.
struct Node {
    float x, y, z, left, right;
};

struct Input {
    double gas = 0.0;
    double brake = 0.0;
    double steer = 0.0;
    int shift = 0; // -1/+1 for a single tick
    bool automatic = true;
    std::optional<int> requestedGear;
};

class Circuit;
class CircuitLapTimer;
class Environment;
class Live;
struct LiveSettings;
struct WeatherSettings;
struct TrackProbe {
    std::vector<std::array<double,2>> route;  // original precision control points
    std::function<WheelRoad(double,double,double)> contact;
    std::function<double(double,double)> drainage;
    std::string key; // original direction, elevations and surface fingerprint
    std::shared_ptr<const Circuit> circuit;
};

enum class DriverRng { legacy, lehmer };

struct RaceSettings {
    unsigned seed=1989;
    // Both arrays are indexed in stable car order, independent of starting slot.
    std::vector<VehicleSetup> entries;
    std::vector<int> grid; // car numbers, from pole to the rear
    std::shared_ptr<const TrackProbe> track;
    std::optional<unsigned> variationSeed;
    DriverRng driverRng=DriverRng::lehmer;
    std::optional<unsigned> delayTicks;
    bool personal=true, recurrent=true;
    bool recoverStalled=true;
    std::optional<double> steeringRate;
    double roadHalfWidth=6.0;
    double ambient=20;
    bool kerbs=false;
    std::shared_ptr<const drivers::PackSettings> pack;
    std::shared_ptr<const WeatherSettings> weather;
    std::shared_ptr<const LiveSettings> live;
};

struct Car {
    double x = 0.0, y = 0.0, z = 0.0, heading = 0.0;
    double speed = 0.0, rpm = 0.0, steer = 0.0, spin = 0.0;
    int gear = 1, lap = 1, position = 1;
    double last = 0.0, best = 0.0, lapTime = 0.0;
    bool finished = false;
    bool touching = false;
    bool wallContact=false, impactFromWall=false, retired=false;
    double wallImpact=0,impactAlong=0,impactAcross=0,scrape=0;
    unsigned invalidLaps=0;
    double trackDistance = 0.0, offset = 0.0;
    double impact = 0.0;
    double gas = 0.0, brake = 0.0, slip = 0.0;
    int number = 7, redline = 13000;
    double pitch=0, roll=0, rim=0;
    std::array<double,4> wheelAngles{}, suspension{}, rotation{}, brakeGlow{};
    std::array<double,4> pickup{};
    adelaide::DriverMotion driverMotion;
};

class Race {
    friend struct legacy::Anchor;
public:
    // Node zero is the finish line and must not be duplicated at the end.
    // Zero or negative laps make the session open-ended. Player defaults to seat zero.
    Race(const std::vector<Node>& nodes, int count, int laps, DriverModel model = {},
         RaceSettings settings = {});
    ~Race();
    Race(Race&&) noexcept;
    Race& operator=(Race&&) noexcept;
    void step(Input in, bool autopilot);
    using Response=std::function<Input(std::size_t,Input)>;
    void step(Input in,bool autopilot,const Response& response);
    void retire(std::size_t index);
    void selectSeat(std::size_t index);
    [[nodiscard]] std::size_t seat() const { return seat_; }
    [[nodiscard]] bool waiting(std::size_t index) const { return drivers_.at(index).held; }
    [[nodiscard]] bool visiting(std::size_t index) const { return drivers_.at(index).guided; }
    void recover();
    void reset();

    [[nodiscard]] double length() const { return length_; }
    [[nodiscard]] bool finished() const { return cars[seat_].finished; }
    [[nodiscard]] unsigned decisions() const { return decisions_; }
    [[nodiscard]] unsigned ticks() const { return ticks_; }
    [[nodiscard]] int lapCount() const { return laps_; }
    [[nodiscard]] const CircuitLapTimer* lapTimer(std::size_t index) const;
    [[nodiscard]] const Vehicle& vehicle(std::size_t index) const { return vehicles_.at(index); }
    [[nodiscard]] Vehicle& vehicle(std::size_t index) { return vehicles_.at(index); }
    [[nodiscard]] double progress(std::size_t index) const { return drivers_.at(index).progress; }
    [[nodiscard]] double yawRate(std::size_t index) const { return drivers_.at(index).yaw; }
    [[nodiscard]] std::optional<double> interval(std::size_t index,std::size_t leader,bool handTimed=false) const;
    [[nodiscard]] std::optional<double> lapStamp(std::size_t index,std::size_t lap) const;
    [[nodiscard]] std::optional<double> forwardLine(std::size_t index) const;
    [[nodiscard]] const RaceSettings& settings() const { return settings_; }
    [[nodiscard]] Live* live() { return live_.get(); }
    [[nodiscard]] const Live* live() const { return live_.get(); }
    [[nodiscard]] const drivers::Field* gridField() const { return gridDrivers_.get(); }
    [[nodiscard]] std::span<const std::pair<std::size_t,std::size_t>> contactsThisTick() const { return pairs_; }
    [[nodiscard]] drivers::Pack* pack() { return pack_.get(); }
    [[nodiscard]] const drivers::Pack* pack() const { return pack_.get(); }
    [[nodiscard]] Environment* environment() { return environment_.get(); }
    [[nodiscard]] const Environment* environment() const { return environment_.get(); }
    // The exact delayed observation and response from the last decision.
    // A disabled controller has no sample, even when the car is moving.
    bool neuralSample(std::size_t index, std::array<float,88>& observation,
                      std::array<float,16>& intent) const;
    [[nodiscard]] double finishTime(std::size_t index) const { return drivers_.at(index).finishTime; }
    [[nodiscard]] unsigned recoveries(std::size_t index) const { return drivers_.at(index).recoveries; }

    std::vector<Car> cars;
    double elapsed = 0.0;

private:
    friend class research::Simulation;
    friend class suzuka::DemoRace;
    friend class adelaide::Specialists;
    friend class Live;
    friend class rescue::Dispatch;
    friend class Director;
    friend class Weekend;
    friend class PitLane;
    void guidePit(std::size_t i,double station,double offset);
    struct Segment {
        double start, length, dx, dy;
        double paceSquared = 0.0;
    };
    struct RoadPoint {
        std::size_t segment;
        double distance, x, y, z, left, right, dx, dy;
    };
    struct Driver {
        double vx = 0.0, vy = 0.0, yaw = 0.0;
        double steering = 0.0, shift = 0.0;
        double progress = 0.0, lapStart = 0.0, finishTime = 0.0;
        double pace = 1.0, reaction = 0.0, lane = 0.0, pass = 0.0;
        double stalled = 0.0;
        double avoidance=0;
        double oldX=0,oldY=0;
        bool inLane=false, held=false, guided=false;
        double guideX=0,guideY=0,guideHeading=0,guideSpeed=0;
        unsigned recoveries = 0;
        bool lapValid = true, timed = false;
        int checkpoint = 1;
        std::size_t segment = 0;
    };
    struct Kerb {
        double x,y,dx,dy,side;
        double rise(double x, double y) const;
    };

    std::vector<Node> nodes_;
    std::vector<Segment> segments_;
    std::vector<Driver> drivers_;
    RaceSettings settings_;
    std::vector<Vehicle> vehicles_;
    std::vector<std::vector<Kerb>> kerbs_;
    std::vector<Input> inputs_;
    std::vector<std::size_t> order_;
    struct Pilot;
    DriverModel model_;
    std::vector<Pilot> pilots_;
    std::unique_ptr<drivers::Field> gridDrivers_;
    std::unique_ptr<drivers::Pack> pack_;
    std::unique_ptr<Environment> environment_;
    std::unique_ptr<Live> live_;
    std::vector<CircuitLapTimer> timers_;
    std::vector<std::pair<std::size_t,std::size_t>> pairs_;
    unsigned ticks_ = 0, decisions_ = 0;
    std::size_t seat_=0;
    double length_ = 0.0;
    int laps_ = 0;

    [[nodiscard]] std::size_t wrap(std::ptrdiff_t index) const;
    [[nodiscard]] double wrapDistance(double distance) const;
    [[nodiscard]] RoadPoint roadPoint(std::size_t segment, double along) const;
    [[nodiscard]] RoadPoint sample(double distance) const;
    [[nodiscard]] RoadPoint project(const Car& car, std::size_t hint) const;
    void buildPace();
    void buildKerbs();
    [[nodiscard]] WheelRoad ground(std::size_t car, double forward, double across, double c, double s) const;
    void think(std::size_t index);
    [[nodiscard]] Input command(std::size_t index);
    [[nodiscard]] Input avoidObstruction(std::size_t index, Input control, bool human);
    void advance(std::size_t index);
    void advance(std::size_t index,double eventTime);
    void retire(std::size_t index,bool keepMomentum);
    void physics(bool autopilot,bool allowRecovery=true);
    void physics(bool autopilot,bool allowRecovery,bool keepRetiredCars);
    void collide(std::size_t a,std::size_t b);
    void poseDriver(std::size_t index);
    void updateRoad(std::size_t index);
    void place(std::size_t index, double progress, double offset);
    void recover(std::size_t index);
    void classify();
};

} // namespace df
