#include "export_geometry.hpp"

#include "arrays.hpp"

#include <algorithm>
#include <numeric>

namespace df::asset_export {
namespace {
using Point = std::array<float, 3>;
using Triangle = std::array<Point, 3>;
using Vertex = std::array<float, 10>;
using Face = std::array<Vertex, 3>;

void verify(bool valid)
{
    if (!valid) throw std::runtime_error("Invalid Adelaide scenic recipe.");
}

template<class T, std::size_t Columns>
std::vector<std::array<T, Columns>> matrix(const npz::Archive& archive, const char* name)
{
    const auto& item = archive.at(name);
    verify(item.shape.size() == 2 && item.shape[1] == Columns && item.dtype == npz::type<T>());
    item.validate();
    std::vector<std::array<T, Columns>> values(item.shape[0]);
    if (!values.empty()) std::memcpy(values.data(), item.bytes.data(), item.bytes.size());
    return values;
}

Point cross(Point a, Point b)
{
    return {a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]};
}

Point difference(Point a, Point b)
{
    return {a[0] - b[0], a[1] - b[1], a[2] - b[2]};
}

float length(Point a)
{
    return std::sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]);
}

Point normalized(Point a, float divisor)
{
    divisor = std::max(divisor, 1e-10f);
    return {a[0] / divisor, a[1] / divisor, a[2] / divisor};
}

void setNormal(Vertex& vertex, Point normal)
{
    std::copy(normal.begin(), normal.end(), vertex.begin() + 3);
}

using Seat = std::array<float, 17>;

void seatsAtGround(std::vector<Seat>& seats, std::span<const double> lift)
{
    for (std::size_t i = 0; i < seats.size(); ++i) seats[i][3] = float(seats[i][3] + lift[i]);
}

void flattenWorld(std::vector<Triangle>& triangles, std::vector<Seat>& seats,
                  const Course& course, const npz::Archive& data)
{
    std::vector<std::array<double, 3>> heights(triangles.size());
    for (std::size_t i = 0; i < triangles.size(); ++i)
        for (unsigned j = 0; j < 3; ++j)
            heights[i][j] = course.sampleSurfaceVertex(triangles[i][j][0], triangles[i][j][1]);
    std::vector<double> lift;
    lift.reserve(seats.size());
    for (const auto& seat : seats) lift.push_back(course.sampleSurfaceVertex(seat[1], seat[2]));
    const auto foundations = matrix<double, 4>(data, "foundations");
    const auto floors = matrix<double, 2>(data, "ground_floors");
    std::map<double, double> floorHeight;
    for (const auto& [start, floor] : floors) floorHeight.emplace(start, floor);
    for (const auto& [first, last, x, y] : foundations) {
        verify(first >= 0 && first <= last && last <= triangles.size());
        const auto a = static_cast<std::size_t>(first), b = static_cast<std::size_t>(last);
        double base = course.sample(x, y);
        for (std::size_t i = a; i < b; ++i)
            for (unsigned j = 0; j < 3; ++j)
                if (triangles[i][j][2] == 0) base = std::max(base, heights[i][j]);
        const auto found = floorHeight.find(first);
        const double floor = found == floorHeight.end() ? 0. : found->second;
        for (std::size_t i = a; i < b; ++i)
            for (unsigned j = 0; j < 3; ++j) {
                const auto z = triangles[i][j][2];
                if (floor ? z > floor : z != 0) heights[i][j] = base;
            }
        const auto support = [](const Seat& s) { return s[0]; };
        const auto firstSeat = std::ranges::lower_bound(seats, float(first), {}, support);
        const auto lastSeat = std::ranges::lower_bound(firstSeat, seats.end(), float(last), {}, support);
        for (auto seat = firstSeat; seat != lastSeat; ++seat)
            if ((*seat)[3] > floor) lift[seat - seats.begin()] = base;
    }
    for (std::size_t i = 0; i < triangles.size(); ++i)
        for (unsigned j = 0; j < 3; ++j) triangles[i][j][2] = float(triangles[i][j][2] + heights[i][j]);
    seatsAtGround(seats, lift);
}

