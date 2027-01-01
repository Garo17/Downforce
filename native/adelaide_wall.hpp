#pragma once

#include "scene.hpp"

#include <span>
#include <string_view>

namespace df::graphics {struct Program;}

namespace df::adelaide {

inline constexpr double wallCallTime=9.;

// Input for the spectator feed. Rehearsal timestamps are keyed by car number
// minus seven, independent of the starting order and current camera.
struct WallView {
    bool feed=false, timing=false;
    double since=0;
    std::array<double,26> rehearsal=[] {
        std::array<double,26> times;
        times.fill(-1);
        return times;
    }();
};

enum class WallShot { team, timing, chart, engineer, call, crew };
enum class WallStatus { grid, race, pass, win, finished, box, red, retired, safety, yellow };

struct WallReading {
    int number=0,position=0,laps=0;
    std::optional<long long> lapMs;
    WallStatus status=WallStatus::grid;
    double age=0;
    bool rehearsal=false;
};

constexpr std::string_view wallTitle(WallShot shot)
{
    constexpr std::string_view titles[]{"PIT WALL","LIVE TIMING","TIMEKEEPER","RACE ENGINEER","PIT CALL","PIT CREW"};
    return titles[static_cast<unsigned>(shot)];
}

constexpr std::string_view wallStatus(WallStatus status)
{
    constexpr std::string_view labels[]{"GRID","RACE","PASS","WIN","FIN","BOX","RED","OUT","SC","YEL"};
    return labels[static_cast<unsigned>(status)];
}

std::array<WallReading,2> wallPair(Frame frame,const View& view);
WallShot wallShot(Frame frame,const View& view);

// Only the spectator field provides a cutaway. The six-car weekend shares the
// original stations and listens to its own live box visits.
class PitWall {
public:
    PitWall();
    ~PitWall();
    PitWall(const PitWall&)=delete;
    PitWall& operator=(const PitWall&)=delete;

    std::optional<Camera> camera(Frame frame,const View& view,const Terrain& ground,
                                 std::span<const Node> nodes,float aspect,Vec* origin=nullptr) const;
    void pose(Frame frame,const View& view,const Terrain& ground,std::span<const Node> nodes);
    bool active() const;
    // A null camera draws the local shadow casters. Use the same posed frame
    // for the main picture, mirrors, rain reflection and moving shadow map.
    void draw(const graphics::Program& shader,const Camera* camera,Vec origin,float span) const;

private:
    struct Data;
    std::unique_ptr<Data> data;
};

} // namespace df::adelaide
