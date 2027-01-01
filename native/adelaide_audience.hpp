#pragma once

#include "render.hpp"
#include "scene.hpp"

namespace df::graphics {struct Program;}
namespace df::adelaide {

struct AudienceSeat {
    Vec origin;
    float scale;
    std::array<float,4> stance,wardrobe,look;
    float model,silhouette;
};
struct AudienceInstance {
    AudienceSeat seat;
    std::array<float,3> watch{},reaction{},pointing{};
    std::array<float,4> exchange{};
};

class AudienceMotion {
    struct Data;
    std::unique_ptr<Data> data;
public:
    AudienceMotion();
    ~AudienceMotion();
    void load(const std::filesystem::path&,std::span<const AudienceSeat>);
    void prepare(Frame,const Terrain&);
    std::span<const std::size_t> inAisles() const;
    bool position(std::size_t,const AudienceSeat&,bool inAisle,AudienceInstance&) const;
    void attention(std::size_t,AudienceInstance&) const;
    void wake(const graphics::Program&) const;
};
} // namespace df::adelaide
