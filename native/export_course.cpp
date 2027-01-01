#include "export_course.hpp"

#include "arrays.hpp"
#include "circuit_raster.hpp"

#include <algorithm>
#include <numbers>

namespace df::asset_export {
namespace {
using circuit_detail::nearestInteger;
using circuit_detail::wrap;

constexpr float pavingStart = -240, pavingLeft = 8;

// The source track uses independent spline profiles for the sealed road
// and the extra width on the outside of the pit straight.
constexpr std::array<double, 2> widthProfile[]{{0,12}, {140,12}, {180,11.6}, {221,11.4}, {275,12},
    {315,12}, {355,13.5}, {394,13}, {590,13}, {641,14}, {660,13}, {692,11.6}, {757,11.6},
    {801,12.6}, {819,12.4}, {851,11.5}, {907,11.5}, {948,12.8}, {965,12.6}, {993,11.6},
    {1074,11.6}, {1108,12.6}, {1146,11.6}, {1190,11.5}, {1244,12.2}, {1315,11.6},
    {1390,11.6}, {1434,13.2}, {1452,13.2}, {1492,12.4}, {1700,12.4}, {1750,13.1},
    {1806,12.5}, {1860,13.3}, {1940,13.6}, {2095,13.6}, {2132,14}, {2176,13.6},
    {2304,13.6}, {2345,14}, {2387,13.6}, {2610,13.6}, {2688,14.4}, {2727,13.7},
    {2778,12.4}, {2830,12.4}, {2876,13}, {2935,12}, {2974,11.6}, {3140,12}, {3360,12},
    {3425,13.4}, {3460,13}, {3500,12}};
constexpr std::array<double, 2> apronProfile[]{{-296,0}, {-268,5}, {-235,10.5}, {-214,11.9},
    {35,11.9}, {68,9}, {112,4.8}, {148,0}};

std::array<double, lap> profile(std::span<const std::array<double, 2>> authored, double scale)
{
    std::vector<std::array<double, 2>> samples(authored.begin(), authored.end());
    for (auto& [s, width] : samples) s = std::fmod(s + lap, lap);
    std::ranges::sort(samples);
    samples.insert(samples.begin(), {samples.back()[0] - lap, samples.back()[1]});
    samples.push_back({samples[1][0] + lap, samples[1][1]});
    std::array<double, lap> result{};
    auto i = samples.begin() + 1;
    for (unsigned station = 0; station < lap; ++station) {
        while ((*i)[0] <= station) ++i;
        const auto [s, a] = *(i - 1);
        const auto [end, b] = *i;
        result[station] = scale * (a + (b - a) / (end - s) * (station - s));
    }
    return result;
}

std::array<float, 16> staticSun(double width, double height, float low, float high)
{
    const double relief = double(high) - low, altitude = (double(low) + high) / 2;
    const double sx = defaultSun[0] / defaultSun[2], sy = defaultSun[1] / defaultSun[2];
    const double depth = std::max(40., relief / 2 + 24);
    const double w = width + relief * std::abs(sx), h = height + relief * std::abs(sy);
    // OpenGL consumes this matrix in column-major order.
    return {float(2 / w), 0, 0, 0,
            0, float(2 / h), 0, 0,
            float(-2 * sx / w), float(-2 * sy / h), float(-1 / depth), 0,
            float(-2 * (width / 2 - sx * altitude) / w),
            float(-2 * (height / 2 - sy * altitude) / h), float(altitude / depth), 1};
}

float gradient(std::span<const float> field, std::size_t index, std::size_t stride,
               std::span<const float> axis, std::size_t at)
{
    if (at == 0) return (field[index + stride] - field[index]) / (axis[1] - axis[0]);
    if (at + 1 == axis.size()) return (field[index] - field[index - stride]) / (axis[at] - axis[at - 1]);
    const float a = axis[at] - axis[at - 1], b = axis[at + 1] - axis[at];
    return -(b / (a * (a + b))) * field[index - stride] + ((b - a) / (a * b)) * field[index]
         + (a / (b * (a + b))) * field[index + stride];
}
} // namespace

Course::Course(const std::filesystem::path& source)
    : track(Circuit::load(source / "circuits" / "Adelaide_1995.json", true)),
      columns(static_cast<unsigned>(std::ceil(track.width / 2.5)) + 1),
      rows(static_cast<unsigned>(std::ceil(track.height / 2.5)) + 1),
      sx((columns - 1) / track.width), sy((rows - 1) / track.height),
      extent{float(track.width), float(track.height)}
{
    const auto road = track.baseRoute();
    if (!track.adelaide || road.size() != lap) throw std::runtime_error("Adelaide source must have 3,780 stations.");
    const auto& heights = track.layers.at("height");
    const auto heightLimits = std::ranges::minmax_element(heights);
    low = *heightLimits.min;
    high = *heightLimits.max;
    sunMatrix = staticSun(track.width, track.height, low, high);
    terrain.resize(std::size_t(columns) * rows);
    for (unsigned j = 0; j < rows; ++j) {
        const double y = std::clamp(j * (double(track.rows) / (rows - 1)) - .5, 0., double(track.rows - 1));
        const auto below = std::size_t(y) * track.columns;
        const auto above = std::size_t(std::ceil(y)) * track.columns;
        const float v = float(y - std::floor(y));
        for (unsigned i = 0; i < columns; ++i) {
            const double x = std::clamp(i * (double(track.columns) / (columns - 1)) - .5, 0., double(track.columns - 1));
            const auto left = std::size_t(x), right = std::size_t(std::ceil(x));
            const float u = float(x - std::floor(x));
            const float front = heights[below + left] * (1 - u) + heights[below + right] * u;
            const float back = heights[above + left] * (1 - u) + heights[above + right] * u;
            terrain[std::size_t(j) * columns + i] = front * (1 - v) + back * v;
        }
    }
    normal.reserve(lap);
    nodes.reserve(lap);
    for (unsigned i = 0; i < lap; ++i) {
        const auto direction = road[(i + 1) % lap] - road[(i + lap - 1) % lap];
        normal.push_back(direction.right() * (1 / std::sqrt(direction.dot(direction))));
        const auto [x, y] = road[i];
        const auto [left, right] = Circuit::adelaideWalls()[i];
        const int station = i < lap / 2 ? int(i) : int(i) - int(lap);
        const int gap = std::max({0, pitIn - station, station - pitOut});
        nodes.push_back({float(x), float(y), float(sample(x, y)), float(left),
                         float(std::min(right, pitWall - .2 + gap * .22))});
    }
    pitFrame = {float(road.front().x), float(road.front().y), float(normal.front().y), float(-normal.front().x)};
    const int count = std::clamp(nearestInteger(track.length / 10), 4, 384);
    probeOrigins.reserve(count);
    for (int i = 0; i < count; ++i) {
        const auto [x, y] = road[std::size_t(i) * road.size() / count];
        probeOrigins.push_back({float(x), float(y), float(sample(x, y)) + .73f});
    }
}

double Course::sample(double x, double y) const
{
    return sampleGrid(x * sx, y * sy);
}

double Course::sampleSurfaceVertex(float x, float y) const
{
    return sampleGrid(x * float(sx), y * float(sy));
}

double Course::sampleGrid(double x, double y) const
{
    const double fx = std::clamp(x, 0., double(columns - 1));
    const double fy = std::clamp(y, 0., double(rows - 1));
    const auto i = std::min(static_cast<unsigned>(fx), columns - 2);
    const auto j = std::min(static_cast<unsigned>(fy), rows - 2);
    const auto* field = terrain.data() + std::size_t(j) * columns + i;
    const double u = fx - i, v = fy - j;
    if (u + v <= 1) return (1 - u - v) * field[0] + u * field[1] + v * field[columns];
    return (u + v - 1) * field[columns + 1] + (1 - u) * field[columns] + (1 - v) * field[1];
}

Mesh Course::floor() const
{
    Mesh mesh;
    const unsigned cols = columns + 2, height = rows + 2;
    mesh.vertices.reserve(std::size_t(cols) * height * mesh.stride);
    mesh.indices.reserve(std::size_t(cols - 1) * (height - 1) * 6);
    const auto worldAxis = [](unsigned i, unsigned n, double extent) {
        if (i == 0) return -border;
        if (i == n + 1) return extent + border;
        if (i == n) return extent;
        return (i - 1) * (extent / (n - 1));
    };
    for (unsigned j = 0; j < height; ++j) {
        const unsigned y = std::clamp(j, 1u, rows) - 1;
        for (unsigned i = 0; i < cols; ++i) {
            const unsigned x = std::clamp(i, 1u, columns) - 1;
            const unsigned index = y * columns + x;
            const unsigned a = x ? 1 : 0, b = x + 1 < columns ? 1 : 0;
            const unsigned c = y ? 1 : 0, d = y + 1 < rows ? 1 : 0;
            const float dx = (terrain[index + b] - terrain[index - a]) / float((a + b) / sx);
            const float dy = (terrain[index + d * columns] - terrain[index - c * columns]) / float((c + d) / sy);
            const float length = std::sqrt(1 + dx * dx + dy * dy);
            const std::array vertex{float(worldAxis(i, columns, track.width)),
                float(worldAxis(j, rows, track.height)), terrain[index],
                -dx / length, -dy / length, 1 / length, 1.f, 1.f, 1.f, 0.f};
            mesh.vertices.insert(mesh.vertices.end(), vertex.begin(), vertex.end());
            if (i + 1 < cols && j + 1 < height) {
                const unsigned n = j * cols + i;
                mesh.indices.insert(mesh.indices.end(), {n, n + 1, n + cols, n + cols, n + 1, n + cols + 1});
            }
        }
    }
    const auto road = track.baseRoute();
    std::vector<bool> painted(std::size_t(columns) * rows);
    for (unsigned i = 0; i < road.size(); ++i) {
        for (double offset = -12; offset < 23; offset += 1.5) {
            const auto point = road[i] + normal[i] * offset;
            const int x = nearestInteger(point.x * sx), y = nearestInteger(point.y * sy);
            if (x >= 0 && x < int(columns) && y >= 0 && y < int(rows))
                painted[std::size_t(y) * columns + x] = true;
        }
    }
    for (unsigned j = 0; j < rows; ++j) for (unsigned i = 0; i < columns; ++i) {
        if (!painted[std::size_t(j) * columns + i]) continue;
        auto* vertex = mesh.vertices.data() + (std::size_t(j + 1) * cols + i + 1) * mesh.stride;
        const CircuitPoint point{vertex[0], vertex[1]};
        unsigned nearest = 0;
        double best = INFINITY;
        for (unsigned k = 0; k < road.size(); ++k) {
            const auto delta = point - road[k];
            const double distance = delta.dot(delta);
            if (distance < best) {
                best = distance;
                nearest = k;
            }
        }
        const auto delta = point - road[nearest];
        const double station = nearest + delta.cross(normal[nearest]);
        const double angle = (station - pavingStart) * (2 * std::numbers::pi / lap);
        vertex[6] = float(std::cos(angle));
        vertex[7] = float(std::sin(angle));
        vertex[8] = float(pavingLeft + delta.dot(normal[nearest]));
    }
    tile(mesh);
    bound(mesh);
    return mesh;
}

Texture Course::coverage() const
{
    Texture result{unsigned(track.columns), unsigned(track.rows), 1, 1, false, false, false, false,
                   std::vector<Byte>(std::size_t(track.columns) * track.rows)};
    const auto road = track.baseRoute();
    const auto half = profile(widthProfile, .5), apron = profile(apronProfile, 1);
    std::vector<Byte> seen(result.pixels.size());
    for (unsigned first = 0; first < lap; first += 180) {
        const bool besidePits = std::any_of(apron.begin() + first, apron.begin() + first + 180,
                                           [](double width) { return width > 0; });
        const int last = besidePits ? 77 : 48;
        const auto marker = static_cast<Byte>(first / 180 + 1);
        for (unsigned step = 0; step < 720; ++step) {
            const unsigned index = first + step / 4, next = (index + 1) % lap;
            const double part = (step % 4) * .25;
            const auto center = road[index] + (road[next] - road[index]) * part;
            const auto n = normal[index] + (normal[next] - normal[index]) * part;
            for (int lateral = -48; lateral <= last; ++lateral) {
                const auto point = center + n * (.25 * lateral);
                const int x = int(point.x * 2), y = int(point.y * 2);
                if (x < 0 || y < 0 || x >= track.columns || y >= track.rows) continue;
                const auto cell = std::size_t(y) * track.columns + x;
                if (seen[cell] == marker || track.cells[cell] == Byte(DrivingSurface::barrier)) continue;
                seen[cell] = marker;
                const CircuitPoint delta = CircuitPoint{(x + .5) / 2, (y + .5) / 2} - road[index];
                const double along = delta.cross(normal[index]), across = delta.dot(normal[index]);
                const auto neighbor = wrap(std::ptrdiff_t(index) + (along > 0 ? 1 : along < 0 ? -1 : 0), lap);
                const double t = std::abs(along);
                const double width = half[index] + t * (half[neighbor] - half[index]);
                const double extra = apron[index] + t * (apron[neighbor] - apron[index]);
                double inward = width - std::abs(across) + (across > 0 ? extra : 0);
                const double s = std::fmod(index + along + 1.5 * lap, lap) - .5 * lap;
                const double beside = std::max(width - across, across - 9.05);
                const double past = std::max(pitIn - s, s - pitOut);
                inward = std::min(inward, std::max(beside, past));
                result.pixels[cell] = Byte(nearestInteger(255 * std::clamp(.5 + inward, 0., 1.)));
            }
        }
    }
    return result;
}

Mesh hills(const std::filesystem::path& source)
{
    const auto dem = npz::read(source / "circuits" / "Adelaide_1995.hills.npz");
    const auto x = dem.at("x").values<float>(), y = dem.at("y").values<float>();
    const auto height = dem.at("decimetres").values<std::int16_t>({y.size(), x.size()});
    const auto valid = [](const auto& a) {
        return a.size() >= 2 && a.size() <= 4096 && std::ranges::all_of(a, [](float p) { return std::isfinite(p); }) &&
               std::adjacent_find(a.begin(), a.end(), std::greater_equal{}) == a.end();
    };
    if (!valid(x) || !valid(y) || height.size() > 2000000) throw std::runtime_error("Invalid Adelaide hills survey.");
    std::vector<float> z(height.size());
    std::ranges::transform(height, z.begin(), [](std::int16_t dm) { return dm * .1f; });
    auto surface = z;
    const unsigned cols = static_cast<unsigned>(x.size()), rows = static_cast<unsigned>(y.size());
    Mesh mesh;
    mesh.stride = 6;
    mesh.vertices.reserve((z.size() + 12) * 6);
    mesh.indices.reserve((z.size() + 12) * 6);
    for (unsigned j = 0; j < rows; ++j) for (unsigned i = 0; i < cols; ++i) {
        const unsigned n = j * cols + i;
        const float radius = std::hypot(x[i] - 561.5f, y[j] - 580.25f);
        const float overlap = std::clamp((1450 - radius) / 220, 0.f, 1.f);
        surface[n] -= overlap * std::max(z[n] - 25, 0.f);
        const std::array vertex{x[i], y[j], surface[n], -gradient(z, n, 1, x, i),
                               -gradient(z, n, cols, y, j), 1.f};
        mesh.vertices.insert(mesh.vertices.end(), vertex.begin(), vertex.end());
        if (i + 1 < cols && j + 1 < rows && radius > 1050)
            mesh.indices.insert(mesh.indices.end(), {n, n + 1, n + cols, n + cols, n + 1, n + cols + 1});
    }
    const auto nearest = [](const std::vector<float>& coord, float p) {
        return std::size_t(std::ranges::min_element(coord, {}, [p](float a) { return std::abs(a - p); }) - coord.begin());
    };
    constexpr std::array<float, 3> towers[]{{8959,6325,136}, {8908,6572,150}, {8934,6726,154}};
    for (const auto& [px, py, mastHeight] : towers) {
        const float foot = surface[nearest(y, py) * cols + nearest(x, px)] - 4;
        const auto start = static_cast<unsigned>(mesh.vertices.size() / mesh.stride);
        for (const auto& [level, width] : {std::array{foot, 9.f}, std::array{foot + mastHeight, 2.f}}) {
            for (float w : {-width, width}) {
                const std::array vertex{float(px + .57 * w), float(py - .82 * w), level, -.82f, -.57f, 0.f};
                mesh.vertices.insert(mesh.vertices.end(), vertex.begin(), vertex.end());
            }
        }
        mesh.indices.insert(mesh.indices.end(), {start, start + 1, start + 2, start + 2, start + 1, start + 3});
    }
    tile(mesh);
    bound(mesh);
    return mesh;
}

} // namespace df::asset_export
