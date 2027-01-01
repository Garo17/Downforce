#include "circuit_raster.hpp"
#include "circuit_period.hpp"

#include <bit>
#include <numbers>
#include <numeric>
#include <set>
#include <tuple>

namespace df {
namespace {

using circuit_detail::nearestInteger;
using circuit_detail::wrap;
constexpr auto roadPixel = static_cast<std::uint8_t>(DrivingSurface::road);

std::string utf8(const std::filesystem::path& path)
{
    const auto encoded = path.u8string();
    return {encoded.begin(), encoded.end()};
}

std::string lowercase(std::string text)
{
    for (auto& character : text) if (character >= 'A' && character <= 'Z') character += 'a' - 'A';
    return text;
}

bool layerFile(const std::filesystem::path& path)
{
    const auto stem = lowercase(utf8(path.stem()));
    return stem.ends_with(".height") || stem.ends_with(".surface") || stem.ends_with(".bumps")
        || stem.ends_with(".drainage") || stem.ends_with(".route") || stem.ends_with(".geometry")
        || stem.ends_with(".report");
}

std::pair<std::vector<CircuitPoint>, double> sampleLoop(std::span<const CircuitPoint> points, double spacing)
{
    std::vector<double> stations(points.size() + 1);
    for (std::size_t i = 0; i < points.size(); ++i) {
        stations[i + 1] = stations[i] + (points[(i + 1) % points.size()] - points[i]).length();
    }
    const double length = stations.back();
    if (!std::isfinite(length) || length < 12) throw std::runtime_error("Mark a longer circuit before setting the start.");
    if (length / spacing > 1000000) throw std::runtime_error("Circuit route is too long to sample.");
    const int count = std::max(24, nearestInteger(length / spacing));
    const double increment = length / count;
    std::vector<CircuitPoint> samples;
    samples.reserve(count);
    std::size_t index = 0;
    for (int i = 0; i < count; ++i) {
        const double station = increment * i;
        while (stations[index + 1] <= station) ++index;
        const auto& a = points[index];
        const auto& b = points[(index + 1) % points.size()];
        const double distance = station - stations[index];
        const double span = stations[index + 1] - stations[index];
        samples.push_back({a.x + (b.x - a.x) / span * distance, a.y + (b.y - a.y) / span * distance});
    }
    return {std::move(samples), length};
}

std::size_t closest(std::span<const CircuitPoint> route, CircuitPoint point)
{
    const auto nearest = std::ranges::min_element(route, {}, [point](CircuitPoint p) {
        const auto delta = p - point;
        return delta.dot(delta);
    });
    return static_cast<std::size_t>(nearest - route.begin());
}

using Neighbours = std::array<int, 8>;

std::array<std::array<bool, 256>, 2> thinningRules()
{
    std::array<std::array<bool, 256>, 2> rule{};
    for (unsigned int mask = 0; mask < 256; ++mask) {
        const int count = std::popcount(mask);
        const int edges = std::popcount((mask ^ ((mask << 1) | (mask >> 7))) & 255);
        const bool simple = count >= 2 && count <= 6 && edges == 2;
        const bool north = (mask & 1) != 0, east = (mask & 4) != 0;
        const bool south = (mask & 16) != 0, west = (mask & 64) != 0;
        rule[0][mask] = simple && !(east && south && (north || west));
        rule[1][mask] = simple && !(north && west && (east || south));
    }
    return rule;
}

void thin(std::vector<std::uint8_t>& pixels, int stride, const Neighbours& offsets)
{
    static const auto rules = thinningRules();
    std::vector<std::uint8_t> code(pixels.size()), interior(pixels.size());
    std::vector<int> boundary, deleted;
    for (int p = stride + 1; p < static_cast<int>(pixels.size()) - stride - 1; ++p) {
        if (!pixels[p]) continue;
        unsigned mask = 0;
        for (unsigned bit = 0; bit < offsets.size(); ++bit) mask |= unsigned(pixels[p + offsets[bit]]) << bit;
        code[p] = static_cast<std::uint8_t>(mask);
        if (mask == 255) interior[p] = 1;
        else boundary.push_back(p);
    }
    for (;;) {
        bool changed = false;
        for (const auto& rule : rules) {
            deleted.clear();
            auto keep = boundary.begin();
            for (const int p : boundary) {
                if (rule[code[p]]) deleted.push_back(p);
                else *keep++ = p;
            }
            if (deleted.empty()) continue;
            changed = true;
            boundary.erase(keep, boundary.end());
            for (const int p : deleted) pixels[p] = 0;
            for (unsigned bit = 0; bit < offsets.size(); ++bit) {
                for (const int p : deleted) {
                    const int near = p - offsets[bit];
                    code[near] ^= static_cast<std::uint8_t>(1u << bit);
                    if (interior[near]) {
                        interior[near] = 0;
                        boundary.push_back(near);
                    }
                }
            }
        }
        if (!changed) return;
    }
}

std::vector<CircuitPoint> centreLoop(std::span<const std::uint8_t> cells, int columns, int rows)
{
    const int stride = columns + 2;
    const Neighbours offsets{-stride, 1 - stride, 1, 1 + stride, stride, stride - 1, -1, -stride - 1};
    std::vector<std::uint8_t> pixels(static_cast<std::size_t>(rows + 2) * stride);
    for (int y = 0; y < rows; ++y) {
        for (int x = 0; x < columns; ++x) pixels[(y + 1) * stride + x + 1] = cells[y * columns + x] == roadPixel;
    }
    thin(pixels, stride, offsets);

    // Remove diagonal shortcuts across right angles, then prune dead ends.
    std::vector<std::uint8_t> graph(pixels.size()), seen(pixels.size());
    std::vector<int> vertices, leaves;
    for (int p = stride + 1; p < static_cast<int>(pixels.size()) - stride - 1; ++p) {
        if (!pixels[p]) continue;
        vertices.push_back(p);
        for (unsigned bit = 0; bit < offsets.size(); ++bit) {
            if (!pixels[p + offsets[bit]]) continue;
            if (bit % 2 && (pixels[p + offsets[bit - 1]] || pixels[p + offsets[(bit + 1) % 8]])) continue;
            graph[p] |= static_cast<std::uint8_t>(1u << bit);
        }
        if (std::popcount(graph[p]) < 2) leaves.push_back(p);
    }
    while (!leaves.empty()) {
        const int p = leaves.back();
        leaves.pop_back();
        const unsigned links = graph[p];
        graph[p] = 0;
        for (unsigned bit = 0; bit < offsets.size(); ++bit) {
            if (!(links & (1u << bit))) continue;
            const int near = p + offsets[bit];
            graph[near] &= static_cast<std::uint8_t>(~(1u << ((bit + 4) % 8)));
            if (std::popcount(graph[near]) == 1) leaves.push_back(near);
        }
    }

    // The longest simple planar face retains the racing loop at pit branches.
    std::vector<int> walk, best;
    for (const int start : vertices) {
        for (unsigned bit = 0; bit < offsets.size(); ++bit) {
            if (!(graph[start] & (1u << bit)) || (seen[start] & (1u << bit))) continue;
            walk.clear();
            int p = start;
            unsigned next = bit;
            while (!(seen[p] & (1u << next))) {
                seen[p] |= static_cast<std::uint8_t>(1u << next);
                walk.push_back(p);
                p += offsets[next];
                next = (next + 4) % 8;
                do { next = (next + 7) % 8; } while (!(graph[p] & (1u << next)));
            }
            if (walk.size() > best.size() && std::set(walk.begin(), walk.end()).size() == walk.size()) best = walk;
        }
    }
    if (best.size() < 24) return {};
    std::int64_t area = 0;
    std::vector<CircuitPoint> points;
    points.reserve(best.size());
    for (std::size_t i = 0; i < best.size(); ++i) {
        const int a = best[i], b = best[(i + 1) % best.size()];
        area += (a % stride) * (b / stride) - (a / stride) * (b % stride);
        points.push_back({(a % stride - 0.5) / Circuit::cellsPerMetre, (a / stride - 0.5) / Circuit::cellsPerMetre});
    }
    if (area < 0) std::ranges::reverse(points);
    return points;
}

} // namespace

Circuit Circuit::load(const std::filesystem::path& source, bool builtInAdelaide)
{
    Circuit circuit;
    circuit.path = source;
    // Use the same start and direction for garage previews, careers, practice and training.
    const auto loadRoute=[&] {
        auto filename=source.stem();
        filename+=".route.json";
        const auto edits=source.parent_path()/filename;
        if (std::filesystem::is_regular_file(edits)) circuit.applyEdits(read_json(edits,16u<<20));
    };
    const auto extension = lowercase(utf8(source.extension()));
    if (extension == ".json" && !layerFile(source)) {
        circuit.loadDesigned(builtInAdelaide && lowercase(utf8(source.stem())) == "adelaide_1995");
        loadRoute();
        return circuit;
    }
    if (extension != ".png") throw std::runtime_error("Choose a circuit PNG or Track Designer JSON.");
    if (layerFile(source)) throw std::runtime_error("Open the base circuit PNG. Its matching layers load automatically.");
    circuit.name = utf8(source.stem());
    std::ranges::replace(circuit.name, '_', ' ');
    circuit.loadPainted();
    auto loop = centreLoop(circuit.cells, circuit.columns, circuit.rows);
    if (loop.empty()) {
        loadRoute();
        return circuit;
    }
    std::vector<CircuitPoint> smoothed(loop.size());
    for (const int distance : {1, 2, 3}) {
        for (std::size_t i = 0; i < loop.size(); ++i) {
            const auto index = static_cast<std::ptrdiff_t>(i);
            const auto next = (loop[i] * 2 + loop[wrap(index + distance, loop.size())] + loop[wrap(index - distance, loop.size())]) * 0.25;
            smoothed[i] = circuit.surfaceAt(next.x, next.y) == DrivingSurface::road ? next : loop[i];
        }
        loop.swap(smoothed);
    }
    std::tie(circuit.base_, circuit.length) = sampleLoop(loop, 1);
    const auto count = circuit.base_.size();
    const auto span = std::min<std::ptrdiff_t>(35, static_cast<std::ptrdiff_t>(count / 8));
    double greatest = -1;
    CircuitPoint anchor;
    for (std::size_t i = 0; i < count; ++i) {
        const auto index = static_cast<std::ptrdiff_t>(i);
        const auto chord = circuit.base_[wrap(index - span, count)] - circuit.base_[wrap(index + span, count)];
        const double squared = chord.dot(chord);
        if (squared > greatest) {
            greatest = squared;
            anchor = circuit.base_[i];
        }
    }
    circuit.setStart(anchor.x, anchor.y);
    loadRoute();
    return circuit;
}

std::optional<std::size_t> Circuit::cellIndex(double x, double y) const
{
    if (!(x >= 0 && y >= 0 && x < width && y < height)) return {};
    return static_cast<std::size_t>(y * cellsPerMetre) * columns + static_cast<std::size_t>(x * cellsPerMetre);
}

CircuitPoint CircuitDeck::local(double x, double y) const
{
    const auto delta = CircuitPoint{x, y} - center;
    return {delta.dot(forward), forward.cross(delta)};
}

CircuitPoint CircuitDeck::point(double along, double across) const
{
    return center + forward * along + forward.right() * across;
}

double CircuitDeck::elevation(double along) const
{
    const double fraction = (std::abs(along) - halfDeck) / ramp;
    if (fraction <= 0) return height;
    if (fraction >= 1) return 0;
    return height * (1 + std::cos(std::numbers::pi * fraction)) / 2;
}

std::optional<std::pair<double, bool>> Circuit::deckContact(double x, double y, double reference) const
{
    for (const auto& deck : decks) {
        const auto [along, across] = deck.local(x, y);
        if (std::abs(along) > deck.extent() || std::abs(across) > deck.halfWidth + 1.2) continue;
        const double z = deck.elevation(along);
        if (reference + 0.10 >= z / 2) return std::pair(z, std::abs(across) <= deck.halfWidth);
    }
    return {};
}

DrivingSurface Circuit::surfaceAt(double x, double y, std::optional<double> reference) const
{
    const auto* surface = &cells;
    if (reference && !decks.empty()) {
        if (const auto contact = deckContact(x, y, *reference)) {
            return contact->second ? DrivingSurface::road : DrivingSurface::runoff;
        }
        surface = &groundCells;
    }
    if (const auto index = cellIndex(x, y)) return static_cast<DrivingSurface>((*surface)[*index]);
    return DrivingSurface::barrier;
}

bool Circuit::racingSurfaceAt(double x, double y, std::optional<double> reference) const
{
    if (surfaceAt(x, y, reference) != DrivingSurface::road) return false;
    if (!pitSurface_.empty()) {
        if (const auto index = cellIndex(x, y); index && pitSurface_[*index]) return false;
    }
    if (!adelaide) return true;
    const CircuitPoint point{x, y};
    const auto index = closest(base_, point);
    const auto delta = base_[index] - point;
    const double limit = timingWidths_[index][0] + 0.25;
    return delta.dot(delta) <= limit * limit;
}

double Circuit::layerAt(std::string_view layerName, double x, double y, double fallback) const
{
    const auto layer = layers.find(layerName);
    const auto cell = cellIndex(x, y);
    return layer != layers.end() && cell ? layer->second[*cell] : fallback;
}

double Circuit::heightAt(double x, double y) const { return layerAt("height", x, y, 0); }
double Circuit::gripAt(double x, double y) const { return layerAt("surface", x, y, 1); }
double Circuit::drainageAt(double x, double y) const { return layerAt("drainage", x, y, 0.5); }

double Circuit::drivingHeight(double x, double y, double reference) const
{
    const auto contact = deckContact(x, y, reference);
    return contact ? contact->first : heightAt(x, y);
}

double Circuit::bumpAt(double x, double y) const
{
    if (kerbs.empty() || layers.contains("bumps")) return layerAt("bumps", x, y, 0);
    if (!cellIndex(x, y) || surfaceAt(x, y) == DrivingSurface::barrier) return 0;
    const auto bucket = kerbBuckets_.find({static_cast<int>(std::floor(x / 4)), static_cast<int>(std::floor(y / 4))});
    double bump = 0;
    if (bucket != kerbBuckets_.end()) {
        for (const auto index : bucket->second) bump = std::max(bump, kerbs[index].rise(x, y));
    }
    return bump;
}

WheelRoad Circuit::wheelRoad(double x, double y, std::optional<double> reference) const
{
    WheelRoad sample;
    sample.height = reference ? drivingHeight(x, y, *reference) : heightAt(x, y);
    sample.bump = bumpAt(x, y);
    sample.surfaceGrip = gripAt(x, y);
    sample.surface = surfaceAt(x, y, reference);
    return sample;
}

std::vector<CircuitPoint> Circuit::wallsNear(double x, double y, double radius, std::optional<double> reference) const
{
    std::vector<CircuitPoint> walls;
    if (!std::isfinite(x) || !std::isfinite(y) || !(radius > 0 && radius <= 1000)
        || x < -radius || x > width + radius || y < -radius || y > height + radius) return walls;
    const int xmin = static_cast<int>(std::floor((x - radius) * cellsPerMetre));
    const int xmax = static_cast<int>(std::floor((x + radius) * cellsPerMetre)) + 1;
    const int ymin = static_cast<int>(std::floor((y - radius) * cellsPerMetre));
    const int ymax = static_cast<int>(std::floor((y + radius) * cellsPerMetre)) + 1;
    const auto point = [](int ix, int iy) { return CircuitPoint{(ix + 0.5) / cellsPerMetre, (iy + 0.5) / cellsPerMetre}; };
    // On the lower road the overhead deck must not punch a hole in a
    // barrier. The deck has its own rails, sampled separately below.
    const auto& obstacles = reference && !decks.empty() && !deckContact(x, y, *reference) ? groundCells : cells;
    const auto groundWall = [&](int ix, int iy) {
        const auto p = point(ix, iy);
        if (surfaceAt(p.x, p.y, reference) == DrivingSurface::barrier) walls.push_back(p);
    };
    if (xmin >= 0 && ymin >= 0 && xmax <= columns && ymax <= rows) {
        for (int iy=ymin;iy<ymax;++iy) {
            const auto* row=obstacles.data()+std::size_t(iy)*columns;
            for (int ix=xmin;ix<xmax;++ix)
                if (row[ix]==std::uint8_t(DrivingSurface::barrier)) walls.push_back(point(ix,iy));
        }
    } else {
        for (int ix = xmin; ix < xmax; ++ix) for (int iy = ymin; iy < ymax; ++iy) groundWall(ix, iy);
    }
    if (!reference) return walls;
    const int deckXmax = static_cast<int>(std::ceil((x + radius) * cellsPerMetre));
    const int deckYmax = static_cast<int>(std::ceil((y + radius) * cellsPerMetre));
    for (const auto& deck : decks) {
        const auto local = deck.local(x, y);
        const double rail = deck.halfWidth + 0.25;
        if (std::abs(local.x) > deck.extent() + radius || std::abs(std::abs(local.y) - rail) > radius
            || *reference + 0.10 < deck.elevation(local.x) / 2) continue;
        for (int ix = xmin; ix < deckXmax; ++ix) {
            for (int iy = ymin; iy < deckYmax; ++iy) {
                const auto p = point(ix, iy);
                const auto [along, across] = deck.local(p.x, p.y);
                if (std::abs(along) <= deck.extent() && std::abs(std::abs(across) - rail) <= 0.25) walls.push_back(p);
            }
        }
    }
    return walls;
}

void Circuit::setRoute(std::span<const CircuitPoint> points)
{
    if (designHalfWidth) throw std::runtime_error("Edit the Track Designer JSON to change this route.");
    if (points.size() < 3 || std::ranges::any_of(points, [](CircuitPoint p) { return !std::isfinite(p.x) || !std::isfinite(p.y); })) {
        throw std::runtime_error("Place at least three distinct points on the road.");
    }
    std::set<std::pair<double, double>> distinct;
    for (const auto p : points) {
        if (surfaceAt(p.x, p.y) != DrivingSurface::road) throw std::runtime_error("Place every route point on white road.");
        distinct.emplace(p.x, p.y);
    }
    if (distinct.size() < 3) throw std::runtime_error("Place at least three distinct points on the road.");
    const auto [test, checkLength] = sampleLoop(points, 0.25);
    if (std::ranges::any_of(test, [this](CircuitPoint p) { return surfaceAt(p.x, p.y) != DrivingSurface::road; })) {
        throw std::runtime_error("Route leaves the road. Add points around bends.");
    }
    auto [samples, distance] = sampleLoop(points, 1);
    auto oldBase = std::exchange(base_, std::move(samples));
    const auto oldLength = std::exchange(length, distance);
    try { setStart(points.front().x, points.front().y); }
    catch (...) {
        base_ = std::move(oldBase);
        length = oldLength;
        throw;
    }
    manual_.assign(points.begin(), points.end());
    if (!kerbs.empty()) {
        kerbs.clear();
        kerbBuckets_.clear();
        prepareKerbs();
    }
}

void Circuit::rerouteVenue(std::span<const CircuitPoint> points)
{
    const auto first = points.front();
    std::tie(base_, length) = sampleLoop(points, 1);
    if (reverse) std::reverse(base_.begin() + 1, base_.end());
    if (!baseElevations_.empty()) baseElevations_.assign(base_.size(), 0);
    setStart(first.x, first.y, reverse);
    if (turns) *turns += 3;
}

CircuitPoint Circuit::direction(std::ptrdiff_t index) const
{
    const auto turn = static_cast<std::ptrdiff_t>(std::min<std::size_t>(3, route.size() / 8));
    const auto chord = route[wrap(index + turn, route.size())] - route[wrap(index - turn, route.size())];
    const auto span = chord.length();
    if (span < 1e-6) throw std::runtime_error("Route doubles back. Move the points farther apart.");
    return chord * (1 / span);
}

std::array<double, 2> Circuit::routeWidths(std::size_t index, bool splitApron) const
{
    if (designHalfWidth) {
        if (timingWidths_.empty()) return {*designHalfWidth, *designHalfWidth};
        const auto sides = timingWidths_[routeOrder_[index]];
        return reverse ? std::array{sides[1], sides[0]} : sides;
    }
    const auto center = route[index];
    const auto forward = direction(static_cast<std::ptrdiff_t>(index));
    const auto normal = forward.right();
    const double infinity = std::numeric_limits<double>::infinity();
    std::array widths{infinity, infinity};
    if (splitApron) {
        auto a = route.back() - center;
        for (std::size_t k = 0, j = route.size() - 1; k < route.size(); j = k++) {
            const auto b = route[k] - center;
            const double start = a.dot(forward), finish = b.dot(forward);
            if (j != index && k != index && (start < 0) != (finish < 0)) {
                const double side = (a + (b - a) * (start / (start - finish))).dot(normal);
                if (side < 0) widths[0] = std::min(widths[0], -side / 2);
                if (side > 0) widths[1] = std::min(widths[1], side / 2);
            }
            a = b;
        }
    }
    for (std::size_t side = 0; side < widths.size(); ++side) {
        const auto step = normal * (side == 0 ? -1 : 1);
        const auto inside = [&](double distance) {
            const auto p = center + step * distance;
            return surfaceAt(p.x, p.y) == DrivingSurface::road;
        };
        double high = 0.2;
        while (high < widths[side] && inside(high)) high += 0.2;
        if (inside(high)) continue;
        double low = high - 0.2;
        for (int iteration = 0; iteration < 10; ++iteration) {
            const double middle = (low + high) * 0.5;
            if (inside(middle)) low = middle;
            else high = middle;
        }
        widths[side] = std::min(high, widths[side]);
    }
    return widths;
}

void Circuit::setStart(double x, double y, bool reversed)
{
    if (base_.empty()) throw std::runtime_error("Mark the route before setting a start line.");
    if (!std::isfinite(x) || !std::isfinite(y)) throw std::runtime_error("Start line coordinates must be finite.");
    const auto anchor = static_cast<std::ptrdiff_t>(closest(base_, {x, y}));
    const auto count = base_.size();
    if (!decks.empty()) {
        for (int i = -45; i <= 45; ++i) {
            const auto p = base_[wrap(anchor + i, count)];
            if (std::ranges::any_of(decks, [&](const auto& deck) {
                    const auto [along, across] = deck.local(p.x, p.y);
                    return std::abs(along) <= deck.extent() && std::abs(across) <= deck.halfWidth + 1;
                })) {
                throw std::runtime_error("Place the starting grid on a ground-level straight away from bridge ramps.");
            }
        }
    }
    std::vector<CircuitPoint> ordered;
    std::vector<double> elevations;
    std::vector<std::size_t> order;
    ordered.reserve(count);
    elevations.reserve(baseElevations_.size());
    order.reserve(count);
    for (std::size_t i = 0; i < count; ++i) {
        const auto index = wrap(anchor + (reversed ? -1 : 1) * static_cast<std::ptrdiff_t>(i), count);
        order.push_back(index);
        ordered.push_back(base_[index]);
        if (!baseElevations_.empty()) elevations.push_back(baseElevations_[index]);
    }
    auto previousRoute = std::exchange(route, std::move(ordered));
    auto previousElevations = std::exchange(routeElevations, std::move(elevations));
    auto previousOrder = std::exchange(routeOrder_, std::move(order));
    const auto previousDirection = std::exchange(reverse, reversed);
    try {
        const int gateCount = std::clamp(nearestInteger(length / 65), 4, 32);
        std::vector<int> stations;
        for (int i = 0; i < gateCount; ++i) stations.push_back(nearestInteger(i * double(count) / gateCount));
        for (const auto point : worksMarkers) {
            const int station = static_cast<int>(closest(route, point));
            const int margin = nearestInteger(6 * double(count) / length);
            if (station < margin || station > static_cast<int>(count) - margin) continue;
            std::erase_if(stations, [&](int index) { return index != 0 && std::abs(station - index) < margin; });
            stations.push_back(station);
        }
        std::ranges::sort(stations);
        std::vector<CircuitGate> checkpoints;
        checkpoints.reserve(stations.size());
        for (const int station : stations) {
            const auto center = route[station];
            const auto forward = direction(station);
            const auto normal = forward.right();
            const auto [left, right] = routeWidths(station, true);
            const auto z = decks.empty() ? std::nullopt : std::optional(routeElevations[station]);
            checkpoints.push_back({center, forward, center - normal * left, center + normal * right, z});
        }
        const int start = -std::max(1, nearestInteger(std::min(5.0, length / gateCount * 0.4) * double(count) / length));
        const auto heading = direction(start);
        spawn = CircuitSpawn{route[wrap(start, count)], std::atan2(heading.y, heading.x)};
        gates = std::move(checkpoints);
    } catch (...) {
        route = std::move(previousRoute);
        routeElevations = std::move(previousElevations);
        routeOrder_ = std::move(previousOrder);
        reverse = previousDirection;
        throw;
    }
}

std::vector<Node> Circuit::nodes() const
{
    std::vector<Node> result;
    result.reserve(route.size());
    for (std::size_t i = 0; i < route.size(); ++i) {
        const auto p = route[i];
        const double elevation = decks.empty() ? heightAt(p.x, p.y) : routeElevations[i];
        const auto [left, right] = routeWidths(i, false);
        result.push_back({float(p.x), float(p.y), float(elevation), float(left), float(right)});
    }
    return result;
}

Json Circuit::edits() const
{
    if (route.empty()) throw std::runtime_error("Trace the route first.");
    auto points = Json::array();
    for (const auto point : manual_) points.push_back(Json::array({point.x, point.y}));
    return Json::object({{"version", 1}, {"manual", std::move(points)},
                         {"start", Json::array({route.front().x, route.front().y})}, {"reverse", reverse}});
}

void Circuit::applyEdits(const Json& document)
{
    if (document.value("version", 0) != 1) throw std::runtime_error("Unsupported circuit edit version.");
    const auto point = [](const Json& value) {
        if (!value.is_array() || value.size() != 2) throw std::runtime_error("Expected a circuit point with x and y coordinates.");
        return CircuitPoint{value[0].as_number(), value[1].as_number()};
    };
    std::vector<CircuitPoint> manual;
    for (const auto& item : document.at("manual").as_array()) manual.push_back(point(item));
    const auto start = point(document.at("start"));
    const auto reversed = document.at("reverse").as_bool();
    // Apply the pair of edits together when either validation can fail.
    if (manual.empty()) setStart(start.x, start.y, reversed);
    else {
        auto candidate = *this;
        candidate.setRoute(manual);
        candidate.setStart(start.x, start.y, reversed);
        *this = std::move(candidate);
    }
}

std::optional<CircuitCrossing> CircuitGate::crossing(CircuitPoint from, CircuitPoint to) const
{
    const double before = (from - center).dot(forward), after = (to - center).dot(forward);
    if ((before < 0) == (after < 0)) return {};
    const double t = before / (before - after);
    const auto point = from + (to - from) * t;
    if ((point - a).dot(point - b) <= 1e-8) return CircuitCrossing{t, before < 0};
    return {};
}

CircuitLapTimer::CircuitLapTimer(const Circuit& circuit) : gates_(circuit.gates)
{
    if (gates_.size() < 2) throw std::runtime_error("A timed lap needs a route and checkpoints.");
    if (!circuit.originalPeriod()) return;
    const auto& pit=*circuit.period;
    for (std::size_t i=0;i<gates_.size();++i) {
        const double s=std::remainder(double(i)*circuit.length/gates_.size(),circuit.length);
        if (s<pit.entry || s>pit.exit) continue;
        const double u=pit.laneDistance(s);
        const auto p=pit.point(u),f=pit.axis(u);
        // A fork may still overlap the road at its centre while one edge
        // already lies off the main loop. Use both checkpoint strips there.
        // A shared finish line (Phoenix) must issue only one lap stamp.
        if (!i && circuit.racingSurfaceAt(p.x,p.y)) {
            auto& gate=gates_.front();
            const auto normal=gate.forward.right();
            const double lateral=normal.dot(p-gate.center);
            const double reach=pit.width*.5/std::max(.7,f.dot(gate.forward));
            if (lateral-reach<(gate.a-gate.center).dot(normal)) gate.a=gate.center+normal*(lateral-reach);
            if (lateral+reach>(gate.b-gate.center).dot(normal)) gate.b=gate.center+normal*(lateral+reach);
            continue;
        }
        const auto side=f.right()*(pit.width*.5);
        pitGates_.emplace_back(i,CircuitGate{p,f,p-side,p+side,{}});
    }
}

CircuitLapTimer::Event CircuitLapTimer::step(CircuitPoint from, CircuitPoint to, double dt, std::optional<double> reference)
{
    missedCheckpoint = false;
    std::vector<std::tuple<double, std::size_t, bool>> hits;
    for (std::size_t i = 0; i < gates_.size(); ++i) {
        const auto& gate = gates_[i];
        if (reference && gate.elevation && std::abs(*reference - *gate.elevation) > 1) continue;
        if (const auto hit = gate.crossing(from, to)) hits.emplace_back(hit->fraction, i, hit->forward);
    }
    for (const auto& [i,gate]:pitGates_) {
        if (const auto hit=gate.crossing(from,to)) hits.emplace_back(hit->fraction,i,hit->forward);
    }
    std::ranges::sort(hits);
    auto event = Event::none;
    forwardLine_.reset();
    double previous = 0;
    const auto record=[&](std::size_t gate,double fraction) {
        if (raceClock_<0) return;
        const auto count=gates_.size(),index=laps*count+gate;
        if (passages_.empty()) passages_.resize(count*2);
        if (!gate) for (std::size_t k=1;k<count;++k) passages_[(index+k)%passages_.size()].at=-1;
        passages_[index%passages_.size()]={index,raceClock_-(1-fraction)*dt,progress_+fraction*travel_};
    };
    for (const auto& [fraction, i, forward] : hits) {
        if (active) elapsed += (fraction - previous) * dt;
        previous = fraction;
        if (i == 0) {
            if (forward) {
                event = start();
                record(0,fraction);
                if (raceClock_>=0) {
                    forwardLine_=raceClock_-(1-fraction)*dt;
                    if (event==Event::lap || event==Event::best) {
                        validLaps_.resize(laps+1,-1);
                        validLaps_[laps]=*forwardLine_;
                    }
                }
            }
            else {
                invalid = true;
                active = false;
                nextGate = 0;
                message = "Wrong way across the line";
                event = Event::invalid;
            }
        } else if (forward && active && !invalid) {
            if (i == nextGate) {record(i,fraction);nextGate = (i + 1) % gates_.size();}
            else if (nextGate > 0 && nextGate < i) {
                invalid = missedCheckpoint = true;
                message = "Missed checkpoint " + std::to_string(nextGate);
                nextGate = 0;
                event = Event::invalid;
            }
        }
    }
    if (active) elapsed += (1 - previous) * dt;
    return event;
}

CircuitLapTimer::Event CircuitLapTimer::start()
{
    Event event;
    if (!active || invalid) {
        message = "Timing started";
        event = Event::start;
    } else if (nextGate) {
        missedCheckpoint = true;
        message = "Missed checkpoint " + std::to_string(nextGate);
        event = Event::invalid;
    } else {
        last = elapsed;
        ++laps;
        if (!best || *last < *best) {
            best = last;
            message = "Personal best";
            event = Event::best;
        } else {
            message = "Lap complete";
            event = Event::lap;
        }
    }
    active = true;
    invalid = false;
    nextGate = 1;
    elapsed = 0;
    return event;
}

std::filesystem::path resolveCircuit(const std::filesystem::path& circuitsDirectory, std::string_view stem,
                                     const std::filesystem::path& optionalHome)
{
    const auto letterOrDigit = [](const char c) {
        return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9');
    };
    if (stem.empty() || stem.size() > 36 || !letterOrDigit(stem.front()) || std::ranges::any_of(stem, [&](const char c) {
        return !letterOrDigit(c) && c != ' ' && c != '_' && c != '-';
    })) throw std::runtime_error("Invalid campaign circuit name.");
    for (const auto& folder : {optionalHome.empty() ? std::filesystem::path{} : optionalHome / "circuits", circuitsDirectory}) {
        if (folder.empty() || !std::filesystem::is_directory(folder)) continue;
        for (const auto* extension : {".png", ".json"}) {
            const auto path = folder / (std::string(stem) + extension);
            if (std::filesystem::is_regular_file(path) && std::filesystem::canonical(path).parent_path() == std::filesystem::canonical(folder)) return path;
        }
    }
    throw std::runtime_error("Missing circuit " + std::string(stem) + ". Check the campaign circuits folder.");
}

std::vector<std::filesystem::path> listCircuits(const std::filesystem::path& circuitsDirectory,
                                                const std::filesystem::path& optionalCustomDirectory)
{
    std::vector<std::filesystem::path> result;
    const auto add = [&](const std::filesystem::path& path) {
        if (std::filesystem::is_regular_file(path) && std::ranges::find(result, path) == result.end()) result.push_back(path);
    };
    add(circuitsDirectory / "Goldstone.png");
    add(circuitsDirectory / "Mizuki.png");
    for (const auto name : circuitCalendar) add(circuitsDirectory / (std::string(name) + ".png"));
    add(circuitsDirectory / "High_Tor.png");
    const auto scan = [&](const std::filesystem::path& directory, bool jsonOnly) {
        if (directory.empty() || !std::filesystem::is_directory(directory)) return;
        std::vector<std::filesystem::path> sorted;
        for (const auto& entry : std::filesystem::directory_iterator(directory)) {
            const auto extension = lowercase(utf8(entry.path().extension()));
            if ((extension == ".json" || (!jsonOnly && extension == ".png")) && !layerFile(entry.path())) sorted.push_back(entry.path());
        }
        std::ranges::sort(sorted);
        for (const auto& path : sorted) add(path);
    };
    scan(circuitsDirectory, true);
    scan(circuitsDirectory, false);
    scan(optionalCustomDirectory, false);
    return result;
}

} // namespace df
