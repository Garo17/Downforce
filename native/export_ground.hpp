#pragma once

#include "export_course.hpp"
#include "export_image.hpp"

namespace df::asset_export {

Image surroundMap(const std::filesystem::path& art);
Texture groundMap(const Course& course, const std::filesystem::path& art, const Image& district);
Texture pavingAtlas(const std::filesystem::path& art);

} // namespace df::asset_export
