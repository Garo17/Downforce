#include "circuit_raster.hpp"

namespace df {
namespace {

constexpr double spacing = 1.2;
constexpr double halfLength = 0.76;
constexpr double width = 1.05;
constexpr double height = 0.020;
constexpr double ramp = 0.38;
constexpr double endRamp = 0.16;
constexpr double bucketSize = 4;

std::vector<CircuitPoint> sampleRoute(std::span<const CircuitPoint> route)
{
    std::vector<CircuitPoint> points{route.front()};
    double toGo = spacing;
    for (std::size_t i = 0; i < route.size(); ++i) {
        const auto a = route[i], b = route[(i + 1) % route.size()];
        const auto chord = b - a;
        const double length = std::sqrt(chord.dot(chord));
        if (length < 1e-6) continue;
        while (toGo <= length) {
            points.push_back(a + (b - a) * (toGo / length));
            toGo += spacing;
        }
        toGo -= length;
    }
    return points;
}

} // namespace

CircuitPoint CircuitKerb::point(double along, double across) const
{
    return center + forward * along + forward.right() * (side * across);
}

double CircuitKerb::rise(double x, double y) const
{
    const auto delta = CircuitPoint{x, y} - center;
    const double end = halfLength - std::abs(delta.dot(forward));
    const double offset = side * forward.cross(delta);
    const double edge = std::min(offset, width - offset);
    if (end <= 0 || edge <= 0) return 0;
    const double up = std::min(1.0, edge / ramp), fade = std::min(1.0, end / endRamp);
    return height * up * up * (3 - 2 * up) * fade * fade * (3 - 2 * fade);
}

void Circuit::prepareKerbs()
{
    if (route.empty() || adelaide || !kerbs.empty() || layers.contains("bumps")) return;
    const auto points = sampleRoute(route);
    if (points.size() < 12) return;
    const auto at = [&](std::ptrdiff_t index) { return circuit_detail::wrap(index, points.size()); };
    std::vector<CircuitPoint> directions;
    directions.reserve(points.size());
    for (std::ptrdiff_t i = 0; i < static_cast<std::ptrdiff_t>(points.size()); ++i) {
        const auto chord = points[at(i + 4)] - points[at(i - 4)];
        const double span = std::sqrt(chord.dot(chord));
        directions.push_back(span > 0 ? CircuitPoint{chord.x / span, chord.y / span} : CircuitPoint{1, 0});
    }
    for (std::ptrdiff_t i = 0; i < static_cast<std::ptrdiff_t>(points.size()); ++i) {
        const double bend = directions[at(i - 7)].cross(directions[at(i + 7)]);
        if (std::abs(bend) < 0.15) continue;
        const int side = bend > 0 ? 1 : -1;
        const auto forward = directions[i];
        const auto normal = forward.right() * side;
        const auto sample = [&](double s) {
            const auto p = points[i] + normal * s;
            return surfaceAt(p.x, p.y);
        };
        double t = 0;
        while (t < 20 && sample(t) == DrivingSurface::road) t += 0.25;
        if (t < 2 || t >= 20 || sample(t + 0.4) == DrivingSurface::barrier) continue;
        const auto p = points[i] + normal * (t - 0.5);
        if (std::ranges::any_of(decks, [&](const CircuitDeck& deck) {
            const auto [along, across] = deck.local(p.x, p.y);
            return std::abs(along) <= deck.extent() + 2 && std::abs(across) <= deck.halfWidth + 3;
        })) continue;
        const CircuitKerb patch{static_cast<std::size_t>(i), p, forward, side};
        const std::array corners{patch.point(-halfLength, 0), patch.point(-halfLength, width),
                                 patch.point(halfLength, width), patch.point(halfLength, 0)};
        const auto [left, right] = std::ranges::minmax_element(corners, {}, &CircuitPoint::x);
        const auto [top, bottom] = std::ranges::minmax_element(corners, {}, &CircuitPoint::y);
        const auto cell = [](double value) { return static_cast<int>(std::floor(value / bucketSize)); };
        for (int x = cell(left->x); x <= cell(right->x); ++x) {
            for (int y = cell(top->y); y <= cell(bottom->y); ++y) kerbBuckets_[{x, y}].push_back(kerbs.size());
        }
        kerbs.push_back(patch);
    }
}

} // namespace df
