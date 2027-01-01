#include "export_models.hpp"

#include <algorithm>
#include <cmath>
#include <map>
#include <set>

namespace df::asset_export {
namespace {
using Vertex = std::array<float, 10>;

void verify(bool valid)
{
    if (!valid) throw std::runtime_error("Invalid Adelaide model recipe.");
}

npz::Archive driverModel(const std::filesystem::path& source)
{
    return npz::read(source / "downforce" / "data" / "sigma_1989.npz");
}

template<class T, std::size_t Width>
std::vector<std::array<T, Width>> records(const npz::Array& data)
{
    data.validate();
    verify(data.count() % Width == 0 && data.dtype == npz::type<T>());
    std::vector<std::array<T, Width>> result(data.count() / Width);
    if (!result.empty()) std::memcpy(result.data(), data.bytes.data(), data.bytes.size());
    return result;
}

std::vector<Vertex> driverPose(const npz::Archive& model, std::span<const Transform> bones)
{
    const auto rest = records<float, 8>(model.at("vertices"));
    const auto joints = records<Byte, 4>(model.at("joints"));
    const auto weights = records<float, 4>(model.at("weights"));
    verify(rest.size() == joints.size() && rest.size() == weights.size());
    std::vector<Vertex> result;
    result.reserve(rest.size());
    for (std::size_t i = 0; i < rest.size(); ++i) {
        std::array<float, 12> skin{};
        for (std::size_t j = 0; j < 4; ++j) {
            const auto joint = joints[i][j];
            verify(joint < bones.size() || weights[i][j] == 0);
            if (joint >= bones.size()) continue;
            for (std::size_t k = 0; k < skin.size(); ++k) skin[k] += weights[i][j] * bones[joint][k];
        }
        auto& out = result.emplace_back();
        const auto& v = rest[i];
        for (std::size_t k = 0; k < 3; ++k) {
            const auto* row = skin.data() + k * 4;
            out[k] = row[0] * v[0] + row[1] * v[1] + row[2] * v[2] + row[3];
            out[k + 3] = row[0] * v[3] + row[1] * v[4] + row[2] * v[5];
        }
        const float n = std::sqrt(out[3] * out[3] + out[4] * out[4] + out[5] * out[5]);
        for (std::size_t k = 3; k < 6; ++k) out[k] /= n;
        out[6] = v[6];
        out[7] = v[7];
        out[9] = 2;
    }
    return result;
}
} // namespace

Mesh ModelSource::model(unsigned id) const
{
    const std::string key = "mesh" + std::to_string(id);
    const auto vertices = records<float, 10>(at(key + "_corners"));
    const auto topology = at(key + "_topology").values<Byte>();
    const auto indices = at(key + "_poly").values<std::uint32_t>();
    Mesh result;
    result.vertices.reserve(topology.size() * 60);
    std::size_t start = 0;
    for (Byte width : topology) {
        verify((width == 3 || width == 4) && width <= indices.size() - start);
        for (unsigned i = 2; i < width; ++i)
            for (auto index : {indices[start], indices[start + i - 1], indices[start + i]}) {
                verify(index < vertices.size());
                const auto& corner = vertices[index];
                result.vertices.insert(result.vertices.end(), corner.begin(), corner.end());
            }
        start += width;
    }
    verify(start == indices.size());
    return result;
}

Mesh ModelSource::crowd(unsigned id) const
{
    const auto key = at("model" + std::to_string(id)).scalar<std::uint32_t>();
    const auto triangles = model(key);
    const auto count = triangles.vertices.size() / 10;
    std::vector<Vertex> rows(count);
    std::memcpy(rows.data(), triangles.vertices.data(), triangles.vertices.size() * sizeof(float));
    std::vector<std::pair<Vertex, unsigned>> order;
    order.reserve(count);
    for (unsigned i = 0; i < count; ++i) order.emplace_back(rows[i], i);
    std::ranges::sort(order);
    Mesh result;
    result.vertices.reserve(triangles.vertices.size());
    result.indices.resize(count);
    for (const auto& [row, index] : order) {
        if (result.vertices.empty() || !std::equal(row.begin(), row.end(), result.vertices.end() - 10))
            result.vertices.insert(result.vertices.end(), row.begin(), row.end());
        result.indices[index] = static_cast<unsigned>(result.vertices.size() / 10 - 1);
    }
    return result;
}

Texture driverTexture(const std::filesystem::path& source)
{
    auto data = driverModel(source);
    auto& rgb = data.at("rgb");
    rgb.validate();
    verify(rgb.shape.size() == 3 && rgb.shape[2] == 3 && rgb.dtype == npz::type<Byte>() &&
           rgb.shape[0] <= 16384 && rgb.shape[1] <= 16384);
    return {unsigned(rgb.shape[1]), unsigned(rgb.shape[0]), 1, 3, false, true, true, true, std::move(rgb.bytes)};
}

void writeCars(Writer& pack, const ModelSource& cars, const std::filesystem::path& root)
{
    const auto source = driverModel(root);
    const auto bones = records<float, 16>(cars.at("driver_bind_pose"));
    const auto body = driverPose(source, bones);
    const auto indices = source.at("indices").values<std::uint16_t>();
    const auto head = source.at("body_start").scalar<std::int64_t>();
    const auto face = source.at("face_end").scalar<std::int64_t>();
    verify(face > 0 && face <= head && head < std::int64_t(indices.size()));
    const auto skinned = [&](int part) {
        const auto first = part == -1 ? head : 0;
        const auto last = part == -1 ? std::int64_t(indices.size()) : part == -2 ? head : face;
        Mesh result;
        result.vertices.resize(body.size() * 10);
        std::memcpy(result.vertices.data(), body.data(), body.size() * sizeof(Vertex));
        result.indices.assign(indices.begin() + first, indices.begin() + last);
        return result;
    };
    std::map<int, Mesh> meshes;
    for (unsigned number = 7; number <= 32; ++number) {
        const auto name = "car" + std::to_string(number) + "_";
        pack.text(cars.at(name + "name").text());
        const auto paint = cars.at(name + "paint").values<std::uint32_t>({2});
        const auto parts = cars.at(name + "parts").values<std::int32_t>();
        const auto poses = records<float, 16>(cars.at(name + "pose"));
        verify(parts.size() >= 6 && parts.size() <= 20 && poses.size() == parts.size());
        pack.array(std::span(paint));
        pack.count(parts.size());
        for (std::size_t i = 0; i < parts.size(); ++i) {
            const int part = parts[i];
            verify(part >= -3);
            const auto [item, inserted] = meshes.try_emplace(part);
            if (inserted) item->second = part < 0 ? skinned(part) : cars.model(unsigned(part));
            pack.value(poses[i]);
            pack.mesh(item->second);
        }
    }
}

Mesh tracksideCrew(const ModelSource& source)
{
    const auto parts = source.at("crew_parts").values<std::int32_t>();
    const auto poses = records<float, 16>(source.at("crew_pose"));
    verify(parts.size() == poses.size());
    Mesh result;
    std::map<unsigned, Mesh> models;
    for (std::size_t i = 0; i < parts.size(); ++i) {
        verify(parts[i] >= 0);
        const unsigned id = static_cast<unsigned>(parts[i]);
        const auto [item, inserted] = models.try_emplace(id);
        if (inserted) item->second = source.model(id);
        const auto& model = item->second.vertices;
        const auto& matrix = poses[i];
        const auto start = result.vertices.size();
        result.vertices.insert(result.vertices.end(), model.begin(), model.end());
        for (std::size_t j = 0; j < model.size(); j += 10) {
            auto* vertex = result.vertices.data() + start + j;
            const auto* local = model.data() + j;
            for (unsigned axis = 0; axis < 3; ++axis) {
                const auto* row = matrix.data() + axis * 4;
                vertex[axis] = local[0] * row[0] + local[1] * row[1] + local[2] * row[2] + row[3];
                vertex[axis + 3] = local[3] * row[0] + local[4] * row[1] + local[5] * row[2];
            }
        }
    }
    bound(result, true);
    return result;
}

void writeTrackside(Writer& pack, const ModelSource& source)
{
    pack.mesh(tracksideCrew(source));
    const auto gantry = source.at("gantry").values<float>({16});
    pack.array(std::span(gantry));
    for (auto aspect : {"off", "red", "green"})
        pack.mesh(source.model(source.at(std::string("gantry_") + aspect).scalar<std::uint32_t>()));
}

void writeCrowd(Writer& pack, const ModelSource& source, std::span<const std::array<float, 18>> seats)
{
    std::set<unsigned> types;
    for (const auto& seat : seats) for (auto type : {seat[16], seat[17]}) {
        verify(type >= 0 && type <= 127 && std::trunc(type) == type);
        types.insert(static_cast<unsigned>(type));
    }
    pack.count(types.size());
    for (unsigned type : types) {
        pack.count(type);
        pack.mesh(source.crowd(type));
    }
    pack.count(seats.size());
    pack.array(seats);
}

} // namespace df::asset_export
