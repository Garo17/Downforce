#include "export_print.hpp"

#include "circuit_raster.hpp"
#include "export_course.hpp"
#include "export_image.hpp"
#include "research_rng.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>

namespace df::asset_export {
namespace {
using circuit_detail::nearestInteger;
constexpr int boardW = 1024, boardH = 256;
constexpr int faceW = 348, faceH = 184, legendsH = 228;
constexpr auto transparent = Ink{};
constexpr auto black = Ink{0,0,0,255}, white = Ink{255,255,255,255};

void copyLayer(Image& dst, const Image& src, int left, int top)
{
    if (left < 0 || left + src.width > dst.width || top < 0 || top + src.height > dst.height)
        throw std::runtime_error("Adelaide artwork layer does not fit.");
    for (int y = 0; y < src.height; ++y) std::copy_n(src.pixels.begin() + std::ptrdiff_t(y) * src.width, src.width,
        dst.pixels.begin() + std::ptrdiff_t(y + top) * dst.width + left);
}

Image banner(const std::filesystem::path& path, bool mirror = false)
{
    auto image = png(path);
    if (mirror) for (int y = 0; y < image.height; ++y)
        std::reverse(image.pixels.begin() + std::ptrdiff_t(y) * image.width,
                     image.pixels.begin() + std::ptrdiff_t(y + 1) * image.width);
    return image;
}

Image cardSheet(int layer)
{
    constexpr std::string_view labels[] = {"0123456789ML-^vP", "0123456789LAPS  "};
    constexpr Ink yellow{255,223,24,255}, paper{255,253,227,255}, dark{13,17,20,255};
    Image sheet(boardW, boardH, dark);
    for (int i = 0; i < int(labels[layer].size()); ++i) {
        const char glyph = labels[layer][i];
        const bool plate = layer && glyph >= '0' && glyph <= '9';
        const int x = 128 * (i % 8), y = 128 * (i / 8);
        if (plate) sheet.fill(yellow, {x,y,128,128});
        if (glyph == ' ') continue;
        if (glyph == '^' || glyph == 'v') {
            std::array<XY, 7> arrow{{{64,10},{116,61},{81,61},{81,116},{47,116},{47,61},{12,61}}};
            for (auto& [u,v] : arrow) {
                u += x;
                v = y + (glyph == 'v' ? 128 - v : v);
            }
            sheet.polygon(arrow, glyph == '^' ? yellow : Ink{100,248,195,255});
        } else {
            const int w = glyph == '1' ? 78 : 105, h = glyph == '-' ? 20 : 108;
            fittedText(sheet, std::string_view(&glyph, 1), {x + (128 - w) / 2,y + (128 - h) / 2,w,h},
                       L"Impact", 160, false, false, plate ? dark : layer ? yellow : paper);
        }
    }
    return sheet;
}

Image mirrorWall(const Json& data)
{
    const auto paper = color(data.at("paper")), ink = color(data.at("ink"));
    Image lettering(boardW, boardH, paper), wall(boardW, boardH, paper);
    fittedText(lettering, data.at("mirror_text").as_string(), {32,38,boardW - 64,boardH - 76},
               L"Impact", 128, false, false, ink);
    const bool right = data.at("right").get<bool>();
    for (int x = 0; x < boardW; ++x) {
        const double t = double(right ? x : boardW - 1 - x) / (boardW - 1);
        const double scale = (7 + 16 * t) / 23;
        const int u = nearestInteger((boardW - 1) * t / scale);
        const int height = nearestInteger(boardH * scale);
        const auto column = lettering.cut({right ? boardW - 1 - u : u,0,1,boardH}).scaled(1,height);
        copyLayer(wall, column, x, nearestInteger(.68 * (boardH - height)));
    }
    return wall;
}

void unionFlag(Image& image, int ox, int oy, int h)
{
    constexpr unsigned blue = 0x012169, red = 0xC8102E;
    image.fill(color(blue), {ox,oy,2 * h,h});
    struct Stripe { Ink ink; double from, to, offset; };
    const Stripe diagonals[]{{white,0,2,std::sqrt(5.) / 20}, {color(red),0,1,std::sqrt(5.) / 30},
                            {color(red),1,2,-std::sqrt(5.) / 30}};
    for (const auto& [ink, start, end, offset] : diagonals) for (double slope : {-.5, .5}) {
        const double low = ink == white ? -offset : 0;
        std::array<XY, 4> line{{{start,low},{end,low},{end,offset},{start,offset}}};
        for (auto& [x,y] : line) {
            y = oy + h * (.5 + slope * (x - 1) + y);
            x = ox + h * x;
        }
        image.polygon(line, ink);
    }
    for (const auto& [ink, ratio] : {std::pair{white, 1 / 3.}, std::pair{color(red), 1 / 5.}}) {
        const double size = h * ratio;
        image.fill(ink, {ox, oy + int((h - size) / 2), 2 * h, int(size)});
        image.fill(ink, {ox + int(h - size / 2), oy, int(size), h});
    }
}

void australia(Image& image, int h)
{
    image.fill(color(0x012169), {0,0,2 * h,h});
    auto canton = Image(h, h / 2);
    unionFlag(canton, 0, 0, h / 2);
    copyLayer(image, canton, 0, 0);
    struct Star { double x,y,r; int points; };
    constexpr Star stars[]{{.5,.75,.15,7},{1.5,5 / 6.,1 / 14.,7},{1.25,7 / 16.,1 / 14.,7},
        {1.5,1 / 6.,1 / 14.,7},{1.5 + 2 / 9.,7 / 16. - 1 / 15.,1 / 14.,7},{1.6,13 / 24.,1 / 24.,5}};
    for (const auto& [x,y,r,n] : stars) {
        std::vector<XY> star;
        for (int i = 0; i < 2 * n; ++i) {
            const double angle = i * std::numbers::pi / n, radius = i % 2 ? r * 4 / 9 : r;
            star.push_back({h * (x + radius * std::sin(angle)), h * (y - radius * std::cos(angle))});
        }
        image.polygon(star, white);
    }
}

void canada(Image& image, int h)
{
    const auto red = color(0xE21B22);
    image.fill(red, {0,0,2 * h,h});
    image.fill(white, {h / 2,0,h,h});
    constexpr std::array<XY, 13> half{{{0,1},{2,5},{4,4},{3,10},{6,7},{6.5,8.5},{10,8},{9,11},
        {10.5,11.5},{5,16},{5.5,18},{.4,17.2},{.5,23}}};
    std::vector<XY> full;
    for (auto [x,y] : half) full.push_back({(1 + x / 24) * h, y * h / 24});
    for (auto i = half.rbegin(); i != half.rend(); ++i) full.push_back({(1 - (*i)[0] / 24) * h, (*i)[1] * h / 24});
    image.polygon(full, red);
}

std::array<unsigned, 7> stencil(char g)
{
    switch (g) {
    case 'O': return {14,17,17,17,17,17,14};
    case 'R': return {30,17,17,30,20,18,17};
    case 'D': return {30,17,17,17,17,17,30};
    case 'E': return {31,16,16,30,16,16,31};
    case 'M': return {17,27,21,21,17,17,17};
    case 'P': return {30,17,17,30,16,16,16};
    case 'G': return {14,17,16,23,17,17,14};
    case 'S': return {15,16,16,14,1,1,30};
    default: return {};
    }
}

void brazil(Image& image, int h)
{
    constexpr unsigned green = 0x009C3B;
    const double unit = h / 14.;
    image.fill(color(green), {0,0,image.width,h});
    const std::array<XY, 4> diamond{{{1.7 * unit,7 * unit},{10 * unit,1.7 * unit},
                                   {18.3 * unit,7 * unit},{10 * unit,12.3 * unit}}};
    image.polygon(diamond, color(0xFFDF00));
    const int cx = int(10 * unit), cy = int(7 * unit), r = int(3.5 * unit);
    image.ellipse({cx - r,cy - r,2 * r,2 * r}, color(0x002776));
    std::vector<XY> sash;
    for (const auto& [radius, direction] : {std::pair{8.5, 1}, std::pair{8., -1}}) for (int j = -24; j <= 24; ++j) {
        const double x = j * direction / 7., y = 7 - std::sqrt(radius * radius - (x + 2) * (x + 2));
        if (x * x + y * y <= 3.5 * 3.5) sash.push_back({(10 + x) * unit, (7 + y) * unit});
    }
    image.polygon(sash, white);
    constexpr std::string_view motto = "ORDEM E PROGRESSO";
    for (unsigned i = 0; i < motto.size(); ++i) {
        const auto code = stencil(motto[i]);
        for (int y = 0; y < 7; ++y) for (int x = 0; x < 5; ++x) {
            if (!(code[y] & (16u >> x))) continue;
            const double radius = 8.25 + (3 - y) * .047;
            const double angle = .235 + (6 * int(i) + x - 50) * .0072;
            const int a = nearestInteger(unit * (8 + radius * std::sin(angle)));
            const int b = nearestInteger(unit * (14 - radius * std::cos(angle)));
            image.fill(color(green), {a - 1,b - 1,2,2});
        }
    }
    constexpr XY stars[]{{11.1,5.7},{7.1,6.5},{7.4,7.6},{7.9,7.4},{8.4,7.9},{8.6,8.8},{7.9,8.3},{8.2,8.6},
        {9,7.1},{9.2,9.3},{10,7.3},{9.5,7.9},{10.4,7.9},{9.8,8.2},{10,8.6},{10,9.8},{11.1,7.3},{11.3,8.8},
        {11.8,8.5},{12.2,8.7},{12.8,8.2},{11.6,9.3},{12.5,8.5},{11.4,8.2},{10.9,9},{12.2,9.1},{10.8,8.6}};
    for (auto [x,y] : stars) {
        const int a = int(x * unit), b = int(y * unit), radius = int(.105 * unit);
        image.ellipse({a - radius,b - radius,2 * radius,2 * radius}, white);
    }
}

Image nationalFlag(unsigned flag)
{
    constexpr int h = 512;
    constexpr double aspects[]{2, 2, 10 / 7., 1.5, 1.5, 1.5, 5 / 3., 18 / 11., 1.5, 1.5, 15 / 13., 2};
    const int w = nearestInteger(h * aspects[flag]);
    Image source(w,h,white);
    switch (flag) {
    case 0: australia(source,h); break;
    case 1: unionFlag(source,0,0,h); break;
    case 2: brazil(source,h); break;
    case 3: {
        const int r = int(h * .3);
        source.ellipse({w / 2 - r,h / 2 - r,2 * r,2 * r}, color(0xBC002D));
        break;
    }
    case 7:
        source.fill(color(0x003580), {w * 5 / 18,0,w * 3 / 18,h});
        source.fill(color(0x003580), {0,h * 4 / 11,w,h * 3 / 11});
        break;
    case 11: canada(source,h); break;
    default: {
        constexpr unsigned stripes[][3]{{0x009246,0xFFFFFF,0xCE2B37},{0x002F6C,0xFFFFFF,0xEF3340},
            {0x080808,0xDD0000,0xFFCC00},{0,0,0},{0xED2939,0xFFFFFF,0xED2939},
            {0xAE1C28,0xFFFFFF,0x21468B},{0x080808,0xFDDA24,0xEF3340}};
        for (int i = 0; i < 3; ++i) {
            const bool horizontal = flag == 6 || flag == 8 || flag == 9;
            source.fill(color(stripes[flag - 4][i]), {horizontal ? 0 : w * i / 3,horizontal ? h * i / 3 : 0,w,h});
        }
        break;
    }
    }
    return source.scaled(256,128);
}
} // namespace

Texture posters(const std::filesystem::path& source, const std::filesystem::path& art)
{
    const auto recipe = read_json(art / "posters.json");
    if (recipe.size() == 0 || recipe.size() >= 256) throw std::runtime_error("Invalid Adelaide poster count.");
    const auto originals = source / "downforce" / "data" / "adelaide_ads";
    Texture texture{boardW, boardH, unsigned(recipe.size() + 1), 3, false, false, false, true, {}};
    texture.pixels.reserve(std::size_t(boardW) * boardH * texture.layers * 3);
    for (const auto& sheet : recipe.as_array()) {
        if (const auto* name = sheet.find("png")) {
            const auto& text = name->as_string();
            const auto filename = std::filesystem::path(std::u8string(text.begin(), text.end()));
            if (filename.filename() != filename || filename.extension() != ".png")
                throw std::runtime_error("Invalid poster original.");
            appendPixels(texture.pixels, banner(originals / filename, sheet.value("mirror", false)).scaled(boardW,boardH), 3);
        } else if (const auto* card = sheet.find("card_sheet")) {
            const unsigned i = card->get<unsigned>();
            if (i > 1) throw std::runtime_error("Invalid poster card sheet.");
            appendPixels(texture.pixels, cardSheet(int(i)), 3);
        } else if (sheet.contains("mirror_text")) {
            appendPixels(texture.pixels, mirrorWall(sheet), 3);
        } else {
            Image image(boardW, boardH, black);
            drawPaths(image, sheet.at("paths"), originals);
            appendPixels(texture.pixels, image, 3);
        }
    }
    const auto logo = png(source / "assets" / "garosoft.png");
    constexpr int margin = 24;
    const double scale = std::min(double(boardW - 2 * margin) / logo.width, double(boardH - 2 * margin) / logo.height);
    const int width = std::max(1, nearestInteger(logo.width * scale));
    const int height = std::max(1, nearestInteger(logo.height * scale));
    Image panel(boardW, boardH, white);
    panel.blend(logo.scaled(width, height), (boardW - width) / 2, (boardH - height) / 2);
    appendPixels(texture.pixels, panel, 3);
    return texture;
}

Texture fanFlags(const std::filesystem::path& source)
{
    Texture result{256,128,15,3,false,false,false,true,{}};
    result.pixels.reserve(256 * 128 * 15 * 3);
    for (unsigned flag = 0; flag < 12; ++flag) appendPixels(result.pixels, nationalFlag(flag), 3);
    for (auto name : {"champagne-cat.png", "chad.png", "sigma-victory.png"})
        appendPixels(result.pixels, png(source / "downforce" / "data" / "spectator_flags" / name).scaled(256,128), 3);
    return result;
}

void writeFonts(Writer& pack)
{
    constexpr std::array<std::wstring_view, 3> family{L"Consolas", L"Impact", L"Segoe UI"};
    for (unsigned face = 0; face < family.size(); ++face) {
        constexpr int cell = 80, columns = 16, rows = 6;
        const int height = text("H", family[face], 52, face != 1, false).height;
        if (height >= cell || height == 0) throw std::runtime_error("Adelaide font outside atlas cell.");
        pack.count(height);
        std::vector<Byte> atlas(columns * rows * cell * cell);
        for (int i = 0; i < 96; ++i) {
            const char ch = char(32 + i);
            const auto glyph = text(std::string_view(&ch, 1), family[face], 52, face != 1, false);
            if (glyph.width > 70 || glyph.height > 70) throw std::runtime_error("Adelaide glyph outside atlas cell.");
            pack.count(glyph.width);
            const int x = i % columns * cell + 5, y = i / columns * cell + 5;
            for (int j = 0; j < glyph.height; ++j) for (int k = 0; k < glyph.width; ++k)
                atlas[(y + j) * columns * cell + x + k] = glyph.at(k,j)[3];
        }
        pack.blob(std::span<const Byte>(atlas));
    }
}

namespace {
Image enamel(const Json& plate)
{
    Image image(faceW, faceH, transparent), shadow(faceW, faceH, transparent);
    const auto outline = points(plate.at("outline"));
    image.polygon(outline, color(plate.at("body")));
    research::EvolutionStream grain(1989);
    const double crown = plate.at("crown").as_number();
    for (int x = 0; x < faceW; ++x) for (int y = 0; y < faceH; ++y) {
        const double light = .72 + .35 * std::clamp((y - crown + 11) / 24, 0., 1.) - .16 * y / faceH;
        const double noise = grain.normal(0,3);
        auto& pixel = image.at(x, y);
        for (unsigned c = 0; c < 3; ++c) pixel[c] = Byte(std::clamp(pixel[c] * light + noise, 0., 255.));
    }
    for (auto x : plate.at("screws").as_array())
        shadow.ellipse({x[0].get<int>() - 8,x[1].get<int>() - 6,16,16}, {0,0,0,88});
    for (auto x : plate.at("lamps").as_array())
        shadow.ellipse({x[0].get<int>() - 12,x[1].get<int>() - 9,24,24}, {0,0,0,100});
    for (auto x : plate.at("windows").as_array()) {
        auto box = rectangle(x[0]);
        box = {box.x - 9, box.y - 5, box.w + 18, box.h + 18};
        shadow.rectangle(box, {0,0,0,120}, 0, x[1].get<bool>() ? box.w / 2 : 10);
    }
    image.blend(shadow, 0, 0);
    image.polygon(outline, {13,15,17,255}, 2);
    drawPaths(image, plate.at("paths"));
    return image;
}

Image legends()
{
    Image sheet(faceW, legendsH, black);
    const auto stamp = [&](std::string_view label, int x, int y, int height, int spacing, int maximum = 256) {
        auto glyph = cropInk(text(label, L"Consolas", height, true, false, {229,229,216,255}, spacing));
        if (glyph.width > maximum) glyph = glyph.scaled(maximum, glyph.height);
        sheet.blend(glyph, x - glyph.width / 2, y - glyph.height / 2);
    };
    stamp("WREN",54,18,32,2);
    stamp("DF 89",166,18,32,2);
    const std::array lamps{"OIL","SHIFT","TEMP"};
    for (int i = 0; i < int(lamps.size()); ++i) stamp(lamps[i], i * 54 + 27, 194, 16, 1);
    // Shared switch positions along the lower face of the console.
    const std::array switches{"FIRE", "PUMP", "IGN", "MAIN", "RADIO", "DRINKS", "REV"};
    for (int i = 0; i < int(switches.size()); ++i) stamp(switches[i], i * 48 + 24, 218, 16, 1, 46);
    return sheet;
}

Image electrodes(unsigned digit, int w, int h, Ink ink, bool emissive)
{
    constexpr std::string_view segments[]{"abcdef","bc","abdeg","abcdg","bcfg",
        "acdfg","acdefg","abc","abcdefg","abcdfg",""};
    constexpr XY anchors[]{{5,5},{43,5},{43,45},{5,85},{5,45},{5,5},{5,45}};
    Image tile(56,90);
    for (unsigned i = 0; i < 7; ++i) {
        const auto [x,y] = anchors[i];
        const char id = char('a' + i);
        const bool vertical = i == 1 || i == 2 || i == 4 || i == 5;
        const int half = emissive ? 5 : 4, length = vertical ? 40 : 38;
        std::array<XY, 6> path{{{2,0},{6,double(-half)},{length - 6.,double(-half)},
                                {length - 2.,0},{length - 6.,double(half)},{6,double(half)}}};
        for (auto& [u,v] : path) {
            if (vertical) std::swap(u,v);
            u += x + nearestInteger((90 - y - v) * .07);
            v += y;
        }
        Ink draw = ink;
        if (segments[digit].find(id) == std::string_view::npos) draw[3] = emissive ? 23 : 17;
        for (unsigned c = 0; c < 3; ++c) draw[c] = Byte((unsigned(draw[c]) * draw[3] + 127) / 255);
        tile.polygon(path, draw);
    }
    return tile.scaled(w,h);
}

using ArmPoint = std::array<double, 3>;
double dot(ArmPoint a, ArmPoint b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
ArmPoint operator+(ArmPoint a, ArmPoint b) { return {a[0] + b[0],a[1] + b[1],a[2] + b[2]}; }
ArmPoint operator-(ArmPoint a, ArmPoint b) { return {a[0] - b[0],a[1] - b[1],a[2] - b[2]}; }
ArmPoint operator*(ArmPoint a, double s) { return {a[0] * s,a[1] * s,a[2] * s}; }
ArmPoint unit(ArmPoint p) { return p * (1 / std::sqrt(dot(p, p))); }
ArmPoint cross(ArmPoint a, ArmPoint b) {
    return {a[1] * b[2] - a[2] * b[1],a[2] * b[0] - a[0] * b[2],a[0] * b[1] - a[1] * b[0]};
}

ArmPoint elbow(ArmPoint shoulder, ArmPoint wrist, int side)
{
    constexpr double arm = .19, forearm = .20;
    const ArmPoint delta = wrist - shoulder, pole{0,side * .10,-1};
    const double distance2 = dot(delta, delta);
    if (distance2 >= (arm + forearm) * (arm + forearm)) return shoulder + delta * (arm / (arm + forearm));
    if (distance2 < 1e-12) return shoulder + unit(pole) * arm;
    if (distance2 <= (forearm - arm) * (forearm - arm)) return shoulder - unit(delta) * arm;
    const double t = (distance2 + arm * arm - forearm * forearm) / (2 * distance2);
    auto bend = pole - delta * (dot(pole, delta) / distance2);
    if (dot(bend, bend) < 1e-16) bend = {delta[1],-delta[0],0};
    const double lift = std::sqrt(std::max(0., arm * arm - t * t * distance2));
    return shoulder + delta * t + unit(bend) * lift;
}

Transform cockpitColumn()
{
    const float s = float(std::sin(.25)), c = float(std::cos(.25));
    return {c,0,s,.385f,0,1,0,0,-s,0,c,.614f,0,0,0,1};
}

std::array<Transform, 4> grip(double steering, const Transform& column)
{
    // All thirteen steering wheels have a circular upper rim at the hand
    // positions. The profiles vary only below these fixed grip points.
    constexpr float radius = .125f;
    constexpr std::array<double, 4> wristOffset{-.065,.018,-.022,1};
    std::array<Transform, 4> result{};
    for (int side : {-1, 1}) {
        const auto i = side == -1 ? 0 : 2;
        const double roll = side * (14 * std::numbers::pi / 180) - steering;
        const float c = float(std::cos(roll)), s = float(std::sin(roll));
        auto& hand = result[i];
        hand = column;
        for (unsigned axis = 0; axis < 3; ++axis) {
            const auto row = axis * 4;
            const float y = column[row + 1] * c + column[row + 2] * s;
            hand[row + 2] = column[row + 2] * c - column[row + 1] * s;
            hand[row + 3] += side * radius * y;
            hand[row + 1] = side * y;
        }
        ArmPoint wrist{};
        for (unsigned axis = 0; axis < 3; ++axis)
            for (unsigned j = 0; j < 4; ++j) wrist[axis] += hand[axis * 4 + j] * wristOffset[j];
        const double bend = std::clamp(-side * wrist[1] / radius, 0., 1.);
        const ArmPoint shoulder{.044 + .032 * bend * bend * (3 - 2 * bend), side * .125, .584};
        const auto forward = unit(wrist - elbow(shoulder, wrist, side));
        const auto out = unit({-forward[1],forward[0],0});
        const auto up = cross(forward, out);
        auto& sleeve = result[i + 1];
        sleeve[15] = 1;
        for (unsigned axis = 0; axis < 3; ++axis) {
            sleeve[axis * 4] = float(forward[axis]);
            sleeve[axis * 4 + 1] = float(side * out[axis]);
            sleeve[axis * 4 + 2] = float(up[axis]);
            sleeve[axis * 4 + 3] = float(wrist[axis]);
        }
    }
    return result;
}

void writeRect(Writer& pack, Rect rect)
{
    for (auto value : {rect.x,rect.y,rect.w,rect.h}) {
        if (value < 0) throw std::runtime_error("Invalid Adelaide faceplate rectangle.");
        pack.count(static_cast<unsigned>(value));
    }
}

void writeImage(Writer& pack, const Image& tile)
{
    std::vector<Byte> rgb;
    rgb.reserve(tile.pixels.size() * 3);
    appendPixels(rgb, tile, 3);
    pack.array(std::span<const Byte>(rgb));
}
} // namespace

void writeCockpit(Writer& pack, const ModelSource& models, const std::filesystem::path& art)
{
    for (const auto shader : dashboardShaders()) pack.text(shader);
    for (auto part : {"glove","sleeve","lever","needle"}) pack.mesh(models.model(models.at(part).scalar<std::uint32_t>()));
    constexpr Transform lever{1,0,0,.387f,0,1,0,.213f,0,0,1,.613f,0,0,0,1};
    const auto column = cockpitColumn();
    pack.value(lever);
    pack.value(column);
    std::array<std::array<Transform, 4>, 65> arms;
    for (unsigned i = 0; i < arms.size(); ++i) arms[i] = grip(-2.75 + i * (5.5 / 64), column);
    const auto panels = read_json(art / "instruments.json");
    if (panels.size() != 13) throw std::runtime_error("Native cockpit requires the original thirteen panel layouts.");
    const auto shared = legends();
    for (unsigned team = 0; team < panels.size(); ++team) {
        const auto& descriptor = panels[team];
        const auto key = "panel" + std::to_string(team) + "_";
        for (auto part : models.at(key + "meshes").values<std::uint32_t>({3})) pack.mesh(models.model(part));
        for (const auto& [name, size] : {std::pair{"needle",3}, {"apertures",12}, {"emissive",3}}) {
            const auto values = models.at(key + name).values<float>();
            if (values.size() != std::size_t(size)) throw std::runtime_error("Invalid cockpit release pose.");
            pack.array(std::span(values));
        }
        pack.value(arms);
        const auto panel = enamel(descriptor);
        Image map(faceW,legendsH + faceH,black);
        copyLayer(map, shared, 0, 0);
        copyLayer(map, panel, 0, legendsH);
        pack.texture(map.texture(3, false, true));
        const auto& digits = descriptor.at("digits").as_array();
        pack.count(digits.size());
        for (const auto& digit : digits) {
            const auto box = rectangle(digit[2]);
            pack.count(digit[0].get<unsigned>());
            pack.count(digit[1].get<unsigned>());
            writeRect(pack, box);
            auto base = panel.cut(box);
            for (unsigned value = 0; value <= 10; ++value) {
                auto composed = base;
                composed.blend(electrodes(value, box.w, box.h, color(digit[3]), digit[4].get<bool>()), 0, 0, true);
                writeImage(pack, composed);
            }
        }
        const auto& bars = descriptor.at("bars").as_array();
        pack.count(descriptor.at("arc").get<bool>());
        pack.count(bars.size());
        for (const auto& bar : bars) {
            auto lit = panel;
            const auto box = lit.polygon(points(bar[1]), color(bar[0]));
            writeRect(pack, box);
            writeImage(pack, panel.cut(box));
            writeImage(pack, lit.cut(box));
        }
    }
}
} // namespace df::asset_export
