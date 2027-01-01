#include "export_image.hpp"
#include "export_texture.hpp"

#include "circuit_raster.hpp"
#include "random_stream.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>

namespace df::asset_export {
namespace {
using circuit_detail::nearestInteger;
constexpr double pi = std::numbers::pi, tau = 2 * pi;

void blade(Image& layer, double x, double y, double angle, double length, double width, int tone, bool gum)
{
    const double u = std::sin(angle) * length, v = std::cos(angle) * length;
    const double s = std::cos(angle) * width, t = -std::sin(angle) * width;
    const XY root{x - .77 * u, y - .77 * v};
    const XY end = gum ? XY{x + u + s, y + v + t} : XY{x + u, y + v};
    const XY near = gum ? XY{x - .3 * u - .67 * s, y - .3 * v - .67 * t}
                        : XY{x - .3 * u - s, y - .3 * v - t};
    const XY far = gum ? XY{x + .41 * u + 1.5 * s, y + .41 * v + 1.5 * t}
                       : XY{x + .46 * u + .82 * s, y + .46 * v + .82 * t};
    const XY heel{x - .34 * u + .81 * s, y - .34 * v + .81 * t};
    const XY shoulder{x + .32 * u - .73 * s, y + .32 * v - .73 * t};
    layer.polygon(std::array{root,near,shoulder,end,far,heel}, {Byte(tone - 17),255,0,255});
    layer.polygon(std::array{root,end,far,heel}, {Byte(tone + 12),255,0,255});
}

Image leafLayer(RandomStream& rng, bool gum)
{
    constexpr std::array<double, 4> lobes[]{
        {-39,54,30,22},{29,56,30,25},{-68,86,32,25},{-14,90,37,30},{58,91,34,27},
        {-77,123,27,28},{8,128,39,30},{77,133,28,26},{-59,159,33,28},{-12,163,36,29},
        {53,165,35,26},{-43,194,27,25},{11,201,34,24},{58,195,28,21},{0,218,25,19}
    };
    const int mirror = rng.below(2) ? 1 : -1;
    const double lean = rng.uniform(-25,25);
    std::vector<std::array<double, 4>> joints;
    Image image(512,512);
    for (const auto& [offset, elevation, radius, span] : lobes) {
        double y = 2 * (elevation + rng.uniform(-9,9));
        double x = 2 * (128 + mirror * offset + lean * (elevation - 95) / 153 + rng.uniform(-10,10));
        const double rx = 2 * radius * rng.uniform(.85,1.12) * (gum ? .83 : 1.);
        const double ry = 2 * span * rng.uniform(.87,1.13) * (gum ? 1.14 : 1.);
        x = std::clamp(x,24 + rx,488 - rx);
        y = std::clamp(y,24 + ry,488 - ry);
        joints.push_back({x,y,rx,ry});
        image.lines(std::array{XY{256,45},XY{256 + .37 * (x - 256),y - 38},XY{x,y}}, {57,255,0,255}, 3, false);
    }
    for (auto joint = joints.rbegin(); joint != joints.rend(); ++joint) {
        const auto [x,y,rx,ry] = *joint;
        const double phase = rng.unit() * tau;
        const double light = (gum ? 131 : 124) + (y - 256) * .12 + rng.uniform(-27,32);
        for (int j = 0; j < 7; ++j) {
            const double direction = phase + 2.4 * j, reach = .22 + .095 * j;
            const double a = x + std::cos(direction) * rx * reach, b = y + std::sin(direction) * ry * reach;
            image.line({x,y}, {a,b}, {67,255,0,255}, 2);
            const double exposure = light + rng.uniform(-35,35);
            for (int i = 0; i < (gum ? 22 : 25); ++i) {
                const double angle = rng.unit() * tau, d = .46 * std::sqrt(rng.unit());
                const double px = a + std::cos(angle) * rx * d, py = b + std::sin(angle) * ry * d;
                const double tilt = gum ? pi + rng.uniform(-.72,.72) : pi / 2 - angle + rng.uniform(-.62,.62);
                const double leafLength = gum ? rng.uniform(11,21) : rng.uniform(8,14);
                const double leafWidth = gum ? rng.uniform(2.1,4.2) : rng.uniform(4.7,8.7);
                const int tone = int(std::clamp(exposure + .57 * (py - b) + rng.uniform(-29,33), 40., 238.));
                blade(image, px, py, tilt, leafLength, leafWidth, tone, gum);
            }
        }
    }
    return image.scaled(256,256);
}

Image grassLayer(unsigned layer)
{
    RandomStream rng(1995 + layer);
    Image image(512,512);
    constexpr std::array recipe{std::array{32,135,10}, std::array{17,85,13}, std::array{67,213,4}};
    const auto [count, spread, width] = recipe[layer - 8];
    for (int i = 0; i < count; ++i) {
        const double x = rng.uniform(-spread,spread);
        const double height = rng.uniform(218,494) - std::abs(x) * .44;
        const int reach = layer == 10 ? 65 : 230;
        const double end = std::clamp(256 + x + rng.uniform(-reach,reach), 8., 504.);
        const double radius = width * rng.uniform(.57,1.41), light = rng.uniform(.72,1.23);
        XY left{256 + x - radius,0}, right{256 + x + radius,0};
        for (unsigned step = 1; step <= 6; ++step) {
            const double t = step / 6., centre = 256 + x + (end - 256 - x) * (.27 * t + .73 * t * t);
            const double edge = radius * (1 - std::pow(t,1.8));
            const XY a{centre - edge, height * t}, b{centre + edge, height * t};
            const auto tone = std::min(250, nearestInteger((72 + 132 * t) * light));
            image.polygon(std::array{left,right,b,a}, {Byte(tone),255,0,255});
            left = a;
            right = b;
        }
    }
    return image.scaled(256,256);
}
} // namespace

Texture leaves()
{
    Texture texture{256,256,11,2,false,false,false,true,{}};
    texture.pixels.reserve(256 * 256 * 11 * 2);
    RandomStream random(1896);
    for (unsigned layer = 0; layer < 11; ++layer) {
        const auto image = layer < 8 ? leafLayer(random, layer >= 4) : grassLayer(layer);
        appendPixels(texture.pixels, image, 2);
    }
    return texture;
}
} // namespace df::asset_export
