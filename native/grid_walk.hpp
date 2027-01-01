#pragma once

#include "scene.hpp"
#include <optional>

namespace df::graphics { struct Program; }

namespace df::adelaide {

inline constexpr double paradeEnd = 9.75, boardCue = 12, checkCue = 12.4;
inline constexpr double crankCue = 19.2, wideCue = 24.65, clearCue = 27.75;
inline constexpr double gridDuration = clearCue + 1.5, recrankCue = 5, delayDuration = 11;
inline constexpr int stallNumber = 7, poleNumber = 9;

std::optional<Camera> gridCamera(Frame frame, const View& view, const Terrain& ground, float aspect,
                                 Vec* subjectOrigin = nullptr);

// One set of skinned and articulated meshes is shared by sunlight, reflection
// and colour passes. The clock is supplied by the presentation controller.
class GridWalk {
public:
    explicit GridWalk(const std::filesystem::path& assets);
    ~GridWalk();
    GridWalk(const GridWalk&) = delete;
    GridWalk& operator=(const GridWalk&) = delete;
    void pose(Frame frame, const View& view, const Terrain& ground, const Camera& camera, Vec sun);
    void draw(const graphics::Program& shader) const;

private:
    struct Data;
    std::unique_ptr<Data> data;
};

} // namespace df::adelaide