std::vector<std::array<float, 18>> placeAudience(std::span<const Seat> seats)
{
    // The native runtime uses fixed spectator LOD roles and the sixteen
    // placement features. The legacy pair-exchange cues were never packed.
    constexpr int poses = 16, distant = poses * 2, familyStart = distant + 2;
    constexpr std::array<std::array<int, 2>, 11> family{{
        {-3,0}, {-3,2}, {-3,5}, {-3,13}, {-4,0}, {-4,2}, {-4,5}, {-5,1}, {-5,2}, {-5,8}, {-5,11}
    }};
    std::vector<std::array<float, 18>> result;
    result.reserve(seats.size());
    for (const auto& seat : seats) {
        auto& member = result.emplace_back();
        std::copy(seat.begin() + 1, seat.end(), member.begin());
        const int role = int(member[13]), pose = int(member[15]);
        if (role == -3 || role == -4) {
            const float advance = role == -4 ? .31f : .055f;
            member[0] -= member[5] * advance * member[14];
            member[1] += member[4] * advance * member[14];
            if (role == -4) member[2] += .155f * member[14];
        }
        const auto type = std::ranges::find(family, std::array{role, pose});
        member[16] = type == family.end() ? float(pose) : float(familyStart + (type - family.begin()));
        member[17] = float(distant + pose / poses);
    }
    return result;
}

void settleAudience(std::span<std::array<float, 18>> seats, const std::filesystem::path& path)
{
    const auto route = npz::read(path);
    for (const auto& [seat, period, depart, away, duration] : matrix<double, 5>(route, "tickets")) {
        verify(seat >= 0 && seat < seats.size() && std::trunc(seat) == seat && period > 0);
        auto& member = seats[static_cast<std::size_t>(seat)];
        verify(member[13] == -1);
        double phase = std::fmod(-depart, period);
        if (phase < 0) phase += period;
        const double rest = std::min(phase - away - duration, period - phase);
        const double settled = std::clamp(rest / .58, 0., 1.);
        member[14] = float(settled * settled * (3 - 2 * settled) - 1);
    }
}
} // namespace

