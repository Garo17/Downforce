#include "circuit_raster.hpp"
#include "circuit_profile.hpp"
#include "circuit_period.hpp"
#include "circuits_1989.hpp"

#include <iomanip>
#include <locale>
#include <numbers>
#include <set>
#include <sstream>

namespace df {
namespace {

using circuit_detail::Pixel;
constexpr double epsilon = 1e-7;
constexpr double wallThickness = 1.5;
constexpr double pi = std::numbers::pi;

struct Piece {
    CircuitPoint start, end;
    double heading, length, station, turn = 0;
    int leg = -1;

    double radius() const { return length / std::abs(turn); }
    CircuitPoint direction(double distance) const {
        const double angle = heading + turn * distance / length;
        return {std::cos(angle), std::sin(angle)};
    }
    CircuitPoint at(double distance, double offset = 0) const {
        const auto normal = direction(distance).right();
        CircuitPoint point;
        if (distance <= epsilon) point = start;
        else if (distance >= length - epsilon) point = end;
        else if (turn != 0) {
            const CircuitPoint initial{-std::sin(heading), std::cos(heading)};
            point = start + (initial - normal) * (length / turn);
        } else point = start + (end - start) * (distance / length);
        return point + normal * offset;
    }
    double nearest(CircuitPoint point) const {
        const auto forward = direction(0);
        if (turn == 0) return std::clamp((point - start).dot(forward), 0.0, length);
        const auto center = start + forward.right() * (length / turn);
        const auto initial = start - center, radial = point - center;
        const double fraction = std::atan2(initial.cross(radial), initial.dot(radial)) / turn;
        if (fraction >= 0 && fraction <= 1) return fraction * length;
        return (point - start).length() <= (point - end).length() ? 0 : length;
    }
    int divisions(double halfWidth) const {
        double spacing = 4;
        if (turn != 0) {
            const double angle = 4 * std::asin(std::sqrt(0.01 / (2 * (radius() + halfWidth))));
            spacing = std::min(spacing, angle * radius());
        }
        return std::max(1, static_cast<int>(std::ceil(length / spacing)));
    }
};

struct Bridge {
    int over, under;
    double overStation, underStation, halfDeck, ramp, height, depth;
    double underDepth, underRamp;

    double extent() const { return halfDeck + ramp; }
    double underExtent() const { return halfDeck + underRamp; }
    bool covers(double a, double b) const {
        return (std::abs(a - overStation) <= halfDeck && std::abs(b - underStation) <= halfDeck)
            || (std::abs(b - overStation) <= halfDeck && std::abs(a - underStation) <= halfDeck);
    }
    double taper(double along, double approach) const {
        if (std::abs(along) <= halfDeck) return 1;
        if (approach == 0) return 0;
        const double fraction = (std::abs(along) - halfDeck) / approach;
        if (fraction >= 1) return 0;
        return (1 + std::cos(pi * fraction)) / 2;
    }
    double elevation(double station) const {
        return height * taper(station - overStation, ramp) - underDepth * taper(station - underStation, underRamp);
    }
};

struct PitLaneDesign {
    double width;
    std::vector<Piece> pieces;
    double entry = 0, exit = 0;

    double length() const { return pieces.back().station + pieces.back().length; }
};

struct Design {
    std::string name, tagline;
    double width = 0;
    std::vector<Piece> pieces;
    std::vector<std::size_t> straights;
    std::vector<Bridge> bridges;
    std::size_t start = 0;
    std::optional<double> wallGap;
    std::optional<PitLaneDesign> pitLane;
    circuit_detail::Profile profile;

