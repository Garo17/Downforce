#include "export_ground.hpp"

#include "arrays.hpp"
#include "circuit_raster.hpp"
#include "research_rng.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <numeric>

namespace df::asset_export {
namespace {
using research::EvolutionStream;
using circuit_detail::nearestInteger;

template<unsigned Bits>
class SmallNumbers {
    EvolutionStream& random_;
    std::uint32_t bits_ = 0;
    unsigned remain_ = 0;
public:
    explicit SmallNumbers(EvolutionStream& random) : random_(random) {}
    unsigned below(unsigned upper) {
        // The vector layers inherit the original unsigned NumPy bounded
        // samples. Raw PCG words feed either four bytes or two halfwords.
        constexpr unsigned mask = (1u << Bits) - 1;
        const unsigned threshold = ((1u << Bits) - upper) % upper;
        for (;;) {
            if (!remain_) {
                bits_ = random_.next32();
                remain_ = 32 / Bits;
            }
            const unsigned product = (bits_ & mask) * upper;
            bits_ >>= Bits;
            --remain_;
            if ((product & mask) >= threshold) return product >> Bits;
        }
    }
};

void districtPaths(Image& image, const npz::Archive& data)
{
    const auto settings = data.at("settings").values<std::int32_t>();
    const auto coordinates = data.at("points").values<std::int32_t>();
    if (settings.size() % 5) throw std::runtime_error("Invalid Adelaide district paths.");
    std::size_t start = 0;
    for (std::size_t i = 0; i < settings.size(); i += 5) {
        const int kind = settings[i], weight = settings[i + 2], closed = settings[i + 3], n = settings[i + 4];
        const auto ink = color(unsigned(settings[i + 1]));
        if (n < 0 || std::size_t(n) > coordinates.size() - start)
            throw std::runtime_error("Invalid Adelaide district path lengths.");
        const auto con = [&](unsigned j) {
            if (j >= unsigned(n)) throw std::runtime_error("Invalid Adelaide district coordinate.");
            return coordinates[start + j];
        };
        if (kind <= 2) {
            std::vector<XY> path;
            for (int j = 0; j < n; j += 2) path.push_back({double(con(j)), double(con(j + 1))});
            if (kind == 0) image.polygon(path, ink, weight);
            else image.lines(path, ink, weight, closed != 0);
        } else if (kind == 3) {
            const int r = con(2);
            image.ellipse({con(0) - r, con(1) - r, 2 * r, 2 * r}, ink, weight);
        } else if (kind == 4) image.rectangle({con(0), con(1), con(2), con(3)}, ink, weight);
        else if (kind == 5) image.ellipse({con(0), con(1), con(2), con(3)}, ink, weight);
        else throw std::runtime_error("Unrecognised Adelaide district path.");
        start += static_cast<unsigned>(n);
    }
    if (start != coordinates.size()) throw std::runtime_error("Unused Adelaide district coordinates.");
}

struct SoilPatch {
    int diameter;
    std::vector<std::array<float, 4>> weight;
};

SoilPatch litter(double radius, EvolutionStream& random)
{
    const int n = int(std::ceil(radius * 4)), diameter = 2 * n + 1;
    const auto count = std::size_t(diameter) * diameter;
    SoilPatch patch{diameter, std::vector<std::array<float, 4>>(count)};
    std::array<float, 4> phase;
    for (auto& angle : phase) angle = float(random.unit() * (2 * std::numbers::pi));
    std::vector<float> scatter(count), flecks(count);
    for (auto& value : scatter) value = float(random.next32() >> 8) * 0x1p-24f;
    const float spread = float(.34 + random.unit() * (.57 - .34));
    for (auto& value : flecks) value = float(random.next32() >> 8) * 0x1p-24f;
    for (int x = -n; x <= n; ++x) for (int y = -n; y <= n; ++y) {
        const auto i = std::size_t(x + n) * diameter + y + n;
        const float u = x / 4.f, v = y / 4.f, d = std::hypot(u, v);
        const float drift = std::sin(u * 1.7f + phase[0]) * std::cos(v * 1.3f + phase[1]) +
            .5f * std::sin(u * 3.1f + v * 2.3f + phase[2]) + .35f * std::cos(v * 4.7f + phase[3]);
        const float falloff = std::clamp(1 - d / float(radius), 0.f, 1.f);
        const float edge = d / float(radius) + drift * .13f + (scatter[i] - .5f) * .27f;
        const float soil = std::clamp((spread - edge) * 3.4f, 0.f, 1.f);
        const float close = std::max(0.f, 1 - d / 1.05f);
        const float shade = 1 - .28f * std::pow(falloff, 1.6f) - .58f * close * close;
        const float soilTone = (scatter[i] - .5f) * 39;
        std::array earth{123 + soilTone, 94 + soilTone, 60 + soilTone};
        const bool leaf = flecks[i] < falloff * (.18f + .12f * drift);
        if (leaf) earth = scatter[i] > .44f ? std::array{204.f,161.f,81.f} : std::array{83.f,62.f,39.f};
        const float coverage = std::max(soil, leaf ? .87f : 0.f), painted = shade * coverage;
        patch.weight[i] = {(1 - coverage) * shade, earth[0] * painted, earth[1] * painted, earth[2] * painted};
    }
    return patch;
}

void planting(Image& image, const std::filesystem::path& art)
{
    EvolutionStream random(1937);
    std::vector<SoilPatch> patches;
    for (double radius : {3.5, 4.75, 6.}) for (int i = 0; i < 12; ++i) patches.push_back(litter(radius, random));
    const auto plants = npz::read(art / "ground-planting.npz");
    for (auto key : {"district", "victoria"}) {
        const auto trees = plants.at(key).values<double>();
        if (trees.size() % 3) throw std::runtime_error("Invalid Adelaide planting data.");
        for (std::size_t i = 0; i < trees.size(); i += 3) {
            const auto radius = trees[i + 2];
            const unsigned group = unsigned(radius > 4.8) + unsigned(radius > 7.1);
            // One bounded uint32 per tree, inclusive of off-map planting.
            std::uint64_t draw;
            do { draw = std::uint64_t(random.next32()) * 12; } while (std::uint32_t(draw) < 4);
            const auto& patch = patches[group * 12 + (draw >> 32)];
            const int n = patch.diameter / 2;
            const int sx = nearestInteger(trees[i] * 4) - n, sy = nearestInteger(trees[i + 1] * 4) - n;
            for (int y = std::max(0, sy); y < std::min(image.height, sy + patch.diameter); ++y) {
                for (int x = std::max(0, sx); x < std::min(image.width, sx + patch.diameter); ++x) {
                    auto& ink = image.at(x, y);
                    const int r = ink[0], g = ink[1], b = ink[2];
                    const bool green = (r > g - 14 && r < g + 31) || g - b > 75;
                    if (!(g - b > 42 && green && g > 100 && g < 170)) continue;
                    const auto& patchInk = patch.weight[std::size_t(x - sx) * patch.diameter + y - sy];
                    for (unsigned c = 0; c < 3; ++c) ink[c] = Byte(ink[c] * patchInk[0] + patchInk[c + 1]);
                }
            }
        }
    }
}

constexpr int startStation = -240, ppm = 16, left = 8, stripWidth = lap * ppm, stripHeight = 28 * ppm;

std::array<double, lap> racingLine()
{
    constexpr std::array<double, 2> knots[]{
        {-240,0},{90,2.5},{166,2.6},{196,-3.6},{226,3.5},{271,1},{309,2.8},{344,-3.5},
        {392,2.9},{526,-2.8},{611,-3.5},{651,3.8},{693,-2.6},{773,3},{807,-3.5},{844,2.6},
        {920,-3.1},{956,3.7},{995,-2.6},{1180,2.8},{1231,-3.5},{1319,3.7},{1368,-3},
        {1401,-3.5},{1437,3.7},{1482,-3},{1712,-3.5},{1793,3.9},{1870,-3.4},{2125,-.6},
        {2450,-3},{2657,-4},{2711,4.4},{2760,-2.8},{2820,3},{2868,-3.6},{2910,2.4},
        {2956,-3.5},{3024,2.5},{3083,-3.6},{3160,2.7},{3240,-2.6},{3294,3.6},{3350,-3.6},
        {3409,-3.6},{3451,4},{3490,-2.7},{3540,0}
    };
    std::array<double, lap> path{}, smooth{};
    auto next = std::begin(knots) + 1;
    for (int i = 0; i < int(lap); ++i) {
        const int station = startStation + i;
        while (next + 1 != std::end(knots) && (*next)[0] < station) ++next;
        const auto [a, lo] = *(next - 1);
        const auto [b, hi] = *next;
        path[i] = std::lerp(lo, hi, std::clamp((station - a) / (b - a), 0., 1.));
    }
    std::array<double, 25> kernel{};
    for (unsigned i = 0; i < kernel.size(); ++i)
        kernel[i] = .5 - .5 * std::cos((2 * std::numbers::pi / 24) * i);
    const double sum = std::accumulate(kernel.begin(), kernel.end(), 0.);
    for (unsigned i = 0; i < lap; ++i) for (unsigned j = 0; j < kernel.size(); ++j)
        smooth[i] += path[(i + lap - 12 + j) % lap] * kernel[j] / sum;
    return smooth;
}

void wear(Image& strip)
{
    const auto line = racingLine();
    constexpr int braking[]{196,344,651,807,956,1437,2711,2868,2956,3451};
    std::array<double, lap> strength{};
    for (int i = 0; i < int(lap); ++i) {
        double load = .45;
        for (int corner : braking) {
            const double t = (startStation + i - corner + 24) / 49.;
            load += .55 * std::exp(-t * t);
        }
        strength[i] = load;
    }
    constexpr int spread = 3 * ppm;
    std::array<double, 2 * spread + 1> wearProfile{};
    for (int i = 0; i <= 2 * spread; ++i) {
        const double d = (i - spread - 1) / double(ppm);
        const double profile = (std::abs(d) - .79) / .46;
        wearProfile[i] = 8 * std::exp(-.5 * d * d) + 14 * std::exp(-profile * profile);
    }
    for (int x = 0; x < stripWidth; ++x) {
        const double s = std::min(double(lap - 1), (x + .5) / ppm);
        const int i = int(s), next = std::min(int(lap - 1), i + 1);
        const double centre = (std::lerp(line[i], line[next], s - i) + left) * ppm - .5;
        const double load = std::lerp(strength[i], strength[next], s - i);
        const int row = int(std::floor(centre));
        for (int j = 0; j < 2 * spread; ++j) {
            const int y = row + j - spread;
            if (y < 0 || y >= stripHeight) continue;
            auto& shade = strip.at(x, y)[0];
            const double band = std::lerp(wearProfile[j + 1], wearProfile[j], centre - row);
            shade = Byte(shade - Byte(load * band));
        }
    }
}

void roadMarkings(Image& strip, const Json& marks)
{
    constexpr int sub = 4;
    EvolutionStream random(1989);
    for (const auto& mark : marks.as_array()) {
        const int tone = mark[0].get<int>();
        const double weight = mark[1].as_number();
        auto path = points(mark[2]);
        double leftPixel = stripWidth, rightPixel = 0, top = stripHeight, bottom = 0;
        for (auto& [x, y] : path) {
            x = (x - startStation) * ppm;
            y = (y + left) * ppm;
            leftPixel = std::min(leftPixel, x);
            rightPixel = std::max(rightPixel, x);
            top = std::min(top, y);
            bottom = std::max(bottom, y);
        }
        const double margin = weight * ppm * .5 + 1;
        const int x = int(std::floor(leftPixel - margin)), y = int(std::floor(top - margin));
        const int w = int(std::ceil(rightPixel + margin)) - x, h = int(std::ceil(bottom + margin)) - y;
        const int width = std::max(1, nearestInteger(weight * ppm * sub));
        Image stamp(w * sub, h * sub);
        for (auto& [u, v] : path) {
            const int snap = weight > 0 ? 1 - width % 2 : 0;
            u = std::floor((u - x) * sub) - snap;
            v = std::floor((v - y) * sub) - snap;
        }
        if (weight) stamp.lines(path, {1,0,0,0}, width, false);
        else stamp.polygon(path, {1,0,0,0});
        std::vector<double> gaps;
        if (tone > 128)
            for (int i = 0; i <= w / 7; ++i) gaps.push_back(random.unit());
        for (int i = 0; i < w; ++i) for (int j = 0; j < h; ++j) {
            int count = 0;
            for (int dx = 0; dx < sub; ++dx) for (int dy = 0; dy < sub; ++dy)
                count += stamp.at(i * sub + dx, j * sub + dy)[0];
            if (!count) continue;
            double alpha = double(count) / (sub * sub);
            if (tone > 128) alpha *= (.97 - .38 * std::pow(gaps[i / 7], 5)) * (1 - .89 * std::pow(random.unit(), 11));
            if (x + i < 0 || x + i >= strip.width || y + j < 0 || y + j >= strip.height) continue;
            auto& value = strip.at(x + i, y + j)[0];
            value = Byte(nearestInteger(value + alpha * (tone - value)));
        }
    }
}
} // namespace

Image surroundMap(const std::filesystem::path& art)
{
    constexpr int size = 3200;
    Image result(size, size, {79,108,61,255});
    EvolutionStream random(1995);
    constexpr std::array<double, 2> turf[]{{86,61}, {20.25,31}, {5.4,23}};
    for (const auto& [spacing, amount] : turf) {
        const int samples = std::max(2, nearestInteger(size / spacing));
        Image patch(samples, samples);
        SmallNumbers<8> values(random);
        for (int x = 0; x < samples; ++x) for (int y = 0; y < samples; ++y) {
            const auto noise = values.below(unsigned(amount));
            patch.at(x, y) = {Byte(noise), Byte(noise / 2), Byte(noise / 4), 255};
        }
        const auto grain = patch.scaled(size, size);
        for (std::size_t i = 0; i < grain.pixels.size(); ++i) {
            auto& pixel = result.pixels[i];
            for (unsigned c = 0; c < 3; ++c) pixel[c] = Byte(std::min(255, pixel[c] + grain.pixels[i][c]));
        }
    }
    for (auto& pixel : result.pixels) pixel[0] = std::max<Byte>(110, pixel[0]);
    const auto park = read_json(art / "park-paths.json");
    for (const auto& path : park.as_array()) result.polygon(points(path[1]), color(path[0]));
    districtPaths(result, npz::read(art / "district-paths.npz"));
    return result;
}

Texture groundMap(const Course& course, const std::filesystem::path& art, const Image& district)
{
    const int w = course.track.columns, h = course.track.rows;
    auto soil = district.cut({int(border), int(border), (w + 1) / 2, (h + 1) / 2})
                .scaled((w + 1) / 2 * 2, (h + 1) / 2 * 2).cut({0, 0, w, h});
    const auto& cells = course.track.groundCells;
    std::vector<bool> pavement(cells.size());
    for (std::size_t i = 0; i < cells.size(); ++i) pavement[i] = cells[i] == 1;
    const auto shoulder = unsigned(std::ceil((course.track.wallGap.value_or(0) + .5) * 2 * std::sqrt(2.)));
    for (unsigned band = 0; band < shoulder; ++band) {
        auto next = pavement;
        for (int y = 0; y < h; ++y) for (int x = 0; x < w; ++x) {
            const auto i = std::size_t(y) * w + x;
            if (cells[i] == 2) continue;
            next[i] = pavement[i] || (x && pavement[i - 1]) || (x + 1 < w && pavement[i + 1]) ||
                      (y && pavement[i - w]) || (y + 1 < h && pavement[i + w]);
        }
        pavement = std::move(next);
    }
    for (std::size_t i = 0; i < cells.size(); ++i) {
        if (cells[i] == 1) soil.pixels[i] = {99,98,91,255};
        else if (pavement[i]) soil.pixels[i] = {135,125,132,255};
    }
    auto full = soil.scaled(w * 2, h * 2);
    planting(full, art);
    drawPaths(full, read_json(art / "ground-paths.json"));
    EvolutionStream random(1967);
    for (int first = 0; first < full.width; first += 128) {
        SmallNumbers<16> grain(random);
        for (int x = first; x < std::min(first + 128, full.width); ++x) for (int y = 0; y < full.height; ++y) {
            const int noise = int(grain.below(15)) - 7;
            auto& pixel = full.at(x, y);
            for (unsigned c = 0; c < 3; ++c) pixel[c] = Byte(std::clamp(pixel[c] + noise, 0, 255));
        }
    }
    return full.texture(3);
}

Texture pavingAtlas(const std::filesystem::path& art)
{
    const auto layout = read_json(art / "paving-paths.json");
    Image strip(stripWidth, stripHeight, {128,0,0,255});
    drawPaths(strip, layout.at("repairs"));
    roadMarkings(strip, layout.at("marks"));
    wear(strip);
    if (const auto* crumbs = layout.find("crumbs")) drawPaths(strip, *crumbs);
    for (double track : {10.2, 11.8}) {
        const double centre = (track + left) * ppm;
        const int row = int(centre);
        constexpr int begin = (-210 - startStation) * ppm, end = (42 - startStation) * ppm, width = 10;
        for (int x = begin; x < end; ++x) for (int y = row - width; y <= row + width; ++y) {
            auto& ink = strip.at(x, y)[0];
            const double coverage = std::clamp(.5 + (width / 2. - std::abs(y + .5 - centre)) / 2, 0., 1.);
            const double taper = std::min(1., std::min(x - begin + .5, end - x - .5) / width);
            ink = Byte(nearestInteger(ink + coverage * taper * std::min(0, 121 - int(ink))));
        }
    }
    drawPaths(strip, layout.at("grid"));
    constexpr int pad = int(pavingLayout[3] * ppm), step = int(pavingLayout[1]) * ppm;
    constexpr int tileW = step + pad * 2, sliceCount = lap / int(pavingLayout[1]);
    Texture result{tileW, sliceCount * stripHeight, 1, 1, false, false, false, true, {}};
    result.pixels.reserve(tileW * sliceCount * stripHeight);
    for (int slice = 0; slice < sliceCount; ++slice) for (int y = 0; y < stripHeight; ++y)
        for (int x = 0; x < tileW; ++x) result.pixels.push_back(strip.at((x + slice * step - pad + stripWidth) % stripWidth, y)[0]);
    return result;
}

} // namespace df::asset_export
