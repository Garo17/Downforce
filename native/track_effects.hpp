#pragma once
#include "world.hpp"
#include "personnel.hpp"

namespace df::graphics {

// One instance per renderer. Only the main pass samples a new race tick.
// Repeated draws, mirrors and photographs reuse the same world-space sources.
class TrackEffects {
public:
    TrackEffects();
    ~TrackEffects();
    void sample(Frame frame,const Terrain& ground);
    void bindSurface(const Program& scene);
    void draw(const Camera& camera,std::span<const personnel::Suppression> suppression,GLuint emptyVao);
private:
    struct Data;
    std::unique_ptr<Data> data;
};

} // namespace df::graphics
