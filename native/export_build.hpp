#pragma once

#include <filesystem>

namespace df::asset_export {

// The art directory contains the original Adelaide design migrated to
// polygon and vector paint recipes. The reference pack is not an input.
void build(const std::filesystem::path& source, const std::filesystem::path& art,
           const std::filesystem::path& output);

} // namespace df::asset_export
