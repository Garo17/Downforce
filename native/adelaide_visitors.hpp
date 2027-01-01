#pragma once

#include "render.hpp"
#include "scene.hpp"

namespace df::graphics {struct Program;}
namespace df::adelaide {
class Visitors {
    struct Data;
    std::unique_ptr<Data> data;
public:
    explicit Visitors(const std::filesystem::path& assets);
    ~Visitors();
    void pose(Frame,const Terrain&);
    void draw(const graphics::Program&,const Camera*,Vec origin,float span) const;
};
} // namespace df::adelaide
