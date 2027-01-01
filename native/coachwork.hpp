#pragma once

#include <array>
#include <cstdint>
#include <optional>
#include <string>
#include <vector>

namespace df::coachwork {

using Point = std::array<float, 3>;

// +X is forward, +Y is right, and +Z is up. Dimensions are in metres.
// Colour is sRGB and the last component is the authored specular strength.
struct Vertex {
    Point position, normal, colour;
    float shine;
};
static_assert(sizeof(Vertex) == 10 * sizeof(float));

enum class Part {
    chassis, frontWing, rearWing, sidepods, driver, helmet, steering,
    armLeft, armRight, paddleLeft, paddleRight,
    wheelFL, wheelFR, wheelRL, wheelRR, suspension,
};

struct Mesh {
    Part part;
    Point pivot{};
    std::vector<Vertex> vertices;
    // Unit axis for a part with a single hinge or shaft. Zero for fixed parts.
    Point axis{};
};

enum class Skirt { none, flexible, sliding, fixed };

struct Spec {
    int year = 1967, number = 7, paint = 0;
    std::optional<std::uint32_t> pigment;
    int wingStage = 0, frontWing = 0, rearWing = 0;
    Skirt skirt = Skirt::none;
    std::array<std::string, 3> sponsors;
    bool vacant = false, paddles = false, manualLever = false, df89 = false;
};

// Build supplies the historical GP1 DF-01. The Adelaide DF-89 field has a
// separate chassis asset. The df89 switch selects wheels and suspension.
// Every fixed body part uses the chassis origin. Wheel geometry uses an
// axle-relative origin, and its pivot gives the rest axle in chassis space.
std::vector<Mesh> build(const Spec& spec);
struct FuelFitting {Point mouth,inwards;};
FuelFitting fuelFitting(Skirt skirt);
Mesh wheel(const Spec& spec, int corner, bool wet = false, bool punctured = false,
           bool hot = false, bool servicing = false);
float tyreHalfWidth(bool front, bool df89 = false);

// Axle pose in chassis space with wheel spin already removed. Each vector is
// one basis column; translation is the moving wheel centre in body space.
struct Axle {
    std::array<Point, 3> axes{{{1,0,0}, {0,1,0}, {0,0,1}}};
    Point translation{};
    // Disc local coordinates are written into the original shader's finish slots.
    float spin = 0, brakeGlow = 0;
};

std::array<Axle, 4> restAxles();
Mesh suspension(const Spec& spec, const std::array<Axle, 4>& axles = restAxles(), bool servicing = false);

enum class Gesture { none, protest, victory, stall };

struct DriverMotion {
    float yaw = 0, pitch = 0, roll = 0, heave = 0;
    float tearoff = 0;
    Gesture gesture = Gesture::none;
    float gestureAge = 0, gestureWeight = 0;
    std::array<float,2> paddleReach{}, paddlePull{};
};

Mesh driverArm(const Spec& spec, int side, const DriverMotion& motion = {});
Mesh paddle(int side, float pull = 0);

struct Damage {
    // Negative levels indicate the left side. Magnitudes are 0–2 for panel
    // crush and 0–3 for wing damage, where 3 is a detached assembly.
    int front = 0, rear = 0, frontWing = 0, rearWing = 0;
    bool frontPanelLost = false, rearPanelLost = false;
};
Mesh damaged(const Mesh& base, const Damage& state);

} // namespace df::coachwork
