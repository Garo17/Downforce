#pragma once

#include "export_course.hpp"
#include <optional>

namespace df::asset_export {

struct ScenicMesh {
    Mesh mesh;
    std::vector<std::array<float, 18>> audience;
};

ScenicMesh scenery(const std::filesystem::path& recipe, const Course* course,
                   std::optional<unsigned> garosoftLayer = std::nullopt);

} // namespace df::asset_export
