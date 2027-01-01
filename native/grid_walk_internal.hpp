#pragma once

#include "grid_walk.hpp"
#include "world.hpp"
#include <map>
#include <string_view>

namespace df::adelaide::grid {

using graphics::Geometry;
using graphics::Program;

struct Presenter {
    std::string_view name;
    float front, side, initial, exit;
    double delay;
};

inline constexpr Presenter presenters[]{
    {"07",1.50f,1.86f,-.08f,1.40f,.12}, {"blue",-.16f,-2.23f,-.29f,-1.02f,0},
    {"red",-.92f,1.56f,.78f,1.164f,.34}, {"pearl",1.52f,-1.36f,-.16f,-1.41f,.21},
    {"amber",-2.26f,-1.65f,-.38f,-1.50f,.06},
};

struct Instance {
    const Geometry* mesh;
    Matrix model;
};

class Cast {
public:
    explicit Cast(const std::filesystem::path& assets);
    ~Cast();
    void pose(const Car& car, double seconds, const Terrain& ground, const Camera& camera, Vec sun,
              std::vector<Instance>& figures);
private:
    struct Data;
    std::unique_ptr<Data> data;
};

enum class Role { chief, gun, carrier };
enum class Face { normal, alternate, fresh };
enum Bone { torso, head, leftShoe, leftShin, leftThigh, leftArm, leftForearm, leftHand,
            rightShoe, rightShin, rightThigh, rightArm, rightForearm, rightHand, boneCount };
using Skeleton = std::array<Matrix,boneCount>;
enum class Gear { handles, sign, starter, blanketFront, blanketRear };

struct Colours {
    unsigned base, trim;
    std::string_view branding;
    auto operator<=>(const Colours&) const = default;
};

struct Outfit {
    Role role;
    Face face;
    Colours colours;
    bool detailed;
    auto operator<=>(const Outfit&) const = default;
};

struct Tool {
    Gear kind;
    int variant;
    Matrix model;
};

struct Job {
    Matrix root;
    Skeleton bones;
    std::array<Tool,2> tools{};
    int toolCount=0;
};

Job board(double time, bool stalled, int number);
Job engineer(double time, double limit);
Job starter(double time, double limit);
Job blanket(bool front, int side, double time);
void wait(Job& job, int number, int duty, double time, double weight);

struct CrewMeshes {
    std::array<Geometry,9> limbs;
    const Geometry& part(Bone bone) const;
};

CrewMeshes uniform(const Outfit& outfit);
Geometry equipment(Gear kind, int variant);

inline Vec point(const Matrix& m, Vec p) { return m.axis(3) + graphics::transform(m,p); }
inline Matrix place(Vec p, double yaw=0, double bank=0, double pitch=0) {
    auto m=Matrix::rotate(float(yaw),float(bank),float(pitch));
    m.move(p);
    return m;
}

} // namespace df::adelaide::grid