ScenicMesh scenery(const std::filesystem::path& recipe, const Course* course, std::optional<unsigned> garosoftLayer)
{
    const auto data = npz::read(recipe);
    const auto topology = data.at("topology").values<Byte>();
    const auto& polygonData = data.at("points");
    const auto positions = polygonData.values<float>({topology.size(), 4, 3});
    const auto colors = data.at("paint").values<std::uint32_t>({topology.size()});
    const auto finishes = data.at("finish").values<float>({topology.size()});
    std::vector<Seat> seats;
    if (data.at("seats").count()) seats = matrix<float, 17>(data, "seats");
    std::vector<Triangle> triangles;
    std::vector<std::size_t> material;
    triangles.reserve(topology.size() * 2);
    material.reserve(topology.size() * 2);
    for (std::size_t i = 0; i < topology.size(); ++i) {
        verify(topology[i] == 3 || topology[i] == 4);
        std::array<Point, 4> points;
        std::memcpy(points.data(), positions.data() + i * 12, sizeof points);
        triangles.push_back({points[0], points[1], points[2]});
        material.push_back(i);
        if (topology[i] == 4) {
            triangles.push_back({points[0], points[2], points[3]});
            material.push_back(i);
        }
    }
    if (course) flattenWorld(triangles, seats, *course, data);

    std::vector<Point> normals;
    std::vector<bool> valid;
    std::vector<Face> faces(triangles.size());
    normals.reserve(triangles.size());
    valid.reserve(triangles.size());
    for (std::size_t i = 0; i < triangles.size(); ++i) {
        const auto& [a, b, c] = triangles[i];
        const auto face = cross(difference(b, a), difference(c, a));
        const float n = length(face);
        const auto unit = normalized(face, n);
        normals.push_back(unit);
        valid.push_back(n >= 1e-10f);
        const auto color = colors[material[i]];
        for (unsigned j = 0; j < 3; ++j) {
            const auto point = triangles[i][j];
            faces[i][j] = {point[0], point[1], point[2], unit[0], unit[1], unit[2],
                          float((color >> 16) & 255) / 255, float((color >> 8) & 255) / 255,
                          float(color & 255) / 255, finishes[material[i]]};
        }
    }
    const auto quad = [&](double i) {
        verify(i >= 0 && i + 1 < faces.size() && std::trunc(i) == i);
        return faces.data() + static_cast<std::size_t>(i);
    };
    for (const auto& [i, a, b, c, d] : matrix<double, 5>(data, "lamps")) {
        auto* face = quad(i);
        const std::array gains{a, b, c, a, c, d};
        for (unsigned j = 0; j < 6; ++j)
            for (unsigned k = 6; k < 9; ++k)
                face[j / 3][j % 3][k] = float(face[j / 3][j % 3][k] * gains[j]);
    }
    for (const auto& [a, b] : matrix<std::uint32_t, 2>(data, "bark")) {
        auto* left = quad(a);
        auto* right = quad(b);
        Point radial = normals[a];
        for (unsigned j = 0; j < 3; ++j) radial[j] += normals[b + 1][j];
        radial = normalized(radial, length(radial));
        for (auto* vertex : {&left[0][1], &left[0][2], &left[1][1],
                             &right[0][0], &right[1][0], &right[1][2]}) setNormal(*vertex, radial);
        for (unsigned j = 0; j < 6; ++j) left[j / 3][j % 3][9] = 5.f / 1024;
    }
    for (const auto& [i, a, b, c, d] : matrix<double, 5>(data, "slabs")) {
        auto* face = quad(i);
        const std::array coords{a, b, c, a, c, d};
        for (unsigned j = 0; j < 6; ++j) face[j / 3][j % 3][9] = float(coords[j] * 0x1p-28);
    }
    for (const auto& [i, a, b] : matrix<double, 3>(data, "flex")) {
        auto* face = quad(i);
        const std::array coords{a, b, b, a, b, a};
        for (unsigned j = 0; j < 6; ++j) face[j / 3][j % 3][9] = float(coords[j]);
    }
    for (const auto& [i, x, y, top, bottom, hanging] : matrix<double, 6>(data, "cloth")) {
        auto* face = quad(i);
        const double n = std::sqrt(x * x + y * y);
        verify(n > 0);
        const auto pack = [&](double v) {
            const auto z = hanging ? -.2 - .6 * v : .6 * v;
            const auto horizontal = std::sqrt(1 - z * z);
            return Point{float(x / n * horizontal), float(y / n * horizontal), float(z)};
        };
        const auto a = pack(top), b = pack(bottom);
        const std::array coords{a, a, b, a, b, b};
        for (unsigned j = 0; j < 6; ++j) setNormal(face[j / 3][j % 3], coords[j]);
    }
    for (const auto& [i, layer] : matrix<std::uint32_t, 2>(data, "sprays")) {
        auto* face = quad(i);
        constexpr std::array corners{1,2,4,1,4,3};
        for (unsigned j = 0; j < 6; ++j) face[j / 3][j % 3][9] = float(-4 * int(layer) - corners[j]);
    }
    // Centres of the full-width panels on either side of the start/finish line.
    constexpr std::array garosoftStations{-22, -18, -14, 6, 10, 14};
    std::size_t garosoftPanels = 0;
    for (const auto& [i, layer, left, right] : matrix<double, 4>(data, "posters")) {
        auto* face = quad(i);
        double printLayer = layer;
        if (course && garosoftLayer && layer == 0 && left == 0 && right == 1) {
            const auto [x, y, dx, dy] = course->pitFrame;
            const auto& a = face[0][0];
            const auto& b = face[0][1];
            const CircuitPoint center{(a[0] + b[0]) * .5 - x, (a[1] + b[1]) * .5 - y};
            const CircuitPoint along{dx, dy};
            const int station = int(std::lround(center.dot(along)));
            if (std::abs(center.dot(along.right()) - pitWall) < .03 &&
                std::ranges::find(garosoftStations, station) != garosoftStations.end()) {
                printLayer = *garosoftLayer;
                ++garosoftPanels;
            }
        }
        const float sheet = float(-1 - printLayer);
        const std::array coords{Point{float(left),0,sheet}, Point{float(right),0,sheet},
                                Point{float(right),1,sheet}, Point{float(left),1,sheet}};
        constexpr std::array corners{0,1,2,0,2,3};
        for (unsigned j = 0; j < 6; ++j)
            std::copy(coords[corners[j]].begin(), coords[corners[j]].end(), face[j / 3][j % 3].begin() + 6);
    }
    if (garosoftLayer && garosoftPanels != garosoftStations.size())
        throw std::runtime_error("Could not place all Garosoft panels on the Adelaide pit wall.");
    ScenicMesh result;
    result.mesh.vertices.reserve(std::size_t(std::ranges::count(valid, true)) * 30);
    for (std::size_t i = 0; i < faces.size(); ++i) if (valid[i])
        for (const auto& vertex : faces[i])
            result.mesh.vertices.insert(result.mesh.vertices.end(), vertex.begin(), vertex.end());
    bound(result.mesh);
    result.audience = placeAudience(seats);
    if (course) settleAudience(result.audience, recipe.parent_path() / "grandstand-walks.npz");
    return result;
}

} // namespace df::asset_export
