#pragma once

#include "export.hpp"

namespace df::asset_export {

Texture surfaceNoise();
Texture materialDetail();
Texture tyreTread();
Texture carDeposits();
Texture pitInk();
Texture leaves();
Texture fanFlags(const std::filesystem::path& source);
Texture posters(const std::filesystem::path& source, bool parody);

} // namespace df::asset_export