    double length() const { return pieces.back().station + pieces.back().length; }
    double startStation() const { return pieces[start].station + pieces[start].length / 2; }
    double elevation(double station) const {
        // A surveyed lower road already includes the cut. Only the upper
        // deck rises above the common datum at its abutments.
        const bool surveyed = !profile.points.empty();
        double z = surveyed ? profile.at(station) : 0;
        for (const auto& bridge : bridges)
            z += surveyed ? bridge.height * bridge.taper(station - bridge.overStation, bridge.ramp)
                          : bridge.elevation(station);
        return z;
    }
    double pitElevation(double station) const {
        if (profile.points.empty()) return 0;
        const auto& pit = *pitLane;
        return profile.at(std::lerp(pit.entry, pit.exit, station / pit.length()));
    }
};

std::string fixed(double value, int digits)
{
    std::ostringstream text;
    text.imbue(std::locale::classic());
    text << std::fixed << std::setprecision(digits) << value;
    return text.str();
}

void validateFields(const Json& item, const std::string& label,
                    std::initializer_list<std::string_view> allowed)
{
    if (!item.is_object()) throw std::runtime_error(label + " must be a JSON object.");
    for (const auto& [key, value] : item.as_object()) {
        if (std::ranges::find(allowed, key) == allowed.end()) {
            throw std::runtime_error("Unknown " + label + " field: " + key + '.');
        }
    }
}

double number(const Json* item, const std::string& label, double low, double high)
{
    if (!item || !item->is_number() || !(item->as_number() >= low && item->as_number() <= high)) {
        throw std::runtime_error(label + " must be a number from " + fixed(low, 2) + " to " + fixed(high, 2) + '.');
    }
    return item->as_number();
}

double numberOr(const Json& item, std::string_view field, double fallback,
                const std::string& label, double low, double high)
{
    const auto* value = item.find(field);
    const Json defaultValue = fallback;
    return number(value ? value : &defaultValue, label, low, high);
}

int legIndex(const Json* item, const std::string& label, int maximum)
{
    if (!item || !item->is_integer() || item->as_number() < 0 || item->as_number() > maximum) {
        throw std::runtime_error(label + " must be a leg index from 0 to " + std::to_string(maximum) + '.');
    }
    return item->get<int>();
}

std::size_t utf8Length(std::string_view label)
{
    return static_cast<std::size_t>(std::ranges::count_if(label, [](unsigned char c) { return (c & 0xc0) != 0x80; }));
}

std::string labelText(const Json& item, std::string_view label, std::string fallback, std::size_t maximum)
{
    if (const auto* value = item.find(label)) {
        if (!value->is_string()) throw std::runtime_error(std::string(label) + " must be a single line.");
        fallback = value->as_string();
    }
    if (utf8Length(fallback) > maximum || std::ranges::any_of(fallback, [](unsigned char c) { return c < 32; })) {
        throw std::runtime_error(std::string(label) + " must be a single line of at most " + std::to_string(maximum) + " characters.");
    }
    return fallback;
}

std::vector<Piece> buildPieces(const Json::Array& corners, double halfWidth, double defaultRadius, bool closed)
{
    const std::size_t count = corners.size();
    const std::size_t legs = closed ? count : count - 1;
    const std::string cornerLabel = closed ? "Corner " : "Pit lane point ";
    const std::string legLabel = closed ? "Leg " : "Pit lane leg ";
    std::vector<CircuitPoint> points, directions;
    std::vector<double> radii, lengths, headings, turns(count), trims(count);
    for (std::size_t i = 0; i < count; ++i) {
        const auto& item = corners[i];
        const auto label = cornerLabel + std::to_string(i);
        const bool endpoint = !closed && (i == 0 || i == count - 1);
        if (endpoint) validateFields(item, label, {"x", "y"});
        else validateFields(item, label, {"x", "y", "radius_m"});
        const double x = number(item.find("x"), label + " x", -10000, 10000);
        const double y = number(item.find("y"), label + " y", -10000, 10000);
        points.push_back({x, y});
        radii.push_back(numberOr(item, "radius_m", defaultRadius, label + " radius_m", halfWidth + 0.01, 5000));
    }
    for (std::size_t i = 0; i < legs; ++i) {
        const auto delta = points[(i + 1) % count] - points[i];
        const double length = delta.length();
        if (length < 0.1) throw std::runtime_error(legLabel + std::to_string(i) + " needs distinct endpoints.");
        lengths.push_back(length);
        directions.push_back(delta * (1 / length));
        headings.push_back(std::atan2(delta.y, delta.x));
    }
    for (std::size_t i = closed ? 0 : 1; i < legs; ++i) {
        const auto previous = directions[(i + legs - 1) % legs];
        const auto current = directions[i];
        double turn = std::atan2(previous.cross(current), previous.dot(current));
        if (std::abs(turn) < epsilon) turn = 0;
        if (std::abs(turn) > pi - 0.001) {
            throw std::runtime_error(cornerLabel + std::to_string(i) + " doubles back. Give the hairpin more room with another point.");
        }
        turns[i] = turn;
        trims[i] = radii[i] * std::tan(std::abs(turn) / 2);
    }
    double station = 0;
    std::vector<Piece> pieces;
    for (std::size_t i = 0; i < legs; ++i) {
        const std::size_t next = (i + 1) % count;
        const auto start = points[i] + directions[i] * trims[i];
        const auto end = points[next] - directions[i] * trims[next];
        const double remaining = lengths[i] - trims[i] - trims[next];
        if (remaining < 0.1) {
            throw std::runtime_error(legLabel + std::to_string(i) + " is " + fixed(lengths[i], 1)
                + " m long and corners " + std::to_string(i) + " and " + std::to_string(next) + " need "
                + fixed(trims[i] + trims[next], 1) + " m. Move the points apart or reduce their radii.");
        }
        pieces.push_back({start, end, headings[i], remaining, station, 0, static_cast<int>(i)});
        station += remaining;
        if (turns[next] != 0) {
            const double arcLength = std::abs(turns[next]) * radii[next];
            const auto arcEnd = points[next] + directions[next] * trims[next];
            pieces.push_back({end, arcEnd, headings[i], arcLength, station, turns[next]});
            station += arcLength;
        }
    }
    return pieces;
}

using Hit = std::pair<double, double>;

std::optional<Hit> intersection(CircuitPoint a, CircuitPoint b, CircuitPoint c, CircuitPoint d)
{
    const auto ab = b - a, cd = d - c, ac = c - a;
    const double determinant = ab.cross(cd);
    if (std::abs(determinant) <= epsilon * ab.length() * cd.length()) {
        if (std::abs(ac.cross(ab)) > epsilon * ab.length()) return {};
        const double t0 = ac.dot(ab) / ab.dot(ab), t1 = (d - a).dot(ab) / ab.dot(ab);
        const double low = std::max(0.0, std::min(t0, t1)), high = std::min(1.0, std::max(t0, t1));
        if (low <= high + epsilon) {
            const double t = (low + high) / 2;
            return Hit{t, (a + ab * t - c).dot(cd) / cd.dot(cd)};
        }
        return {};
    }
    const double t = ac.cross(cd) / determinant, u = ac.cross(ab) / determinant;
    if (t >= -epsilon && t <= 1 + epsilon && u >= -epsilon && u <= 1 + epsilon) return Hit{t, u};
    return {};
}

void buildBridges(Design& design, const Json& specifications)
{
    if (!specifications.is_array() || specifications.size() > 12) {
        throw std::runtime_error("bridges must be an array of up to 12 crossing declarations.");
    }
    const auto maxLeg = static_cast<int>(design.straights.size()) - 1;
    for (std::size_t i = 0; i < specifications.size(); ++i) {
        const auto& item = specifications[i];
        const auto label = "Bridge " + std::to_string(i);
        validateFields(item, label, {"over", "under", "clearance_m", "deck_depth_m", "max_grade", "under_depth_m"});
        const int over = legIndex(item.find("over"), label + " over", maxLeg);
        const int under = legIndex(item.find("under"), label + " under", maxLeg);
        if (over == under || std::ranges::any_of(design.bridges, [&](const Bridge& previous) {
            return (over == previous.over && under == previous.under) || (over == previous.under && under == previous.over);
        })) throw std::runtime_error(label + " needs two different legs and a unique crossing.");

        const auto& a = design.pieces[design.straights[over]];
        const auto& b = design.pieces[design.straights[under]];
        const double angle = a.heading - b.heading;
        const double sine = std::abs(std::sin(angle));
        const auto hit = intersection(a.start, a.end, b.start, b.end);
        if (!hit || sine < epsilon) {
            throw std::runtime_error(label + " legs " + std::to_string(over) + " and "
                + std::to_string(under) + " must cross on their straight portions.");
        }
        const double overDistance = hit->first * a.length, underDistance = hit->second * b.length;
        const double clearance = numberOr(item, "clearance_m", 5, label + " clearance_m", 0.5, 50);
        const double depth = numberOr(item, "deck_depth_m", 0.7, label + " deck_depth_m", 0.1, 10);
        const double grade = numberOr(item, "max_grade", 0.08, label + " max_grade", 0.01, 0.25);
        const double underDepth = numberOr(item, "under_depth_m", 0, label + " under_depth_m", 0, clearance + depth - 0.1);
        const double height = clearance + depth - underDepth;
        const double halfDeck = design.width / 2 * (1 + std::abs(std::cos(angle))) / sine + 1;
        const double ramp = height * pi / (2 * grade);
        const double underRamp = underDepth * pi / (2 * grade);
        if (std::min(overDistance, a.length - overDistance) < halfDeck + ramp) {
            throw std::runtime_error(label + " needs " + fixed(halfDeck + ramp, 1)
                + " m of straight above the crossing on each side. Lengthen leg " + std::to_string(over) + " or switch the upper leg.");
        }
        if (std::min(underDistance, b.length - underDistance) < halfDeck + underRamp) {
            throw std::runtime_error(label + " needs " + fixed(halfDeck + underRamp, 1)
                + " m of straight below the crossing on each side. Lengthen leg " + std::to_string(under) + '.');
        }
        design.bridges.push_back({over, under, a.station + overDistance, b.station + underDistance, halfDeck, ramp, height, depth,
                                  underDepth, underRamp});
    }
    for (const auto& upper : design.bridges) {
        for (const auto& other : design.bridges) {
            if (&upper != &other && (std::abs(upper.overStation - other.overStation) < upper.extent() + other.extent()
                || std::abs(upper.overStation - other.underStation) < upper.extent() + other.underExtent()
                || ((upper.underDepth > 0 || other.underDepth > 0)
                    && std::abs(upper.underStation - other.underStation) < upper.underExtent() + other.underExtent()))) {
                throw std::runtime_error("Bridge decks or ramps overlap. Move the crossings farther apart.");
            }
        }
    }
}

struct Edge {
    CircuitPoint a, b;
    double start, end;
    int leg, lane, index;
};

void checkIntersections(std::span<const Piece> pieces, std::span<const Bridge> bridges,
                        double corridorWidth, bool walls, bool closed)
{
    const double half = corridorWidth / 2;
    std::vector<int> divisions;
    int edgeCount = 0;
    for (const auto& piece : pieces) {
        const int count = piece.divisions(half);
        divisions.push_back(count);
        edgeCount += count;
    }
    if (edgeCount > 25000) throw std::runtime_error("The route is too large to validate. Shorten it or use fewer corners.");
    std::vector<Edge> edges;
    edges.reserve(static_cast<std::size_t>(edgeCount) * 3);
    std::map<std::pair<int, int>, std::vector<std::size_t>> grid;
    for (const int lane : {0, -1, 1}) {
        int index = 0;
        for (std::size_t i = 0; i < pieces.size(); ++i) {
            const auto& piece = pieces[i];
            const auto count = divisions[i];
            auto a = piece.at(0, lane * half);
            for (int step = 0; step < count; ++step, ++index) {
                const double distance = piece.length * (step + 1) / count;
                const auto b = piece.at(distance, lane * half);
                const double start = piece.station + piece.length * step / count;
                const double end = piece.station + distance;
                const auto cell = [](double value) { return static_cast<int>(std::floor(value / 16)); };
                const int xmin = cell(std::min(a.x, b.x) - epsilon), xmax = cell(std::max(a.x, b.x) + epsilon);
                const int ymin = cell(std::min(a.y, b.y) - epsilon), ymax = cell(std::max(a.y, b.y) + epsilon);
                std::vector<std::size_t> nearby;
                for (int x = xmin; x <= xmax; ++x) {
                    for (int y = ymin; y <= ymax; ++y) {
                        const auto& neighbours = grid[{x, y}];
                        nearby.insert(nearby.end(), neighbours.begin(), neighbours.end());
                    }
                }
                std::ranges::sort(nearby, {}, [&](std::size_t e) { return std::pair(edges[e].lane, edges[e].index); });
                const auto duplicate = std::ranges::unique(nearby);
                nearby.erase(duplicate.begin(), duplicate.end());
                for (const auto candidate : nearby) {
                    const auto& other = edges[candidate];
                    const auto gap = std::abs(index - other.index);
                    if (lane == other.lane && (gap == 1 || (closed && gap == edgeCount - 1))) continue;
                    const auto hit = intersection(a, b, other.a, other.b);
                    if (!hit) continue;
                    const double here = start + hit->first * (end - start);
                    const double there = other.start + hit->second * (other.end - other.start);
                    if (std::ranges::any_of(bridges, [&](const Bridge& bridge) { return bridge.covers(here, there); })) continue;
                    const auto point = a + (b - a) * hit->first;
                    const auto location = "near (" + fixed(point.x, 1) + ", " + fixed(point.y, 1) + ") m";
                    if (!closed) throw std::runtime_error("Pit lane crosses itself " + location + '.');
                    if (!lane && !other.lane && piece.leg >= 0 && other.leg >= 0) {
                        throw std::runtime_error("Undeclared crossing between legs " + std::to_string(other.leg) + " and "
                            + std::to_string(piece.leg) + ' ' + location + ". Separate them or declare a bridge.");
                    }
                    std::string kind = walls ? "Wall boundaries overlap" : "Road edges overlap";
                    if (!lane && !other.lane) kind = "Centerline crossing";
                    throw std::runtime_error(kind + ' ' + location + ", at stations " + fixed(there, 1) + " and "
                        + fixed(here, 1) + " m. Move the nearby corners apart or adjust the road width.");
                }
                for (int x = xmin; x <= xmax; ++x) {
                    for (int y = ymin; y <= ymax; ++y) grid[{x, y}].push_back(edges.size());
                }
                edges.push_back({a, b, start, end, piece.leg, lane, index});
                a = b;
            }
        }
    }
}

std::vector<double> sampleStations(const Piece& piece, int count)
{
    std::vector<double> distances;
    distances.reserve(static_cast<std::size_t>(count) + 1);
    for (int i = 0; i <= count; ++i) distances.push_back(piece.length * i / count);
    return distances;
}

PitLaneDesign readPitLane(const Design& design, const Json& spec)
{
    validateFields(spec, "pit_lane", {"width_m", "points"});
    const double width = numberOr(spec, "width_m", 8, "pit_lane width_m", 2, 30);
    const auto* points = spec.find("points");
    if (!points || !points->is_array() || points->size() < 3 || points->size() > 64) {
        throw std::runtime_error("pit_lane points must be an array of 3 to 64 points from entry to exit.");
    }
    PitLaneDesign pit{width, buildPieces(points->as_array(), width / 2, width / 2 + 4, false)};
    checkIntersections(pit.pieces, {}, width, false, false);
    const auto checkJoin = [&](const Piece& link, double at, std::string_view label) {
        const auto point = link.at(at);
        const auto roadAt = [&](const Piece& piece) { return piece.nearest(point); };
        const auto& road = *std::ranges::min_element(design.pieces, {}, [&](const Piece& piece) {
            return (point - piece.at(roadAt(piece))).length();
        });
        const double distance = roadAt(road);
        if ((point - road.at(distance)).length() > design.width / 2 - 0.25
            || std::abs(design.elevation(road.station + distance)) > 0.01
            || road.direction(distance).dot(link.direction(at)) <= 0) {
            throw std::runtime_error("Pit lane " + std::string(label) + " must join the ground-level road in driving direction.");
        }
        return road.station + distance;
    };
    pit.entry = checkJoin(pit.pieces.front(), 0, "entry");
    pit.exit = checkJoin(pit.pieces.back(), pit.pieces.back().length, "exit");
    if (pit.exit < pit.entry) pit.exit += design.length();

    const double reach = (design.width + width) / 2;
    bool separated = false, rejoined = false;
    for (const auto& piece : pit.pieces) {
        const int count = std::max(piece.divisions(width / 2), static_cast<int>(std::ceil(piece.length / 2)));
        for (const double station : sampleStations(piece, count)) {
            const auto point = piece.at(station);
            bool alongside = false;
            for (const auto& road : design.pieces) {
                const double distance = road.nearest(point);
                if ((point - road.at(distance)).length() > reach) continue;
                if (std::abs(design.elevation(road.station + distance)) > 0.01)
                    throw std::runtime_error("Keep the pit lane clear of bridge decks and ramps.");
                alongside = true;
            }
            if (alongside) rejoined = rejoined || separated;
            else {
                if (rejoined) throw std::runtime_error("The pit lane must meet the circuit only at its entry and exit.");
                separated = true;
            }
        }
    }
    if (!separated) throw std::runtime_error("The pit lane must leave the circuit before rejoining it.");
    return pit;
}

Design readDesign(const Json& spec)
{
    validateFields(spec, "track", {"name", "tagline", "width_m", "radius_m", "corners", "bridges", "start_leg", "wall_gap_m", "pit_lane", "elevation_m"});
    Design design;
    design.name = labelText(spec, "name", "Circuit", 64);
    design.tagline = labelText(spec, "tagline", "", 96);
    design.width = numberOr(spec, "width_m", 12, "width_m", 2, 40);
    const double radius = numberOr(spec, "radius_m", 35, "radius_m", design.width / 2 + 0.01, 5000);
    const auto* corners = spec.find("corners");
    if (!corners || !corners->is_array() || corners->size() < 3 || corners->size() > 64) {
        throw std::runtime_error("corners must be an array of 3 to 64 points, in driving order.");
    }
    design.pieces = buildPieces(corners->as_array(), design.width / 2, radius, true);
    for (std::size_t i = 0; i < design.pieces.size(); ++i) {
        if (design.pieces[i].leg >= 0) design.straights.push_back(i);
    }
    if (const auto* bridgeSpecs = spec.find("bridges")) buildBridges(design, *bridgeSpecs);
    if (const auto* gap = spec.find("wall_gap_m")) {
        design.wallGap = number(gap, "wall_gap_m", 0, 30);
        if (!design.bridges.empty()) throw std::runtime_error("wall_gap_m is only supported on circuits without bridges.");
        const double outside = design.width / 2 + *design.wallGap + wallThickness;
        if (std::ranges::any_of(design.pieces, [&](const Piece& p) { return p.turn != 0 && p.radius() <= outside; })) {
            throw std::runtime_error("Corner radii must exceed " + fixed(outside, 2)
                + " m to fit the inside wall. Reduce wall_gap_m or widen the bend.");
        }
        checkIntersections(design.pieces, design.bridges, 2 * outside, true, true);
    } else checkIntersections(design.pieces, design.bridges, design.width, false, true);
    if (const auto* pit = spec.find("pit_lane")) design.pitLane = readPitLane(design, *pit);
    if (design.straights.size() == design.pieces.size()) throw std::runtime_error("A closed circuit needs turns.");
    const auto bridgeLeg = [&](int leg) {
        return std::ranges::any_of(design.bridges, [&](const Bridge& b) { return b.over == leg || b.under == leg; });
    };
    if (const auto* startingLeg = spec.find("start_leg")) {
        const int leg = legIndex(startingLeg, "start_leg", static_cast<int>(design.straights.size()) - 1);
        if (bridgeLeg(leg)) throw std::runtime_error("Place the start/finish line on a leg away from a bridge.");
        design.start = design.straights[leg];
    } else {
        double longest = 0;
        for (const auto index : design.straights) {
            const auto& piece = design.pieces[index];
            if (!bridgeLeg(piece.leg) && piece.length > longest) {
                longest = piece.length;
                design.start = index;
            }
        }
        if (!longest) throw std::runtime_error("Leave a straight away from the bridges for the start/finish line.");
    }
    if (const auto* survey = spec.find("elevation_m")) {
        if (!survey->is_array() || survey->size() < 3 || survey->size() > 256)
            throw std::runtime_error("elevation_m needs 3 to 256 [lap distance, height] pairs.");
        auto& points = design.profile.points;
        for (const auto& pair : survey->as_array()) {
            if (!pair.is_array() || pair.size() != 2)
                throw std::runtime_error("Each elevation_m sample must be a [lap distance, height] pair.");
            const double s = number(&pair[0], "Lap distance", 0, design.length());
            const double z = number(&pair[1], "Elevation", -1000, 5000);
            if (points.empty() ? s != 0 : s - points.back().s < 1 || design.length() - s < 1)
                throw std::runtime_error("Elevation stations must start at zero and stay at least 1 m apart around the lap.");
            points.push_back({s, z});
        }
        for (std::size_t i = 0; i < points.size(); ++i) {
            const auto& a = points[i];
            const auto& b = points[(i + 1) % points.size()];
            const double end = i + 1 < points.size() ? b.s : design.length();
            if (std::abs(b.z - a.z) > 0.25 * (end - a.s))
                throw std::runtime_error("Average grade between elevation stations cannot exceed 25%.");
        }
        design.profile.prepare(design.startStation(), design.length());
        for (const auto& bridge : design.bridges) {
            const auto requireLevel = [&](double center, double half, double height) {
                const auto check = [&](double s) {
                    if (std::abs(design.profile.at(s) - height) > 0.001)
                        throw std::runtime_error("Bridge layouts need a level profile at zero across the upper ramps "
                                                 "and at minus under_depth_m under the deck.");
                };
                check(center - half);
                check(center + half);
                for (const auto& p : design.profile.points) {
                    const auto s = std::fmod(design.startStation() + p.s, design.length());
                    if (std::abs(s - center) <= half) check(s);
                }
            };
            requireLevel(bridge.overStation, bridge.extent(), 0);
            requireLevel(bridge.underStation, bridge.halfDeck, -bridge.underDepth);
        }
    }
    return design;
}

double roundTo(double value, int factor)
{
    return std::round(value * factor) / factor;
}

Json report(const Design& design)
{
    const auto& start = design.pieces[design.start];
    double tightest = std::numeric_limits<double>::infinity();
    for (const auto& piece : design.pieces) if (piece.turn != 0) tightest = std::min(tightest, piece.radius());
    auto bridges = Json::array();
    for (const auto& b : design.bridges) {
        auto item = Json::object({{"over", b.over}, {"under", b.under},
            {"over_station_m", roundTo(b.overStation, 1000)}, {"under_station_m", roundTo(b.underStation, 1000)},
            {"height_m", b.height}, {"deck_length_m", roundTo(b.halfDeck * 2, 1000)}, {"ramp_length_m", roundTo(b.ramp, 1000)}});
        if (b.underDepth > 0) {
            item["under_depth_m"] = b.underDepth;
            item["under_ramp_length_m"] = roundTo(b.underRamp, 1000);
        }
        bridges.push_back(std::move(item));
    }
    auto result = Json::object({{"valid", true}, {"name", design.name}, {"length_m", roundTo(design.length(), 100)},
        {"width_m", design.width}, {"tightest_radius_m", roundTo(tightest, 100)}, {"start_leg", start.leg},
        {"start_station_m", roundTo(start.station + start.length / 2, 1000)}, {"bridges", std::move(bridges)}});
    if (design.wallGap) result["wall_gap_m"] = *design.wallGap;
    if (!design.profile.points.empty()) {
        const auto [low, high] = std::ranges::minmax_element(design.profile.points, {}, &circuit_detail::Profile::Sample::z);
        result["elevation_change_m"] = roundTo(high->z - low->z, 100);
    }
    if (const auto& pit = design.pitLane) {
        result["pit_lane"] = Json::object({{"width_m", pit->width}, {"length_m", roundTo(pit->length(), 100)}});
    }
    return result;
}

Json geometry(const Design& design, Json result)
{
    auto centerline = Json::array();
    for (const auto& piece : design.pieces) {
        const int divisions = piece.divisions(design.width / 2);
        std::set<double> stations;
        for (int i = 0; i < divisions; ++i) stations.insert(piece.station + piece.length * i / divisions);
        for (const auto& b : design.bridges) {
            const bool upper = piece.leg == b.over;
            if (!upper && (piece.leg != b.under || b.underDepth == 0)) continue;
            const double center = upper ? b.overStation : b.underStation;
            const double extent = upper ? b.extent() : b.underExtent();
            for (const double delta : {-extent, -b.halfDeck, 0.0, b.halfDeck, extent}) {
                const double station = center + delta;
                if (piece.station <= station && station < piece.station + piece.length) stations.insert(station);
            }
        }
        for (const double station : stations) {
            const auto p = piece.at(station - piece.station);
            centerline.push_back(Json::array({roundTo(station, 100000), roundTo(p.x, 100000),
                roundTo(p.y, 100000), roundTo(design.elevation(station), 100000)}));
        }
    }
    auto finish = centerline[0];
    finish[0] = roundTo(design.length(), 100000);
    centerline.push_back(std::move(finish));
    result["centerline_columns"] = Json::array({"station_m", "x_m", "y_m", "z_m"});
    result["centerline"] = std::move(centerline);
    if (const auto& pit = design.pitLane) {
        auto points = Json::array();
        const auto append = [&](const Piece& piece, double distance) {
            const auto p = piece.at(distance);
            points.push_back(Json::array({roundTo(piece.station + distance, 100000),
                roundTo(p.x, 100000), roundTo(p.y, 100000), roundTo(design.pitElevation(piece.station + distance), 100000)}));
        };
        for (const auto& piece : pit->pieces) {
            const int count = piece.divisions(pit->width / 2);
            for (int i = 0; i < count; ++i) append(piece, piece.length * i / count);
        }
        append(pit->pieces.back(), pit->pieces.back().length);
        result["pit_lane"]["centerline_columns"] = result["centerline_columns"];
        result["pit_lane"]["centerline"] = std::move(points);
    }
    return result;
}

std::string xml(std::string_view text)
{
    std::string escaped;
    for (const char c : text) {
        switch (c) {
        case '&': escaped += "&amp;"; break;
        case '<': escaped += "&lt;"; break;
        case '>': escaped += "&gt;"; break;
        case '"': escaped += "&quot;"; break;
        default: escaped += c; break;
        }
    }
    return escaped;
}

struct Bounds {
    double left = std::numeric_limits<double>::infinity(), right = -left;
    double top = -left, bottom = left;

