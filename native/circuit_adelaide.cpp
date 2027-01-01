#include "circuit_raster.hpp"

#include <charconv>
#include <fstream>
#include <limits>

namespace df {
namespace {

using circuit_detail::nearestInteger;
using circuit_detail::Pixel;
using circuit_detail::toPixel;
using circuit_detail::wrap;
constexpr int stations = 3780;
constexpr int pitIn = -212;
constexpr int pitOut = 48;
constexpr double pitWall = 7.25;
constexpr double wallThickness = 1.5;

// Station, sealed width and symmetric drainage fall in millimetres per metre.
constexpr double roadProfile[][3]{
    {0,12,3}, {140,12,3}, {180,11.6,4}, {221,11.4,4}, {275,12,4}, {315,12,4}, {355,13.5,6},
    {394,13,15}, {590,13,16}, {641,14,5}, {660,13,4}, {692,11.6,14}, {757,11.6,17}, {801,12.6,4},
    {819,12.4,5}, {851,11.5,17}, {907,11.5,17}, {948,12.8,4}, {965,12.6,5}, {993,11.6,16},
    {1074,11.6,17}, {1108,12.6,6}, {1146,11.6,16}, {1190,11.5,15}, {1244,12.2,9}, {1315,11.6,14},
    {1390,11.6,14}, {1434,13.2,4}, {1452,13.2,5}, {1492,12.4,16}, {1700,12.4,16}, {1750,13.1,6},
    {1806,12.5,8}, {1860,13.3,11}, {1940,13.6,15}, {2095,13.6,15}, {2132,14,5}, {2176,13.6,15},
    {2304,13.6,15}, {2345,14,5}, {2387,13.6,15}, {2610,13.6,15}, {2688,14.4,4}, {2727,13.7,5},
    {2778,12.4,14}, {2830,12.4,14}, {2876,13,5}, {2935,12,9}, {2974,11.6,4}, {3140,12,4},
    {3360,12,4}, {3425,13.4,3}, {3460,13,3}, {3500,12,3}
};

constexpr double apronProfile[][2]{{-296,0}, {-268,5}, {-235,10.5}, {-214,11.9}, {35,11.9}, {68,9}, {112,4.8}, {148,0}};

// Ground outside the white lines on the left and right, before the wall.
constexpr double vergeProfile[][3]{
    {0,3.6,1}, {48,3.6,1}, {76,3.6,5.2}, {151,3.6,1}, {175,5,3}, {198,5,10}, {212,7,7}, {229,10,4.5},
    {265,3,4}, {323,2.5,3}, {351,2.5,4}, {385,1,1}, {600,1,1}, {638,5,2.4}, {653,6,2.4}, {687,1.3,1.1},
    {765,1.3,1.1}, {801,2.4,4.5}, {816,2.4,4}, {843,1.1,1.1}, {911,1.1,1.1}, {945,4.5,2.4},
    {963,4,2.4}, {991,1,1.5}, {1170,1,1.5}, {1202,2.5,2.5}, {1345,2.5,2.5}, {1380,1,1}, {1425,5,2.5},
    {1442,5,2.5}, {1480,1.1,1.3}, {1690,1.1,1.3}, {1750,3,2.5}, {1804,4,2.5}, {1850,6,2.5}, {1915,1,1.4},
    {2600,1,1.4}, {2675,5,2.5}, {2710,12,2.5}, {2735,7,2.5}, {2770,1.1,1.5}, {2820,1.1,1.5},
    {2855,2.5,3.5}, {2890,2.5,4}, {2957,2.5,7}, {3010,3,4}, {3075,3,6}, {3150,4,3}, {3270,7,3},
    {3350,4,4}, {3418,6,3}, {3450,13,4}, {3480,9,3}, {3520,3.6,2.5}, {3580,3.6,1}
};

constexpr std::pair<int, int> leftKerbs[]{
    {180,210}, {232,258}, {326,368}, {660,680}, {786,826}, {960,980}, {1188,1268}, {1344,1366},
    {1446,1466}, {1742,1774}, {1826,1880}, {2726,2754}, {2840,2894}, {2934,2974}, {3058,3108},
    {3322,3348}, {3474,3510}
};

constexpr std::pair<int, int> rightKerbs[]{
    {162,186}, {212,242}, {356,378}, {630,672}, {818,836}, {936,976}, {1290,1350}, {1416,1458},
    {1768,1848}, {2684,2742}, {2888,2910}, {2966,2990}, {3100,3126}, {3244,3334}, {3424,3484}
};

constexpr int joints[]{316,363,612,670,784,826,930,978,1165,1269,1351,1406,1464,1734,1847,2122,2338,2635,2765,2848,2936,2973};

template<std::size_t N, std::size_t Columns>
std::vector<double> profile(const double (&values)[N][Columns], std::size_t column = 1)
{
    std::vector<std::pair<double, double>> samples;
    for (const auto& row : values) samples.emplace_back(double(wrap(static_cast<int>(row[0]), stations)), row[column]);
    std::ranges::sort(samples);
    samples.insert(samples.begin(), {samples.back().first - stations, samples.back().second});
    samples.emplace_back(samples[1].first + stations, samples[1].second);
    std::vector<double> output;
    output.reserve(stations);
    std::size_t right = 1;
    for (int i = 0; i < stations; ++i) {
        while (samples[right].first <= i) ++right;
        const auto [start, a] = samples[right - 1];
        const auto [stop, b] = samples[right];
        output.push_back(a + (b - a) / (stop - start) * (i - start));
    }
    return output;
}

std::vector<float> survey(const std::filesystem::path& path, int columns, int rows)
{
    std::ifstream input(path);
    std::vector<std::vector<float>> samples;
    std::string line;
    while (std::getline(input, line)) {
        if (line.empty() || line.front() == '#') continue;
        std::vector<float> row;
        for (std::size_t start = 0; start < line.size();) {
            const auto delimiter = line.find(',', start);
            const auto end = delimiter == line.npos ? line.size() : delimiter;
            const auto first = line.data() + start;
            const auto last = line.data() + end;
            float value{};
            const auto [parsed, error] = std::from_chars(first, last, value);
            if (error != std::errc{} || parsed != last || !std::isfinite(value)) {
                throw std::runtime_error("Invalid Adelaide elevation survey value.");
            }
            row.push_back(value);
            start = end + 1;
        }
        if ((!samples.empty() && row.size() != samples.front().size()) || row.size() < 2 || row.size() > 4096 || samples.size() >= 4096) {
            throw std::runtime_error("Invalid Adelaide elevation survey dimensions.");
        }
        samples.push_back(std::move(row));
    }
    if (samples.size() < 2) throw std::runtime_error("Cannot read the Adelaide elevation survey CSV beside its layout.");
    const auto surveyedRows = samples.size(), surveyedColumns = samples.front().size();
    std::vector<float> intermediate(static_cast<std::size_t>(rows) * surveyedColumns);
    for (int y = 0; y < rows; ++y) {
        const double at = (y + 0.5) * (double(surveyedRows - 1) / rows);
        const auto source = static_cast<std::size_t>(at);
        const auto t = static_cast<float>(at - double(source));
        for (std::size_t x = 0; x < surveyedColumns; ++x) {
            const float a = samples[source][x], b = samples[source + 1][x];
            intermediate[static_cast<std::size_t>(y) * surveyedColumns + x] = a + (b - a) * t;
        }
    }
    std::vector<float> heights(static_cast<std::size_t>(rows) * columns);
    for (int x = 0; x < columns; ++x) {
        const double at = (x + 0.5) * (double(surveyedColumns - 1) / columns);
        const auto source = static_cast<std::size_t>(at);
        const auto t = static_cast<float>(at - double(source));
        for (int y = 0; y < rows; ++y) {
            const auto n = static_cast<std::size_t>(y) * surveyedColumns + source;
            const float a = intermediate[n], b = intermediate[n + 1];
            heights[static_cast<std::size_t>(y) * columns + x] = a + (b - a) * t;
        }
    }
    return heights;
}

float binary16(double value)
{
    if (value == 0) return 0;
    int exponent;
    std::frexp(value, &exponent);
    const int shift = std::min(24, 11 - exponent);
    return static_cast<float>(std::ldexp(nearestInteger(std::ldexp(value, shift)), -shift));
}

Pixel linePixel(CircuitPoint point)
{
    return {static_cast<int>(point.x * Circuit::cellsPerMetre), static_cast<int>(point.y * Circuit::cellsPerMetre)};
}

} // namespace

const std::vector<std::array<double,2>>& Circuit::adelaideWalls()
{
    static const auto walls=[] {
        const auto left=profile(vergeProfile,1),right=profile(vergeProfile,2);
        const auto width=profile(roadProfile,1),pit=profile(apronProfile);
        std::vector<std::array<double,2>> result(stations);
        for (int i=0;i<stations;++i) result[i]={.5*width[i]+left[i],.5*width[i]+std::max(right[i],pit[i]+.72)};
        return result;
    }();
    return walls;
}

void Circuit::configureAdelaide()
{
    adelaide = true;
    auto left = profile(vergeProfile, 1), right = profile(vergeProfile, 2);
    auto half = profile(roadProfile, 1), crown = profile(roadProfile, 2);
    const auto pitApron = profile(apronProfile);
    std::vector<CircuitPoint> normal;
    normal.reserve(stations);
    timingWidths_.reserve(stations);
    for (int i = 0; i < stations; ++i) {
        auto n = (base_[wrap(i + 1, stations)] - base_[wrap(i - 1, stations)]).right();
        normal.push_back(n * (1 / n.length()));
        half[i] *= 0.5;
        crown[i] *= 0.001;
        right[i] = std::max(right[i], pitApron[i] + 0.72);
        timingWidths_.push_back({half[i], half[i] + pitApron[i]});
    }
    std::vector<std::uint8_t> barriers(cells.size()), bumps(cells.size());
    constexpr auto barrier = static_cast<std::uint8_t>(DrivingSurface::barrier);
    constexpr auto road = static_cast<std::uint8_t>(DrivingSurface::road);
    for (const int side : {-1, 1}) {
        const auto& gaps = side < 0 ? left : right;
        const auto inner = [&](int i) { return base_[i] + normal[i] * ((half[i] + gaps[i]) * side); };
        const auto outer = [&](int i) { return inner(i) + normal[i] * (wallThickness * side); };
        std::vector<Pixel> strip;
        strip.reserve(stations * 2 + 2);
        for (int i = 0; i < stations; ++i) strip.push_back(toPixel(inner(i)));
        strip.push_back(toPixel(inner(0)));
        strip.push_back(toPixel(outer(0)));
        for (int i = stations - 1; i >= 0; --i) strip.push_back(toPixel(outer(i)));
        circuit_detail::rasterPolygon(barriers, columns, rows, strip, barrier);
    }
    const auto first = wrap(pitIn, stations), last = wrap(pitOut, stations);
    const auto axis = CircuitPoint{normal.front().y, -normal.front().x};
    const auto capA = base_[first] - axis * 0.35, capB = base_[last] + axis * 0.35;
    const std::array divider{toPixel(capA + normal[first] * (pitWall - 0.20)),
        toPixel(capB + normal[last] * (pitWall - 0.20)), toPixel(capB + normal[last] * (pitWall + 1)),
        toPixel(capA + normal[first] * (pitWall + 1))};
    circuit_detail::rasterPolygon(barriers, columns, rows, divider, barrier);
    for (const int i : joints) {
        const auto a = linePixel(base_[i] - normal[i] * half[i]), b = linePixel(base_[i] + normal[i] * half[i]);
        const std::uint8_t amount = (i == 316 || i == 1165 || i == 1847 || i == 2936) ? 8 : 4;
        circuit_detail::rasterLine(bumps, columns, rows, a, b, amount, 2);
    }
    const auto paintKerbs = [&](int side, std::span<const std::pair<int, int>> ranges) {
        const auto pixel = [&](int i) { return linePixel(base_[i] + normal[i] * (side * (half[i] + 0.78))); };
        for (const auto& [begin, end] : ranges) {
            const std::uint8_t kick = begin > 1740 && begin < 1900 ? 24 : 16;
            auto a = pixel(begin);
            for (int i = begin + 1; i <= end; ++i) {
                const auto b = pixel(i);
                circuit_detail::rasterLine(bumps, columns, rows, a, b, kick, 2);
                a = b;
            }
        }
    };
    paintKerbs(-1, leftKerbs);
    paintKerbs(1, rightKerbs);

    auto surveyPath = path;
    surveyPath.replace_extension(".csv");
    const auto elevations = survey(surveyPath, columns, rows);
    auto heights = elevations;
    std::vector<float> drainage(cells.size(), 0.5F);
    std::ranges::fill(cells, std::uint8_t{0});
    // Visit each cell once per block, selecting the first local station to
    // identify it. Overlapping blocks always sample the unmodified survey.
    std::vector<std::uint8_t> seen(cells.size());
    for (int block = 0; block < stations; block += 180) {
        bool alongsidePits = false;
        for (int i = block; i < block + 180; ++i) alongsidePits |= pitApron[i] > 0;
        const int maxQuarter = alongsidePits ? 77 : 48;
        const auto marker = static_cast<std::uint8_t>(block / 180 + 1);
        for (int step = 0; step < 720; ++step) {
            const int k = block + step / 4, next = (k + 1) % stations;
            const double part = (step % 4) * 0.25;
            const auto center = base_[k] + (base_[next] - base_[k]) * part;
            const auto n = normal[k] + (normal[next] - normal[k]) * part;
            for (int quarter = -48; quarter <= maxQuarter; ++quarter) {
                const auto pixel = linePixel(center + n * (0.25 * quarter));
                if (pixel.x < 0 || pixel.x >= columns || pixel.y < 0 || pixel.y >= rows) continue;
                const auto cell = static_cast<std::size_t>(pixel.y) * columns + pixel.x;
                if (seen[cell] == marker) continue;
                seen[cell] = marker;
                const CircuitPoint point{(pixel.x + 0.5) / cellsPerMetre, (pixel.y + 0.5) / cellsPerMetre};
                const auto delta = point - base_[k];
                const auto localNormal = normal[k];
                const double along = delta.cross(localNormal), across = delta.dot(localNormal);
                const auto j = wrap(k + (along > 0 ? 1 : along < 0 ? -1 : 0), stations);
                const auto local = [&](const std::vector<double>& profile) {
                    return profile[k] + std::abs(along) * (profile[j] - profile[k]);
                };
                const double halfWidth = local(half), extra = local(pitApron), fall = local(crown);
                double inward = halfWidth - std::abs(across) + (across > 0 ? extra : 0);
                double station = std::fmod(k + along + stations / 2.0, stations);
                if (station < 0) station += stations;
                station -= stations / 2.0;
                const double beside = std::max(halfWidth - across, across - 9.05);
                const double past = std::max(pitIn - station, station - pitOut);
                inward = std::min(inward, std::max(beside, past));
                cells[cell] = nearestInteger(255 * std::clamp(0.5 + inward, 0.0, 1.0)) >= 128 ? road : 0;
                const double edge = std::min(std::abs(across), halfWidth);
                const double blend = std::clamp(1 - (std::abs(across) - halfWidth) / 4, 0.0, 1.0);
                heights[cell] = static_cast<float>(elevations[cell] - fall * blend * (std::sqrt(edge * edge + 0.25) - 0.5));
                const double q = edge / halfWidth;
                drainage[cell] = binary16(0.48 + 12 * fall - 0.25 * q * q * q);
            }
        }
    }
    std::vector<float> rides(bumps.size());
    const auto millimetre = binary16(0.001);
    for (std::size_t i = 0; i < cells.size(); ++i) {
        if (barriers[i]) cells[i] = barrier;
        if (bumps[i]) rides[i] = binary16(bumps[i] * millimetre);
    }
    groundCells = cells;
    layers["height"] = std::move(heights);
    layers["drainage"] = std::move(drainage);
    layers["bumps"] = std::move(rides);
}

} // namespace df
