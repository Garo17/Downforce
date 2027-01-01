#include "circuit_raster.hpp"
#include "arrays.hpp"

#include <numbers>

namespace df {
namespace {

constexpr unsigned apronLevel = 1, chicaneLevel = 2;
constexpr double searchSpan = 80, shiftMetres = 15;
constexpr double cellsPerMetre = Circuit::cellsPerMetre;
constexpr auto runway = static_cast<std::uint8_t>(DrivingSurface::road);
constexpr auto barrier = static_cast<std::uint8_t>(DrivingSurface::barrier);

struct Diversion {
    int xmin, ymin, columns, rows;
    std::vector<std::uint8_t> cells;
    std::vector<CircuitPoint> route;
    CircuitPoint apex;
    std::vector<std::pair<std::size_t, std::size_t>> newRoad;
};

std::vector<std::uint8_t> grow(std::span<const std::uint8_t> mask, int columns, int rows)
{
    std::vector<std::uint8_t> expanded(mask.begin(), mask.end());
    for (int y = 0; y < rows; ++y) {
        for (int x = 0; x < columns; ++x) {
            const auto cell = static_cast<std::size_t>(y) * columns + x;
            if (!mask[cell]) continue;
            if (x > 0) expanded[cell - 1] = 1;
            if (x < columns - 1) expanded[cell + 1] = 1;
            if (y > 0) expanded[cell - columns] = 1;
            if (y < rows - 1) expanded[cell + columns] = 1;
        }
    }
    return expanded;
}

double sinFourth(double progress)
{
    const double wave = std::sin(std::numbers::pi * progress);
    return wave * wave * wave * wave;
}

std::optional<Diversion> repaint(const Circuit& circuit, std::size_t begin, std::size_t end,
                                  CircuitPoint forward, CircuitPoint side, double width)
{
    const auto start = circuit.route[begin], finish = circuit.route[end];
    const double distance = (finish - start).length();
    const int pad = static_cast<int>(std::ceil((width + 3) * cellsPerMetre));
    const std::array corners{start, finish, start + side * shiftMetres, finish + side * shiftMetres};
    const auto [left, right] = std::ranges::minmax_element(corners, {}, &CircuitPoint::x);
    const auto [top, bottom] = std::ranges::minmax_element(corners, {}, &CircuitPoint::y);
    const int xmin = std::max(0, int(left->x * cellsPerMetre) - pad);
    const int ymin = std::max(0, int(top->y * cellsPerMetre) - pad);
    const int xmax = std::min(circuit.columns, int(right->x * cellsPerMetre) + pad + 1);
    const int ymax = std::min(circuit.rows, int(bottom->y * cellsPerMetre) + pad + 1);
    const int columns = xmax - xmin, rows = ymax - ymin;
    const auto size = static_cast<std::size_t>(columns) * rows;
    Diversion plan{xmin, ymin, columns, rows, std::vector<std::uint8_t>(size), {}, {}, {}};
    std::vector<std::uint8_t> newRoad(size);
    bool removed = false;
    for (int y = ymin; y < ymax; ++y) {
        for (int x = xmin; x < xmax; ++x) {
            const auto cell = static_cast<std::size_t>(y) * circuit.columns + x;
            const auto section = static_cast<std::size_t>(y - ymin) * columns + (x - xmin);
            auto& paint = plan.cells[section];
            paint = circuit.cells[cell];
            const CircuitPoint delta{(x + 0.5) / cellsPerMetre - start.x, (y + 0.5) / cellsPerMetre - start.y};
            const double across = delta.dot(side), station = delta.dot(forward);
            const double shift = shiftMetres * sinFourth(std::clamp(station / distance, 0.0, 1.0));
            if (shift <= 0.25 || std::abs(across - shift / 2) > width + shift / 2) continue;
            const int oldX = std::clamp(int((x + 0.5) - shift * side.x * cellsPerMetre), 0, circuit.columns - 1);
            const int oldY = std::clamp(int((y + 0.5) - shift * side.y * cellsPerMetre), 0, circuit.rows - 1);
            const auto source = static_cast<std::size_t>(oldY) * circuit.columns + oldX;
            const bool shifted = std::abs(across - shift) <= width;
            if (shifted && circuit.cells[source] == runway) {
                plan.newRoad.emplace_back(cell, source);
                newRoad[section] = 1;
            }
            removed |= paint == runway && !newRoad[section];
            if (std::abs(across) <= width) paint = 0;
            if (shifted) paint = circuit.cells[source];
        }
    }
    if (!removed) return {};
    auto clear = std::move(newRoad);
    for (int i = 0; i < 4; ++i) clear = grow(clear, columns, rows);
    for (std::size_t i = 0; i < size; ++i) if (clear[i] && plan.cells[i] == barrier) return {};
    plan.route = circuit.route;
    for (std::size_t i = begin; i <= end; ++i) {
        const double progress = (plan.route[i] - start).dot(forward) / distance;
        auto& point = plan.route[i];
        point = point + side * (shiftMetres * sinFourth(progress));
        const int x = int(point.x * cellsPerMetre), y = int(point.y * cellsPerMetre);
        if (x < xmin || x >= xmax || y < ymin || y >= ymax
            || plan.cells[static_cast<std::size_t>(y - ymin) * columns + (x - xmin)] != runway) return {};
    }
    plan.apex = plan.route[begin + (end - begin + 1) / 2];
    return plan;
}

std::optional<Diversion> chicane(const Circuit& circuit)
{
    if (circuit.route.empty() || !circuit.decks.empty() || circuit.wallGap) return {};
    const auto count = circuit.route.size();
    const double step = circuit.length / double(count);
    const auto span = static_cast<std::size_t>(circuit_detail::nearestInteger(searchSpan / step));
    if (count < span + 220) return {};
    std::vector<std::pair<std::size_t, double>> candidates;
    const auto increment = static_cast<std::size_t>(std::max(1, circuit_detail::nearestInteger(3 / step)));
    for (std::size_t i = 135; i < count - span - 95; i += increment) {
        const auto vector = circuit.route[i + span] - circuit.route[i];
        const double length = std::sqrt(vector.dot(vector));
        if (length >= searchSpan * 0.984) candidates.emplace_back(i, length);
    }
    std::ranges::stable_sort(candidates, std::greater{}, [](const auto& item) { return item.second; });
    for (const auto& [begin, length] : candidates) {
        const auto end = begin + span;
        const auto start = circuit.route[begin];
        const auto direction = (circuit.route[end] - start) * (1 / length);
        const auto normal = direction.right();
        const auto original = std::span(circuit.route).subspan(begin, span + 1);
        if (std::ranges::any_of(original, [&](CircuitPoint p) { return std::abs((p - start).dot(normal)) > 2.5; })) continue;
        const auto middle = circuit.route[begin + original.size() / 2];
        double halfWidth = 0;
        for (const int side : {-1, 1}) {
            double width = 13;
            for (int i = 1; i < 25; ++i) {
                const auto p = middle + normal * (side * i / 2.0);
                if (circuit.surfaceAt(p.x, p.y) == DrivingSurface::road) continue;
                width = i / 2.0;
                break;
            }
            halfWidth = std::max(halfWidth, width);
        }
        if (halfWidth < 3 || halfWidth > 11) continue;
        const double width = halfWidth + 9;
        const auto nearby = [&](CircuitPoint p) {
            const auto v = p - start;
            const double along = v.dot(direction), across = std::abs(v.dot(normal));
            return along > 2 && along < length - 2 && across < shiftMetres + width + halfWidth;
        };
        const auto route = std::span(circuit.route);
        if (std::ranges::any_of(route.first(begin), nearby) || std::ranges::any_of(route.subspan(end + 1), nearby)) continue;
        for (const auto side : {normal, normal * -1}) {
            if (auto plan = repaint(circuit, begin, end, direction, side, width)) return plan;
        }
    }
    return {};
}

} // namespace

bool Circuit::canBuildChicane() const
{
    // These two Mario Raceway rasters have fixed scenery and collision plans.
    // Identify the road and walls even after a rename or grid edit.
    if ((columns == 742 && rows == 742 && npz::crc32(cells) == 2836351630u)
        || (columns == 372 && rows == 372 && npz::crc32(cells) == 690235722u)) return false;
    return chicane(*this).has_value();
}

void Circuit::prepareVenue(unsigned level)
{
    if (level == worksLevel) {
        prepareKerbs();
        return;
    }
    if (level > (apronLevel | chicaneLevel) || worksLevel != 0) throw std::runtime_error("Invalid circuit works specification.");
    auto candidate = *this;
    if (level & chicaneLevel) {
        // Saved native seasons may already have approved works on an authored map.
        const auto plan = chicane(candidate);
        if (!plan) throw std::runtime_error(name + " has no safe corridor for its registered chicane.");
        for (int y = 0; y < plan->rows; ++y) {
            const auto i = static_cast<std::ptrdiff_t>(y + plan->ymin) * columns + plan->xmin;
            const auto source = plan->cells.begin() + static_cast<std::ptrdiff_t>(y) * plan->columns;
            std::copy_n(source, plan->columns, candidate.cells.begin() + i);
        }
        candidate.groundCells = candidate.cells;
        for (const auto* label : {"surface", "bumps", "drainage"}) {
            const auto layer = candidate.layers.find(label);
            if (layer == candidate.layers.end()) continue;
            const auto& pristine = layers.at(label);
            for (const auto& [destination, source] : plan->newRoad) layer->second[destination] = pristine[source];
        }
        candidate.worksMarkers = {plan->apex};
        candidate.rerouteVenue(plan->route);
        candidate.kerbs.clear();
        candidate.kerbBuckets_.clear();
    }
    if (level & apronLevel) {
        std::vector<std::uint8_t> expansion(candidate.cells.size());
        for (std::size_t i = 0; i < expansion.size(); ++i) expansion[i] = candidate.groundCells[i] == runway;
        for (int pass = 0; pass < 8; ++pass) {
            expansion = grow(expansion, columns, rows);
            for (std::size_t i = 0; i < expansion.size(); ++i) expansion[i] &= candidate.groundCells[i] != barrier;
        }
        auto& surface = candidate.layers["surface"];
        if (surface.empty()) surface.assign(expansion.size(), 1.0F);
        for (std::size_t i = 0; i < expansion.size(); ++i) {
            expansion[i] &= candidate.cells[i] == 0;
            if (expansion[i]) surface[i] = std::max(surface[i], 1.45F);
        }
        candidate.apron = std::move(expansion);
    }
    candidate.worksLevel = level;
    candidate.prepareKerbs();
    *this = std::move(candidate);
}

} // namespace df