    void extend(CircuitPoint p) {
        left = std::min(left, p.x);
        right = std::max(right, p.x);
        top = std::max(top, p.y);
        bottom = std::min(bottom, p.y);
    }
};

std::string mapSvg(const Design& design)
{
    const double half = design.width / 2;
    Bounds bounds;
    for (const auto& piece : design.pieces) {
        for (const double distance : sampleStations(piece, piece.divisions(half))) bounds.extend(piece.at(distance));
    }
    double widest = design.width;
    if (const auto& pit = design.pitLane) {
        widest = std::max(widest, pit->width);
        for (const auto& piece : pit->pieces) {
            for (const double distance : sampleStations(piece, piece.divisions(pit->width / 2))) bounds.extend(piece.at(distance));
        }
    }
    const double scale = std::min(1030 / (bounds.right - bounds.left + widest),
                                  470 / (bounds.top - bounds.bottom + widest));
    const CircuitPoint center{(bounds.left + bounds.right) / 2, (bounds.top + bounds.bottom) / 2};
    const double road = design.width * scale;
    const auto xy = [&](CircuitPoint p) { return fixed(560 + (p.x - center.x) * scale, 3) + ' ' + fixed(427 - (p.y - center.y) * scale, 3); };
    const auto arc = [&](double radius, double turn, CircuitPoint end) {
        const auto r = fixed(radius * scale, 3);
        return "A " + r + ' ' + r + " 0 0 " + (turn < 0 ? "1 " : "0 ") + xy(end);
    };
    const auto paint = [](const std::string& path, std::string_view stroke, double width, std::string_view extra = "") {
        return "<path d=\"" + path + "\" stroke=\"" + std::string(stroke) + "\" stroke-width=\""
            + fixed(width, 3) + "\" " + std::string(extra) + "/>\n";
    };
    const auto trace = [&](std::span<const Piece> pieces) {
        std::string path = "M " + xy(pieces.front().start);
        for (const auto& p : pieces) {
            path += ' ';
            path += p.turn != 0 ? arc(p.radius(), p.turn, p.end) : "L " + xy(p.end);
        }
        return path;
    };
    const auto outline = trace(design.pieces) + " Z";
    std::ostringstream out;
    out.imbue(std::locale::classic());
    out << "<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1120\" height=\"760\" viewBox=\"0 0 1120 760\" role=\"img\">\n"
        << "<title>" << xml(design.name) << " circuit map</title>\n<rect width=\"1120\" height=\"760\" fill=\"#090d2b\"/>\n"
        << "<g fill=\"#fff0cd\" font-family=\"Arial, sans-serif\">\n<rect x=\"46\" y=\"47\" width=\"6\" height=\"64\" fill=\"#ff494e\"/>\n"
        << "<text x=\"70\" y=\"102\" font-weight=\"900\" font-style=\"italic\" font-size=\""
        << std::min<std::size_t>(69, 1750 / std::max<std::size_t>(1, utf8Length(design.name))) << "\">" << xml(design.name) << "</text>\n"
        << "<path d=\"M 48 144 H 1072 M 48 697 H 1072\" stroke=\"#39405b\"/>\n"
        << "<text x=\"49\" y=\"731\" font-weight=\"bold\" font-size=\""
        << std::min<std::size_t>(19, 1250 / std::max<std::size_t>(1, utf8Length(design.tagline))) << "\">" << xml(design.tagline) << "</text>\n"
        << "<text x=\"1072\" y=\"730\" text-anchor=\"end\" font-size=\"16\">" << fixed(design.length() / 1000, 3)
        << " KM  /  " << design.width << " M WIDE  /  " << design.bridges.size() << (design.bridges.size() == 1 ? " BRIDGE" : " BRIDGES")
        << "</text>\n<g fill=\"none\" stroke-linejoin=\"round\">\n";
    if (const auto& pit = design.pitLane) {
        const auto branch = trace(pit->pieces);
        out << "<g id=\"pit-lane\">\n" << paint(branch, "#f6ae70", pit->width * scale + 1.6)
            << paint(branch, "#39405b", pit->width * scale) << "</g>\n";
    }
    out << paint(outline, "#fff0cd", road + 2.8) << paint(outline, "#272e4d", road);
    for (const auto& piece : design.pieces) {
        if (piece.turn == 0) continue;
        const double offset = std::copysign(half, piece.turn);
        const auto curb = "M " + xy(piece.at(0, offset)) + ' ' + arc(piece.radius() - half, piece.turn, piece.at(piece.length, offset));
        out << paint(curb, "#ff494e", 2.8, "stroke-dasharray=\"5 4\"");
    }
    for (const auto& bridge : design.bridges) {
        const auto& piece = design.pieces[design.straights[bridge.over]];
        const double centerStation = bridge.overStation - piece.station;
        const auto deck = "M " + xy(piece.at(centerStation - bridge.halfDeck)) + " L " + xy(piece.at(centerStation + bridge.halfDeck));
        out << paint(deck, "#090d2b", road + 11) << paint(deck, "#fff0cd", road + 4) << paint(deck, "#272e4d", road);
    }
    const auto& start = design.pieces[design.start];
    out << paint("M " + xy(start.at(start.length / 2, -half)) + " L " + xy(start.at(start.length / 2, half)), "#ff494e", 3)
        << "</g>\n</g>\n</svg>\n";
    return out.str();
}

} // namespace

CircuitDesignExport exportCircuitDesign(const Json& specification, bool includeGeometry, bool includeSvg)
{
    const auto design = readDesign(specification);
    CircuitDesignExport result;
    result.report = report(design);
    if (includeGeometry) result.geometry = geometry(design, result.report);
    if (includeSvg) result.svg = mapSvg(design);
    return result;
}

void saveCircuitDesign(const std::filesystem::path& path, const Json& specification)
{
    (void) readDesign(specification);
    write_json_atomic(path, specification);
}

void Circuit::loadDesigned(bool builtInAdelaide)
{
    const auto design = readDesign(read_json(path, 4u << 20));
    name = design.name;
    const double half = design.width / 2;
    designHalfWidth = half;
    wallGap = design.wallGap;
    length = design.length();
    turns = static_cast<int>(design.pieces.size() - design.straights.size());
    Bounds bounds;
    std::vector<std::vector<double>> samples;
    for (const auto& piece : design.pieces) {
        samples.push_back(sampleStations(piece, piece.divisions(half)));
        for (const double s : samples.back()) bounds.extend(piece.at(s));
    }
    std::vector<std::vector<double>> pitSamples;
    double widest = half;
    if (const auto& pit = design.pitLane) {
        widest = std::max(widest, pit->width / 2);
        for (const auto& piece : pit->pieces) {
            pitSamples.push_back(sampleStations(piece, piece.divisions(pit->width / 2)));
            for (const double s : pitSamples.back()) bounds.extend(piece.at(s));
        }
    }
    const auto pad = std::ceil(widest + (name == "Suzuka 1989" ? 84 : 32));
    const double originX = std::floor(bounds.left) - pad, originY = std::ceil(bounds.top) + pad;
    columns = static_cast<int>(std::ceil((bounds.right - originX + pad) * cellsPerMetre));
    rows = static_cast<int>(std::ceil((originY - bounds.bottom + pad) * cellsPerMetre));
    const auto size = static_cast<std::size_t>(rows) * columns;
    if (size > circuit_detail::maxPixels || columns > circuit_detail::maxDimension || rows > circuit_detail::maxDimension) {
        throw std::runtime_error("Circuit footprint is too large for Downforce. Bring its corners closer together.");
    }
    width = double(columns) / cellsPerMetre;
    height = double(rows) / cellsPerMetre;
    const auto world = [&](CircuitPoint p) { return CircuitPoint{p.x - originX, originY - p.y}; };
    const auto paint = [&](std::vector<std::uint8_t>& dst, const Piece& piece, std::span<const double> distances,
                           double offset, DrivingSurface surface) {
        if (distances.size() < 2) return;
        std::vector<Pixel> polygon;
        polygon.reserve(distances.size() * 2);
        for (const auto distance : distances) polygon.push_back(circuit_detail::toPixel(world(piece.at(distance, offset))));
        for (std::size_t i = distances.size(); i-- > 0;) {
            polygon.push_back(circuit_detail::toPixel(world(piece.at(distances[i], -offset))));
        }
        circuit_detail::rasterPolygon(dst, columns, rows, polygon, static_cast<std::uint8_t>(surface));
    };
    using Limits = std::pair<double, double>;
    std::map<int, std::vector<Limits>> cuts;
    for (const auto& bridge : design.bridges) {
        const auto& piece = design.pieces[design.straights[bridge.over]];
        const double distance = bridge.overStation - piece.station;
        cuts[bridge.over].emplace_back(distance - bridge.extent(), distance + bridge.extent());
        decks.push_back({world(piece.at(distance)), {std::cos(piece.heading), -std::sin(piece.heading)},
                         half, bridge.halfDeck, bridge.ramp, bridge.height, bridge.depth});
        if (bridge.underDepth == 0 || !design.profile.points.empty()) continue;

        const auto& under = design.pieces[design.straights[bridge.under]];
        const auto center = world(under.at(bridge.underStation - under.station));
        const CircuitPoint forward{std::cos(under.heading), -std::sin(under.heading)};
        const double extent = bridge.underExtent();
        // End the embankment before it can lower the road beyond the upper deck.
        const double room = (1 + bridge.ramp) * std::abs(std::sin(under.heading - piece.heading));
        const double shoulder = std::min(1.5, room / 4);
        const double bank = std::min(std::clamp(2 * bridge.underDepth, 6.0, 24.0), room - shoulder);
        const double acrossExtent = half + shoulder + bank;
        const double reachX = std::abs(forward.x) * extent + std::abs(forward.y) * acrossExtent;
        const double reachY = std::abs(forward.y) * extent + std::abs(forward.x) * acrossExtent;
        auto& groundHeight = layers["height"];
        groundHeight.resize(size);
        const int xmin = std::max(0, static_cast<int>((center.x - reachX) * cellsPerMetre));
        const int xmax = std::min(columns, static_cast<int>(std::ceil((center.x + reachX) * cellsPerMetre)));
        const int ymin = std::max(0, static_cast<int>((center.y - reachY) * cellsPerMetre));
        const int ymax = std::min(rows, static_cast<int>(std::ceil((center.y + reachY) * cellsPerMetre)));
        for (int y = ymin; y < ymax; ++y) {
            for (int x = xmin; x < xmax; ++x) {
                const auto offset = CircuitPoint{(x + 0.5) / cellsPerMetre, (y + 0.5) / cellsPerMetre} - center;
                const double edge = std::clamp((std::abs(forward.cross(offset)) - half - shoulder) / bank, 0.0, 1.0);
                const double crossFall = (1 + std::cos(pi * edge)) / 2;
                const double fall = bridge.underDepth * bridge.taper(offset.dot(forward), bridge.underRamp) * crossFall;
                auto& cell = groundHeight[static_cast<std::size_t>(y) * columns + x];
                cell = std::min(cell, static_cast<float>(-fall));
            }
        }
    }
    groundCells.resize(size, static_cast<std::uint8_t>(DrivingSurface::runoff));
    if (wallGap) {
        const double inside = half + *wallGap;
        for (const auto [offset, surface] : {std::pair(inside + wallThickness, DrivingSurface::barrier),
                                            std::pair(inside, DrivingSurface::runoff)}) {
            for (std::size_t i = 0; i < design.pieces.size(); ++i) paint(groundCells, design.pieces[i], samples[i], offset, surface);
        }
    }
    for (std::size_t i = 0; i < design.pieces.size(); ++i) {
        const auto& piece = design.pieces[i];
        const auto cut = cuts.find(piece.leg);
        if (cut == cuts.end()) paint(groundCells, piece, samples[i], half, DrivingSurface::road);
        else {
            auto& limits = cut->second;
            std::ranges::sort(limits);
            double start = 0;
            for (const auto& [entry, exit] : limits) {
                paint(groundCells, piece, std::array{start, entry}, half, DrivingSurface::road);
                start = exit;
            }
            paint(groundCells, piece, std::array{start, piece.length}, half, DrivingSurface::road);
        }
    }
    if (const auto& pit = design.pitLane) {
        constexpr auto road = static_cast<std::uint8_t>(DrivingSurface::road);
        pitSurface_.resize(size);
        for (std::size_t i = 0; i < pit->pieces.size(); ++i) {
            paint(pitSurface_, pit->pieces[i], pitSamples[i], pit->width / 2, DrivingSurface::road);
        }
        for (std::size_t i = 0; i < size; ++i) {
            if (groundCells[i] == road) pitSurface_[i] = 0;
            if (pitSurface_[i]) groundCells[i] = road;
        }
    }
    cells = groundCells;
    for (const auto& [leg, limits] : cuts) {
        const auto& piece = design.pieces[design.straights[leg]];
        paint(cells, piece, std::array{0.0, piece.length}, half, DrivingSurface::road);
    }

    const double startStation = design.startStation();
    const int count = std::max(24, circuit_detail::nearestInteger(length));
    const double spacing = length / count;
    base_.reserve(count);
    baseElevations_.reserve(count);
    for (int i = 0; i < count; ++i) {
        const double station = std::fmod(startStation + i * spacing, length);
        const auto piece = std::ranges::upper_bound(design.pieces, station, {}, [](const Piece& p) { return p.station + p.length; });
        base_.push_back(world(piece->at(station - piece->station)));
        baseElevations_.push_back(design.elevation(station));
    }
    if (!design.profile.points.empty()) {
        circuit_detail::ProfileTerrain terrain(columns, rows);
        for (int i = 0; i < count; ++i) {
            const int next = (i + 1) % count;
            // Leave an opening in the terrain for the lower road. The
            // elevated surface is sampled independently by deckContact.
            const double s = std::fmod(startStation + (i + .5) * spacing, length);
            const auto upper = std::ranges::find_if(design.bridges, [&](const auto& bridge) {
                return std::abs(s - bridge.overStation) < bridge.extent() + spacing;
            });
            if (upper == design.bridges.end()) {
                const auto under=std::ranges::any_of(design.bridges,[&](const auto& bridge) {
                    return std::abs(s-bridge.underStation)<bridge.halfDeck+10;
                });
                terrain.segment(base_[i], base_[next], baseElevations_[i], baseElevations_[next], half+(under?6:3));
            } else if (std::abs(s - upper->overStation) > upper->extent() - 2) {
                // Pin only the foot of each ramp. Extending the upper
                // datum inwards would raise the underpass shoulders.
                terrain.segment(base_[i], base_[next], 0, 0, half + 3);
            }
        }
        if (const auto& pit = design.pitLane) {
            for (const auto& piece : pit->pieces) {
                const int n = static_cast<int>(std::ceil(piece.length));
                for (int j = 0; j < n; ++j) {
                    const double a = piece.length * j / n, b = piece.length * (j + 1) / n;
                    terrain.segment(world(piece.at(a)), world(piece.at(b)), design.pitElevation(piece.station + a),
                                    design.pitElevation(piece.station + b), pit->width / 2 + 3);
                }
            }
        }
        terrain.bake(*this);
    }
    if (builtInAdelaide && count == 3780 && wallGap && !design.pitLane && design.profile.points.empty()) configureAdelaide();
    else if (suzuka()) configureSuzuka();
    else {
        loadLayer("bumps", 0.1F);
        // The historic station tables describe these particular alignments.
        // Do not assign them by a display name or a similar lap distance.
        struct Match { int metres; double start,pit,boxes; int side; };
        constexpr Match plans[]={
            {5031,4591.226,627.961,393,1}, {5040,4654.383,799.844,465,1},
            {3328,3226.913,412.759,281,1}, {4421,3329.843,742.717,302,1},
            {3798,3203.903,347.159,176,-1},{4390,4246.664,683.372,431,-1},
            {3813,3272.213,431.476,203,1}, {4778,4252.874,950.065,392,1},
            {6797,6457.374,820.777,402,1}, {3968,3468.866,855.912,548,1},
            {6940,6650.993,746.997,457,1}, {5800,5309.875,738.531,406,1},
            {4350,3871.171,801.813,493,1}, {4218,3827.735,637.851,350,-1}
        };
        if (const auto& pit=design.pitLane; pit && decks.empty()) {
            for (std::size_t i=0;i<std::size(plans);++i) {
                const auto& m=plans[i];
                if (count!=m.metres || std::abs(startStation-m.start)>.015 ||
                    std::abs(pit->length()-m.pit)>.015 || path.stem()!=circuits1989[i]) continue;
                auto course=std::make_shared<PeriodCourse>();
                course->round=int(i+1);
                course->side=m.side;
                course->centreBox=m.boxes;
                course->width=pit->width;
                course->length=pit->length();
                course->entry=std::remainder(pit->entry-startStation,length);
                course->exit=std::remainder(pit->exit-startStation,length);
                if (course->entry>=-25 || course->exit<=0) break;
                const int samples=int(std::ceil(2*course->length));
                auto part=pit->pieces.begin();
                for (int k=0;k<=samples;++k) {
                    const double s=course->length*k/samples;
                    while (part+1!=pit->pieces.end() && s>part->station+part->length) ++part;
                    course->lane.push_back(world(part->at(s-part->station)));
                }
                configurePeriod(std::move(course));
                break;
            }
        }
    }
    setStart(base_.front().x, base_.front().y);
    if (period || suzuka()) prepareKerbs();
}

} // namespace df
