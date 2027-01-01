#include "export_course.hpp"
#include "export_image.hpp"
#include "export_texture.hpp"

#include "circuit_raster.hpp"
#include "random_stream.hpp"
#include "research_rng.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <numeric>

namespace df::asset_export {
namespace {
using research::EvolutionStream;
using circuit_detail::nearestInteger;
using circuit_detail::Pixel;
using circuit_detail::rasterLine;

constexpr auto precisePi = std::numbers::pi_v<double>;

Texture tileTexture(unsigned width, unsigned height, unsigned channels)
{
    return {width, height, 1, channels, false, true, true, true,
            std::vector<Byte>(std::size_t(width) * height * channels)};
}

Byte scaledByte(float value)
{
    return Byte(nearestInteger(255 * std::clamp(value, 0.f, 1.f)));
}

std::vector<float> uniform(EvolutionStream& random, unsigned width, unsigned height)
{
    std::vector<float> values(std::size_t(width) * height);
    for (auto& value : values) value = float(random.next32() >> 8) * 0x1p-24f;
    return values;
}

std::vector<float> smoothField(EvolutionStream& random, unsigned width, unsigned height,
                               unsigned sourceWidth, unsigned sourceHeight)
{
    const auto samples = uniform(random, sourceWidth, sourceHeight);
    const auto axis = [](unsigned index, unsigned source, unsigned target) {
        const float value = index * (float(source) / target);
        const unsigned base = static_cast<unsigned>(value);
        const float t = value - base;
        return std::pair{base, t * t * (3 - 2 * t)};
    };
    std::vector<float> vertical(std::size_t(sourceWidth) * height), result(std::size_t(width) * height);
    for (unsigned y = 0; y < height; ++y) {
        const auto [row, t] = axis(y, sourceHeight, height);
        for (unsigned x = 0; x < sourceWidth; ++x) {
            vertical[y * sourceWidth + x] =
                samples[row * sourceWidth + x] * (1 - t) +
                samples[((row + 1) % sourceHeight) * sourceWidth + x] * t;
        }
    }
    for (unsigned x = 0; x < width; ++x) {
        const auto [col, t] = axis(x, sourceWidth, width);
        for (unsigned y = 0; y < height; ++y) {
            result[y * width + x] =
                vertical[y * sourceWidth + col] * (1 - t) +
                vertical[y * sourceWidth + (col + 1) % sourceWidth] * t;
        }
    }
    return result;
}

// Python's Random.gauss consumes two uniforms and retains the second
// Box–Muller sample independently of later uniform draws.
class GrassRandom {
    RandomStream stream_{1956};
    std::optional<double> pending_;
public:
    unsigned below(unsigned n) { return stream_.below(n); }
    double uniform(double a, double b) { return stream_.uniform(a, b); }
    double angle() {
        if (const auto value = std::exchange(pending_, {})) return .45 + *value * .83;
        const double phase = stream_.unit() * (2 * precisePi);
        const double magnitude = std::sqrt(-2 * std::log(1 - stream_.unit()));
        pending_ = std::sin(phase) * magnitude;
        return .45 + std::cos(phase) * magnitude * .83;
    }
};

void grassBlade(Image& field, int x, int y, double u, double v,
                double length, double width, unsigned ink)
{
    const XY base{double(x), double(y)}, tip{x + u * length, y + v * length};
    const std::array light{base, XY{x - v * width, y + u * width}, tip};
    const std::array shade{XY{x + v * width, y - u * width}, base, tip};
    field.polygon(shade, {Byte(ink - 40),0,0,0});
    field.polygon(light, {Byte(ink + 36),0,0,0});
}

void blur(std::vector<double>& field, unsigned width, unsigned height, bool xAxis)
{
    auto input = field;
    for (unsigned y = 0; y < height; ++y) for (unsigned x = 0; x < width; ++x) {
        const unsigned a = xAxis ? y * width + (x + width - 1) % width : ((y + height - 1) % height) * width + x;
        const unsigned b = xAxis ? y * width + (x + 1) % width : ((y + 1) % height) * width + x;
        field[y * width + x] = .5 * input[y * width + x] + .25 * (input[a] + input[b]);
    }
}

void materialChannel(Texture& target, unsigned channel, std::span<const double> field)
{
    const double mean = std::accumulate(field.begin(), field.end(), 0.) / field.size();
    double sum = 0;
    for (const auto value : field) sum += (value - mean) * (value - mean);
    const double scale = 48 / std::sqrt(sum / field.size());
    for (std::size_t i = 0; i < field.size(); ++i)
        target.pixels[4 * i + channel] = Byte(std::clamp(127 + (field[i] - mean) * scale, 0., 255.));
}
} // namespace

Texture surfaceNoise()
{
    constexpr int size = 512, width = size / 2;
    auto result = tileTexture(width, width, 2);
    Image grass(size, size, {102,0,0,0});
    GrassRandom random;
    for (unsigned i = 0; i < 6500; ++i) {
        const int x = int(random.below(size)), y = int(random.below(size));
        const double angle = random.angle(), length = random.uniform(8, 38);
        const double u = std::cos(angle), v = std::sin(angle), bladeWidth = random.uniform(1.1, 3.1);
        const unsigned ink = 62 + random.below(215 - 62 + 1);
        grassBlade(grass, x, y, u, v, length, bladeWidth, ink);
        const int xWrap = x < 40 ? x + size : x > 471 ? x - size : x;
        const int yWrap = y < 40 ? y + size : y > 471 ? y - size : y;
        if (xWrap != x) grassBlade(grass, xWrap, y, u, v, length, bladeWidth, ink);
        if (yWrap != y) {
            grassBlade(grass, x, yWrap, u, v, length, bladeWidth, ink);
            if (xWrap != x) grassBlade(grass, xWrap, yWrap, u, v, length, bladeWidth, ink);
        }
    }
    const double mean = std::accumulate(grass.pixels.begin(), grass.pixels.end(), 0.,
                                       [](double sum, Ink pixel) { return sum + pixel[0]; }) / grass.pixels.size();
    EvolutionStream weather(1967);
    std::uint64_t bytes = 0;
    for (unsigned y = 0; y < width; ++y) for (unsigned x = 0; x < width; ++x) {
        const unsigned i = y * width + x, start = 2 * (y * size + x);
        if (!(i % 8)) bytes = weather.next64();
        result.pixels[2 * i] = Byte(bytes);
        bytes >>= 8;
        const double value = .25 * (grass.pixels[start][0] + grass.pixels[start + 1][0] +
                                    grass.pixels[start + size][0] + grass.pixels[start + size + 1][0]);
        result.pixels[2 * i + 1] = Byte(std::clamp(value - mean + 128, 0., 255.));
    }
    return result;
}

Texture materialDetail()
{
    constexpr unsigned size = 256, count = size * size;
    auto result = tileTexture(size, size, 4);
    EvolutionStream random(89);
    std::vector<double> noise(count), pores(count), brush(count), twill(count);
    for (auto& value : noise) value = random.normal<double>();
    for (auto& value : pores) value = random.normal<double>();
    for (auto& value : brush) value = random.normal<double>();
    auto fleece = noise;
    blur(fleece, size, size, false);
    blur(fleece, size, size, true);
    for (unsigned i = 0; i < 3; ++i) {
        blur(pores, size, size, false);
        blur(pores, size, size, true);
    }
    for (unsigned i = 0; i < 9; ++i) blur(brush, size, size, true);
    for (unsigned y = 0; y < size; ++y) for (unsigned x = 0; x < size; ++x) {
        const unsigned i = y * size + x;
        const bool warp = ((x / 8 - y / 8) & 3) < 2;
        fleece[i] = noise[i] + 1.5 * fleece[i];
        pores[i] = std::min(std::abs(pores[i]) * 4, 1.) + .15 * noise[i];
        const double strand = std::pow(std::sin(precisePi * ((warp ? x : y) % 8) / 8), .45);
        twill[i] = strand * (warp ? 1. : .58) + .055 * noise[i];
    }
    materialChannel(result, 0, fleece);
    materialChannel(result, 1, pores);
    materialChannel(result, 2, brush);
    materialChannel(result, 3, twill);
    return result;
}

Texture tyreTread()
{
    constexpr unsigned width = 1024, height = 256;
    auto result = tileTexture(width, height, 4);
    EvolutionStream random(89);
    const auto field = [&](unsigned rows, unsigned columns) { return smoothField(random, width, height, columns, rows); };
    const auto speck = uniform(random, width, height);
    const auto fine = field(215, 19), lineWorn = field(118, 74);
    const auto roughA = field(23, 13), roughB = field(61, 58), roughC = field(92, 165);
    const auto roll = field(119, 185), heatA = field(47, 195), heatB = field(55, 77);
    std::vector<float> clumps(speck.size());
    for (std::size_t i = 0; i < speck.size(); ++i) {
        const float lines = .53f * fine[i] + .31f * lineWorn[i] + .16f * speck[i];
        const float scuffs = .42f * roughA[i] + .36f * roughB[i] + .22f * roughC[i];
        clumps[i] = std::clamp((roll[i] * .64f + speck[i] * .20f + scuffs * .16f - .66f) * 9, 0.f, 1.f);
        const float heat = .68f * heatA[i] + .24f * heatB[i] + .08f * speck[i];
        const float lip = std::clamp(1 - std::abs(heat - .735f) * 22, 0.f, 1.f);
        const float pits = .5f + .31f * lip - .5f * std::clamp((heat - .755f) * 16, 0.f, 1.f);
        result.pixels[4 * i] = scaledByte(lines);
        result.pixels[4 * i + 1] = scaledByte(scuffs);
        result.pixels[4 * i + 3] = scaledByte(pits);
    }
    for (std::size_t i = 0; i < speck.size(); ++i) {
        const auto previous = (i + speck.size() - width) % speck.size();
        result.pixels[4 * i + 2] = scaledByte(.5f + .37f * clumps[previous] - .49f * clumps[i]);
    }
    return result;
}

Texture carDeposits()
{
    constexpr unsigned size = 512;
    auto result = tileTexture(size, size, 4);
    EvolutionStream random(1989);
    const auto field = [&](unsigned rows, unsigned columns) { return smoothField(random, size, size, columns, rows); };
    const auto grain = uniform(random, size, size);
    const auto hazeA = field(8, 8), hazeB = field(32, 32);
    const auto trailsA = field(90, 7), trailsB = field(225, 26);
    const auto seed = uniform(random, size, size);
    auto large = seed;
    for (auto& value : large) value = std::clamp((value - .9982f) * 900, 0.f, 1.f);
    struct Chip { int dy, dx; float alpha; };
    constexpr Chip recipe[]{{0,1,.98f}, {0,2,.83f}, {0,3,.55f}, {0,4,.33f}, {0,5,.16f},
                            {-1,1,.91f}, {-1,2,.76f}, {-1,3,.50f}, {1,0,.66f}, {1,1,.71f}};
    for (unsigned y = 0; y < size; ++y) for (unsigned x = 0; x < size; ++x) {
        const unsigned i = y * size + x;
        const float haze = .47f * hazeA[i] + .31f * hazeB[i] + .22f * grain[i];
        const float trails = .54f * trailsA[i] + .46f * trailsB[i];
        const float grit = std::clamp((grain[i] + haze * .3f - 1.05f) * 11, 0.f, 1.f);
        float chips = std::clamp((seed[i] + .015f * trails - 1.001f) * 220, 0.f, 1.f);
        for (const auto& [dy, dx, alpha] : recipe)
            chips = std::max(chips, large[((y - dy) & (size - 1)) * size + ((x - dx) & (size - 1))] * alpha);
        result.pixels[4 * i] = scaledByte(haze);
        result.pixels[4 * i + 1] = scaledByte(trails);
        result.pixels[4 * i + 2] = scaledByte(grit);
        result.pixels[4 * i + 3] = scaledByte(chips);
    }
    return result;
}

Texture pitInk()
{
    constexpr int width = 444 * 16, height = 15 * 16, oversample = 3;
    constexpr int cols = width * oversample, rows = height * oversample, scale = 16 * oversample;
    Texture result{width, height, 1, 2, false, false, false, true, std::vector<Byte>(width * height * 2)};
    std::vector<Byte> paint(cols * rows);
    const auto stroke = [&](Byte color, int weight, std::initializer_list<CircuitPoint> vertices) {
        auto pixel = [](CircuitPoint p) {
            return Pixel{nearestInteger((p.x + 296) * scale), nearestInteger((p.y - 5) * scale)};
        };
        for (auto it = vertices.begin() + 1; it != vertices.end(); ++it)
            rasterLine(paint, cols, rows, pixel(*(it - 1)), pixel(*it), color, weight);
    };
    constexpr Byte yellow = 1, white = 2;
    stroke(yellow, 10, {{-291,5.8}, {-234,11.6}, {-201,12.9}, {30,12.9}, {115,7.4}});
    stroke(yellow, 10, {{-270,6}, {pitIn,7}, {pitOut,7}});
    stroke(yellow, 10, {{pitOut,7}, {64,6.2}, {104,6.2}, {64,10.4}, {pitOut,10.4}});
    for (int i = 64; i < 102; i += 3) {
        const double x = i, w = .105 * (104 - i);
        if (i < 82) {
            stroke(yellow, 10, {{x,6.2}, {x + 1,6.2 + w * .20}});
            stroke(yellow, 10, {{x,6.2 + w}, {x + 1,6.2 + w * .78}});
        } else stroke(yellow, 10, {{x,6.2}, {x + 2,6.2 + w * .47}, {x,6.2 + w}});
    }
    for (int i = 107; i < 141; i += 5) stroke(yellow, 10, {{double(i),6.2}, {i + 3.,6.2}});
    for (int i = -195; i < 22; i += 8)
        stroke(white, 6, {{double(i),17.4}, {double(i),13.5}, {i + 5.,13.5}, {i + 5.,17.4}});
    for (double box : pitBoxes) stroke(yellow, 10, {{box - 3,14.3}, {box - 3,16.8}, {box + 3,16.8}, {box + 3,14.3}});
    stroke(white, 10, {{0,8.1}, {0,17.8}});
    for (unsigned y = 0; y < height; ++y) for (unsigned x = 0; x < width; ++x) {
        for (unsigned channel = 0; channel < 2; ++channel) {
            unsigned value = 0;
            for (unsigned dy = 0; dy < oversample; ++dy) {
                unsigned count = 0;
                for (unsigned dx = 0; dx < oversample; ++dx) {
                    const unsigned i = (y * oversample + dy) * cols + x * oversample + dx;
                    count += paint[i] == channel + 1;
                }
                value += 255 * count / oversample;
            }
            result.pixels[2 * (y * width + x) + channel] = Byte(value / oversample);
        }
    }
    return result;
}

} // namespace df::asset_export
