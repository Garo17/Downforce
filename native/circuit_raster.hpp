#pragma once

#include "circuit.hpp"

#include <algorithm>
#include <bit>

namespace df::circuit_detail {

// The Adelaide bump and drainage rasters use binary16 in the old data.
// They contain only exactly representable half-precision values here.
inline std::uint16_t halfBits(float value)
{
    if (value == 0) return 0;
    const auto raw = std::bit_cast<std::uint32_t>(value);
    const auto sign = static_cast<std::uint16_t>((raw >> 16) & 0x8000);
    const int exponent = int((raw >> 23) & 255) - 127;
    if (exponent < -14) return static_cast<std::uint16_t>(sign | int(std::ldexp(std::abs(value), 24)));
    return static_cast<std::uint16_t>(sign | ((exponent + 15) << 10) | ((raw >> 13) & 1023));
}

constexpr int maxDimension = 8192;
constexpr std::size_t maxPixels = 16000000;

// Python's round and NumPy's rint use ties-to-even, independently of the
// fractional station or rasterisation direction.
inline int nearestInteger(double value)
{
    const auto integral = static_cast<int>(std::floor(value));
    const double fraction = value - integral;
    return integral + (fraction > 0.5 || (fraction == 0.5 && integral % 2 != 0));
}

inline std::size_t wrap(std::ptrdiff_t index, std::size_t count)
{
    const auto size = static_cast<std::ptrdiff_t>(count);
    index %= size;
    return static_cast<std::size_t>(index < 0 ? index + size : index);
}

struct Pixel { int x, y; };

inline Pixel toPixel(CircuitPoint p)
{
    return {nearestInteger(p.x * Circuit::cellsPerMetre - 0.5),
            nearestInteger(p.y * Circuit::cellsPerMetre - 0.5)};
}

inline void rasterLine(std::vector<std::uint8_t>& cells, int columns, int rows,
                       Pixel a, Pixel b, std::uint8_t ink, int width = 1)
{
    const int dx = std::abs(b.x - a.x), dy = std::abs(b.y - a.y);
    const bool normalX = dy >= dx;
    const int sx = a.x < b.x ? 1 : -1, sy = a.y < b.y ? 1 : -1;
    int error = dx - dy;
    for (;;) {
        for (int step = -(width - 1) / 2; step <= width / 2; ++step) {
            const int x = a.x + (normalX ? step : 0);
            const int y = a.y + (normalX ? 0 : step);
            if (x >= 0 && y >= 0 && x < columns && y < rows) {
                cells[static_cast<std::size_t>(y) * columns + x] = ink;
            }
        }
        if (a.x == b.x && a.y == b.y) break;
        const int twice = 2 * error;
        if (twice > -dy) { error -= dy; a.x += sx; }
        if (twice < dx) { error += dx; a.y += sy; }
    }
}

// Match the legacy polygon raster's alternating edge rounding in winding
// order, then fill inclusive spans between the sorted intersections.
inline void rasterPolygon(std::vector<std::uint8_t>& cells, int columns, int rows,
                          std::span<const Pixel> polygon, std::uint8_t ink)
{
    const auto [bottom, top] = std::minmax_element(polygon.begin(), polygon.end(),
        [](Pixel a, Pixel b) { return a.y < b.y; });
    const auto line = [&](int x, int end, int y) {
        if (y < 0 || y >= rows || x >= columns || end < 0) return;
        auto row = cells.begin() + static_cast<std::ptrdiff_t>(y) * columns;
        std::fill(row + std::max(x, 0), row + std::min(end + 1, columns), ink);
    };
    if (bottom->y == top->y) {
        const auto [left, right] = std::ranges::minmax_element(polygon, {}, &Pixel::x);
        line(left->x, right->x, bottom->y);
        return;
    }
    std::vector<int> intersections;
    intersections.reserve(polygon.size());
    for (int y = std::max(bottom->y, 0); y <= std::min(top->y, rows - 1); ++y) {
        intersections.clear();
        for (std::size_t j = 0, previous = polygon.size() - 1; j < polygon.size(); previous = j++) {
            auto a = polygon[previous], b = polygon[j];
            if (a.y > b.y) std::swap(a, b);
            if (a.y != b.y && a.y <= y && (y < b.y || (y == b.y && y == top->y))) {
                const float offset = float((y - a.y) * (b.x - a.x)) / float(b.y - a.y);
                intersections.push_back(a.x + static_cast<int>(intersections.size() % 2 ? std::ceil(offset) : std::floor(offset)));
            }
        }
        std::sort(intersections.begin(), intersections.end());
        for (std::size_t j = 1; j < intersections.size(); j += 2) {
            line(intersections[j - 1], intersections[j], y);
        }
    }
    for (std::size_t j = 0; j < polygon.size(); ++j) {
        const auto a = polygon[j], b = polygon[(j + 1) % polygon.size()];
        if (a.y == b.y && a.y > bottom->y && a.y < top->y) line(std::min(a.x, b.x), std::max(a.x, b.x), a.y);
    }
}

} // namespace df::circuit_detail
