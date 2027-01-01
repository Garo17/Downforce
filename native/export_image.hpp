#pragma once

#include "export.hpp"
#include "json.hpp"

namespace df::asset_export {

using Ink = std::array<Byte, 4>;
using XY = std::array<double, 2>;

struct Rect { int x, y, w, h; };
struct Image {
    int width, height;
    std::vector<Ink> pixels;

    Image(int width, int height, Ink fill = {});
    Ink& at(int x, int y) { return pixels[std::size_t(y) * width + x]; }
    const Ink& at(int x, int y) const { return pixels[std::size_t(y) * width + x]; }
    Rect fill(Ink ink, Rect area);
    Rect rectangle(Rect rect, Ink ink, int width, int radius = 0);
    Rect polygon(std::span<const XY> points, Ink ink, int width = 0);
    void line(XY first, XY last, Ink ink, int width, bool antialias = false);
    void lines(std::span<const XY> points, Ink ink, int width, bool closed, bool antialias = false);
    void ellipse(Rect rect, Ink ink, int width = 0);
    void arc(Rect rect, Ink ink, double start, double end, int width);
    void blend(const Image& source, int x, int y, bool premultiplied = false);
    Image cut(Rect area) const;
    Image scaled(int columns, int rows) const;
    Texture texture(unsigned channels, bool mips = true, bool repeat = false) const;
};

Ink color(unsigned rgb, Byte alpha = 255);
Ink color(const Json& data);
Rect rectangle(const Json& data);
std::vector<XY> points(const Json& data);
Image png(const std::filesystem::path& path);
Image text(std::string_view characters, std::wstring_view family, int height, bool bold, bool italic,
           Ink ink = {255,255,255,255}, int spacing = 0);
Image cropInk(const Image& source);
void fittedText(Image& target, std::string_view label, Rect area, std::wstring_view family,
                int height, bool bold, bool italic, Ink ink);
void drawPaths(Image& image, const Json& commands, const std::filesystem::path& artwork = {});
void appendPixels(std::vector<Byte>& output, const Image& image, unsigned channels);

} // namespace df::asset_export
