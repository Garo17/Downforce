#pragma once

#include "export_course.hpp"

namespace df::asset_export {

struct SceneLighting {
    Texture depth, canopy, reflections;
};

SceneLighting bakeLighting(const Course& course, const Mesh& scenery, const Texture& signs,
                           const Texture& sprays, const Texture& noise);

} // namespace df::asset_export
