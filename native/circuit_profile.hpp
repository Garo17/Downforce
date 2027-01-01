#pragma once

#include "circuit.hpp"

#include <algorithm>
#include <cmath>
#include <iterator>
#include <limits>

namespace df::circuit_detail {

// A lap starts on the timing line. Interpolate between successive survey
// stations with matched grades, including the join on the start straight.
struct Profile {
    struct Sample { double s, z, grade = 0; };
    std::vector<Sample> points;
    double line = 0, lap = 0;

    void prepare(double start, double length) {
        line = start;
        lap = length;
        for (std::size_t i = 0; i < points.size(); ++i) {
            const auto& a = points[(i + points.size() - 1) % points.size()];
            auto& b = points[i];
            const auto& c = points[(i + 1) % points.size()];
            const double incoming = (b.z - a.z) / (b.s - a.s + (i == 0 ? lap : 0));
            const double outgoing = (c.z - b.z) / (c.s - b.s + (i + 1 == points.size() ? lap : 0));
            // A harmonic mean prevents overshoot at changes of slope.
            if (incoming * outgoing > 0) b.grade = 2 * incoming * outgoing / (incoming + outgoing);
        }
        points.push_back({lap, points.front().z, points.front().grade});
    }

    double at(double station) const {
        const auto s = std::fmod(std::fmod(station - line, lap) + lap, lap);
        const auto next = std::ranges::upper_bound(points, s, {}, &Sample::s);
        const auto& a = *std::prev(next);
        const auto& b = *next;
        const double gap = b.s - a.s, t = (s - a.s) / gap, u = 1 - t;
        return std::lerp(a.z, b.z, t * t * (3 - 2 * t)) + gap * t * u * (u * a.grade - t * b.grade);
    }
};

// Build a continuous terrain surface through the road and pit lane. Use a
// two-metre grid for the solve, then sample at the collision raster centres.
// This also leaves the renderer and all four contact patches on one surface.
class ProfileTerrain {
    static constexpr float empty = std::numeric_limits<float>::infinity();
    int w_, h_;
    std::vector<float> height_, distance_;

    static float sample(const std::vector<float>& a, int w, double x, double y) {
        const int i = static_cast<int>(x), j = static_cast<int>(y), k = i + w * j;
        const float u = static_cast<float>(x - i), v = static_cast<float>(y - j);
        return std::lerp(std::lerp(a[k], a[k + 1], u), std::lerp(a[k + w], a[k + w + 1], u), v);
    }

    // Interpolate across the unmeasured infield at progressively finer scales.
    static void extend(std::vector<float>& z, int w, int h) {
        if (w <= 3 && h <= 3) {
            const float value = *std::ranges::min_element(z);
            std::ranges::replace(z, empty, value);
            return;
        }
        const int nx = (w + 1) / 2 + 1, ny = (h + 1) / 2 + 1;
        std::vector<float> low(nx * ny, empty);
        for (int j = 0; j < ny; ++j) for (int i = 0; i < nx; ++i) {
            double sum = 0;
            int count = 0;
            for (int y = std::max(0, 2 * j - 1); y <= std::min(h - 1, 2 * j + 1); ++y)
                for (int x = std::max(0, 2 * i - 1); x <= std::min(w - 1, 2 * i + 1); ++x)
                    if (z[x + y * w] != empty) {
                        sum += z[x + y * w];
                        ++count;
                    }
            if (count) low[i + j * nx] = static_cast<float>(sum / count);
        }
        extend(low, nx, ny);
        std::vector<int> unpinned;
        unpinned.reserve(z.size());
        for (int y = 0; y < h; ++y) for (int x = 0; x < w; ++x) {
            const int i = x + y * w;
            if (z[i] != empty) continue;
            z[i] = sample(low, nx, 0.5 * x, 0.5 * y);
            if (x && y && x + 1 < w && y + 1 < h) unpinned.push_back(i);
        }
        for (int pass = 0; pass < 5; ++pass) {
            for (auto i : unpinned) z[i] = (z[i - 1] + z[i + 1] + z[i - w] + z[i + w]) * 0.25f;
        }
    }

public:
    ProfileTerrain(int columns, int rows)
        : w_(columns / 4 + 2), h_(rows / 4 + 2), height_(w_ * h_, empty), distance_(w_ * h_, empty) {}

    void segment(CircuitPoint a, CircuitPoint b, double z0, double z1, double radius) {
        const auto axis = b - a;
        const double len2 = axis.dot(axis);
        if (len2 < 1e-10) return;
        const int x0 = std::max(0, int((std::min(a.x, b.x) - radius) * .5));
        const int y0 = std::max(0, int((std::min(a.y, b.y) - radius) * .5));
        const int x1 = std::min(w_ - 1, int((std::max(a.x, b.x) + radius) * .5));
        const int y1 = std::min(h_ - 1, int((std::max(a.y, b.y) + radius) * .5));
        for (int y = y0; y <= y1; ++y) for (int x = x0; x <= x1; ++x) {
            const int i = x + w_ * y;
            const auto delta = CircuitPoint{2. * x, 2. * y} - a;
            const double t = std::clamp(delta.dot(axis) / len2, 0., 1.);
            const auto normal = delta - axis * t;
            const double d = normal.dot(normal);
            if (d >= distance_[i] || d > radius * radius) continue;
            distance_[i] = static_cast<float>(d);
            height_[i] = static_cast<float>(std::lerp(z0, z1, t));
        }
    }

    void bake(Circuit& c) {
        extend(height_, w_, h_);
        auto& layer = c.layers["height"];
        layer.resize(c.cells.size());
        for (int y = 0; y < c.rows; ++y)
            for (int x = 0; x < c.columns; ++x)
                layer[x + y * c.columns] = sample(height_, w_, (x + .5) / 4, (y + .5) / 4);
    }
};

} // namespace df::circuit_detail
