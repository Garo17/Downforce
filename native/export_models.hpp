#pragma once

#include "arrays.hpp"
#include "export.hpp"

namespace df::asset_export {
using Transform = std::array<float, 16>;

class ModelSource {
    npz::Archive source_;
public:
    explicit ModelSource(const std::filesystem::path& recipe) : source_(npz::read(recipe)) {}
    const npz::Array& at(const std::string& name) const { return source_.at(name); }
    Mesh model(unsigned id) const;
    Mesh crowd(unsigned id) const;
};

Texture driverTexture(const std::filesystem::path& source);
Mesh tracksideCrew(const ModelSource& source);
void writeCars(Writer& pack, const ModelSource& cars, const std::filesystem::path& source);
void writeCrowd(Writer& pack, const ModelSource& crowd, std::span<const std::array<float, 18>> seats);
void writeTrackside(Writer& pack, const ModelSource& source);

} // namespace df::asset_export
