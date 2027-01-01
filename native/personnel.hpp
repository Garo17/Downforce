#pragma once

#include "coachwork.hpp"
#include "scene.hpp"

#include <filesystem>
#include <functional>
#include <map>
#include <span>

namespace df {
class Live;
class PitLane;
namespace research { class Simulation; }
namespace personnel {

using Vertex = coachwork::Vertex;

// The two nearest open shutters to each 14 m stall, front axle first.
// Two pairs straddle the 2 m gap between Adelaide's pavilions.
struct Doors { double front,rear; };
inline constexpr Doors garageDoors[]{
    {-176.5,-181.5},{-159.5,-164.5},{-149.5,-154.5},{-132.5,-139.5},
    {-117.5,-122.5},{-107.5,-112.5},{-90.5,-95.5},{-75.5,-80.5},
    {-63.5,-68.5},{-48.5,-53.5},{-36.5,-43.5},{-21.5,-26.5},{-11.5,-16.5}};

enum class Role { marshal, observer, fire, recovery, doctor, medic, patient, wheel, debris, pit, extraction, board, garage };
enum class Part {
    shoe, shin, thigh, torso, head, upperArm, forearm, glove,
    flagpole, safetyBoard, extinguisher, nozzle, radio, blanket, debrisBag, tyre,
    craneUpper, craneBoom, craneHead, craneBlock, cable, piston, cylinder, webbing,
    masterLink, quickPin, responseCar, ambulance, responseDoor, ambulanceDoor, vehicleWheel,
    beacon, stretcher, straps, lollipop, wheelGun, socket, airHose, jack, jackHandle,
    tractor, heavyTruck, drawbar,
    controlTower, safetyCar, safetyTyre, fireAppliance, flightPad, rescueCabin, airBlade, tailRotor, hospital,
    stool, television, picture, pitBoard, pitBoardStep,
    fuelRig, fuelNozzle, fuelPort, fuelHose, wingStand, tyreTrolley, trolleyWheel, pressureGauge, clipboard,
    craneCarrier, outriggerJack, outriggerPad,
};

struct Model {
    Part part;
    unsigned variant = 0;
    friend auto operator<=>(const Model&, const Model&) = default;
};

// Immutable triangle streams. Cache a VAO per Model using the existing lit
// 3f position / 3f normal / 3f sRGB / 1f specular layout. Generated at startup.
class Kit {
    std::map<Model, std::vector<Vertex>> meshes_;
    std::vector<unsigned> garageIndex_;
    std::vector<std::vector<Vertex>> garageMeshes_;
public:
    Kit();
    void loadGarage(const std::filesystem::path& data);
    Model cacheKey(Model id) const;
    std::span<const Vertex> vertices(Model id) const;
};

struct Instance {
    Model mesh;
    Matrix model;
    Role role;
    unsigned subject;
};

struct Cloth {
    std::vector<Vertex> vertices;
    Matrix model;
    int station;
};

struct Load {
    // Car index and road reference, shared by the push, tow and crane poses.
    std::size_t driver;
    Vec origin;
    double heading;
    bool suspended;
};

struct Suppression {
    std::size_t driver;
    Vec target, muzzle;
    double heat, spray, age;
};

struct Frame {
    std::vector<Instance> instances;
    std::vector<Cloth> cloth;
    std::vector<Load> loads;
    std::vector<Suppression> suppression;
    std::vector<std::size_t> extracted;
    void clear();
};

// Use the renderer's terrain triangle height for scenery sites. The fallback
// uses gameplay ground height. Moving wheel crews preserve their deck levels.
using Floor = std::function<double(double x, double y)>;

struct View {
    // Optional coarse rejection around the camera. Omit to sample all sites.
    std::optional<Vec> eye;
    double range = 220;
    bool standby = true;
    int pitStyle = 0;
};

// Samples the current dispatch, flag and race state without advancing it.
// `at` is a simulation timestamp. Reuse the frame for main, mirror and shadow
// passes. Dynamic sheets have their own streams and must render double-sided.
// `loads` overrides detached car poses. `extracted` removes the seated driver.
void sample(const Race& race, const Live& live, double at, Frame& frame,
            const Floor& floor = {}, const View& view = {});

// Append after the main sample. The five-lap session replaces the static
// garage crew and keeps one animated team per stall between calls.
void samplePit(const Race& race,const PitLane& pits,double at,Frame& frame,
               const Floor& floor = {},const View& view = {});
void samplePit(const research::Exhibition& race,Frame& frame,const Floor& floor = {},const View& view = {});
void dressPit(Frame& frame,int choice);

// Apply an instance to a triangle stream for renderers which batch the
// personnel in world space. Handles mirrored axes and inverse-transpose normals.
void append(std::vector<Vertex>& world, std::span<const Vertex> mesh, const Matrix& model);

} // namespace personnel
} // namespace df
