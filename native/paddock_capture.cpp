#include "paddock_capture.hpp"
#include "circuit.hpp"
#include "race.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>

namespace df::paddock_capture {
namespace {
std::string patch(const Circuit& track,const Car& car) {
    constexpr char hex[]="0123456789abcdef";
    std::string terrain;
    terrain.reserve(columns*rows/2);
    const double forward=std::cos(car.heading),right=std::sin(car.heading);
    for (int j=0;j<rows;++j) {
        const auto v=(j-(rows-1)*.5)*metres;
        unsigned packed=0;
        for (int i=0;i<columns;++i) {
            const auto u=(i-(columns-1)*.5)*metres;
            const CircuitPoint p{car.x+u*forward-v*right,car.y+u*right+v*forward};
            unsigned cell=static_cast<unsigned>(track.surfaceAt(p.x,p.y,car.z));
            if (cell==1 && !track.gates.empty()) {
                const auto& start=track.gates.front();
                const auto delta=p-start.center;
                const auto lateral=delta.dot(start.forward.right());
                const auto lo=(start.a-start.center).dot(start.forward.right());
                const auto hi=(start.b-start.center).dot(start.forward.right());
                if (std::abs(delta.dot(start.forward))<.5 && lateral>=std::min(lo,hi) && lateral<=std::max(lo,hi)) cell=3;
            }
            packed|=(cell&3)<<(2*(i%4));
            if (i%4==3) {terrain+=hex[packed>>4];terrain+=hex[packed&15];packed=0;}
        }
    }
    return terrain;
}
}

Json exposures(const career::SessionSpec& session,const Race& race) {
    auto result=Json::array();
    const auto& probe=race.settings().track;
    if (!probe || !probe->circuit || race.cars.size()!=career::gridSize) return result;
    const auto* panels=session.setup.find("sponsor_panels");
    constexpr double circle=2*std::numbers::pi;
    for (std::size_t i=0;i<race.cars.size();++i) {
        const auto& c=race.cars[i];
        if (!std::isfinite(c.x) || !std::isfinite(c.y) || !std::isfinite(c.heading)) return Json::array();
        const auto angle=std::fmod(std::fmod(c.heading,circle)+circle,circle);
        const auto& wing=race.vehicle(i).setup.wing;
        const auto& driver=session.grid[i];
        const auto& paint=driver.paint;
        result.push_back(Json::object({{"x",int(std::lround(c.x*10))},{"y",int(std::lround(c.y*10))},
            {"heading",int(std::lround(angle*1000))},{"paint",Json::array({paint[0],paint[1],paint[2]})},
            {"wing",Json::array({wing.stage,wing.front,wing.rear})},
            {"panels",panels && driver.team==0?*panels:Json::array()},{"terrain",patch(*probe->circuit,c)}}));
    }
    return result;
}
}
