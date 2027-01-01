#pragma once

#include "export_models.hpp"
#include "export_texture.hpp"

namespace df::asset_export {

// The Garosoft panel follows the survey's original poster layers.
Texture posters(const std::filesystem::path& source, const std::filesystem::path& art);
void writeFonts(Writer& pack);
void writeCockpit(Writer& pack, const ModelSource& models, const std::filesystem::path& art);

} // namespace df::asset_export
