#include "export_image.hpp"
#include "export_fonts.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <numeric>

#if defined(_WIN32)
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <wincodec.h>
#include <wrl/client.h>
#endif

namespace df::asset_export {
namespace {
bool inside(const Image& image, int x, int y)
{
    return x >= 0 && y >= 0 && x < image.width && y < image.height;
}
int below(double number) { return static_cast<int>(std::floor(number)); }
std::size_t area(int w, int h)
{
    if (w <= 0 || h <= 0 || w > 65536 || h > 16384 || std::uint64_t(w) * h > 128u * 1024 * 1024)
        throw std::runtime_error("Invalid Adelaide image dimensions.");
    return std::size_t(w) * h;
}
Rect clipped(Rect r, int w, int h)
{
    const int x = std::clamp(r.x, 0, w), y = std::clamp(r.y, 0, h);
    return {x, y, std::max(0, std::min(w, r.x + r.w) - x), std::max(0, std::min(h, r.y + r.h) - y)};
}
void mix(Ink& dst, Ink src, double alpha)
{
    for (unsigned j = 0; j < 4; ++j) dst[j] = Byte(dst[j] + (src[j] - dst[j]) * alpha);
}

std::wstring utf16(std::string_view bytes)
{
#if defined(_WIN32)
    if (bytes.empty()) return {};
    const auto size = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, bytes.data(), int(bytes.size()), nullptr, 0);
    if (!size) throw std::runtime_error("Invalid UTF-8 in Adelaide artwork.");
    std::wstring result(size, L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, bytes.data(), int(bytes.size()), result.data(), size);
    return result;
#else
    return std::wstring(bytes.begin(), bytes.end());
#endif
}
} // namespace

Image::Image(int w, int h, Ink ink) : width(w), height(h), pixels(area(w, h), ink) {}

Ink color(unsigned rgb, Byte alpha)
{
    return {Byte(rgb >> 16), Byte(rgb >> 8), Byte(rgb), alpha};
}

Ink color(const Json& data)
{
    if (data.size() != 3 && data.size() != 4) throw std::runtime_error("Invalid artwork ink.");
    return {data[0].get<Byte>(), data[1].get<Byte>(), data[2].get<Byte>(),
            data.size() == 4 ? data[3].get<Byte>() : Byte{255}};
}

Rect rectangle(const Json& data)
{
    if (data.size() != 4) throw std::runtime_error("Invalid artwork rectangle.");
    return {data[0].get<int>(), data[1].get<int>(), data[2].get<int>(), data[3].get<int>()};
}

std::vector<XY> points(const Json& data)
{
    std::vector<XY> result;
    result.reserve(data.size());
    for (const auto& p : data.as_array()) result.push_back({p[0].as_number(), p[1].as_number()});
    return result;
}

Rect Image::fill(Ink ink, Rect rect)
{
    const auto r = clipped(rect, width, height);
    for (int y = r.y; y < r.y + r.h; ++y) std::fill_n(pixels.begin() + std::ptrdiff_t(y) * width + r.x, r.w, ink);
    return r;
}

Rect Image::rectangle(Rect rect, Ink ink, int weight, int radius)
{
    if (radius == 0 && weight == 0) return fill(ink, rect);
    const auto r = clipped(rect, width, height);
    const auto hit = [](int x, int y, Rect p, int roundness) {
        if (x < p.x || x >= p.x + p.w || y < p.y || y >= p.y + p.h) return false;
        const int radius = std::clamp(roundness, 0, std::min(p.w, p.h) / 2);
        const double dx = std::max({0., p.x + radius - (x + .5), (x + .5) - (p.x + p.w - radius)});
        const double dy = std::max({0., p.y + radius - (y + .5), (y + .5) - (p.y + p.h - radius)});
        return dx * dx + dy * dy <= radius * radius;
    };
    const Rect outline{rect.x + weight, rect.y + weight, rect.w - weight * 2, rect.h - weight * 2};
    for (int y = r.y; y < r.y + r.h; ++y) for (int x = r.x; x < r.x + r.w; ++x)
        if (hit(x, y, rect, radius) && !(weight && hit(x, y, outline, radius - weight))) at(x, y) = ink;
    return r;
}

Rect Image::polygon(std::span<const XY> points, Ink ink, int weight)
{
    if (points.size() < 3) throw std::runtime_error("Invalid artwork polygon.");
    std::vector<std::array<int, 2>> path;
    path.reserve(points.size());
    int ymin = height, ymax = 0, xmin = width, xmax = 0;
    for (const auto& [x, y] : points) {
        const int px = int(x), py = int(y);
        path.push_back({px, py});
        ymin = std::min(ymin, py); ymax = std::max(ymax, py);
        xmin = std::min(xmin, px); xmax = std::max(xmax, px);
    }
    if (weight) {
        lines(points, ink, weight, true);
    } else if (ymin == ymax) {
        fill(ink, {xmin, ymin, xmax - xmin + 1, 1});
    } else {
        std::vector<int> crossings;
        crossings.reserve(path.size());
        for (int y = std::max(ymin, 0); y <= std::min(ymax, height - 1); ++y) {
            crossings.clear();
            for (std::size_t i = 0, j = path.size() - 1; i < path.size(); j = i++) {
                auto [x1, y1] = path[j];
                auto [x2, y2] = path[i];
                if (y2 < y1) { std::swap(x1, x2); std::swap(y1, y2); }
                if (y1 < y2 && y1 <= y && (y < y2 || (y == ymax && y == y2))) {
                    const double fraction = double(y - y1) / (y2 - y1);
                    crossings.push_back(int(x1 + fraction * (x2 - x1)));
                }
            }
            std::ranges::sort(crossings);
            for (std::size_t i = 1; i < crossings.size(); i += 2)
                fill(ink, {crossings[i - 1], y, crossings[i] - crossings[i - 1] + 1, 1});
        }
        for (std::size_t i = 0, j = path.size() - 1; i < path.size(); j = i++) {
            const auto [x1, y1] = path[j];
            const auto [x2, y2] = path[i];
            if (y1 == y2 && y1 != ymin && y1 != ymax) fill(ink, {std::min(x1,x2), y1, std::abs(x2 - x1) + 1, 1});
        }
    }
    return clipped({xmin, ymin, xmax - xmin + 1, ymax - ymin + 1}, width, height);
}

void Image::line(XY first, XY last, Ink ink, int weight, bool antialias)
{
    if (weight < 1) return;
    if (antialias) {
        const bool transposed = std::abs(last[0] - first[0]) < std::abs(last[1] - first[1]);
        if (transposed) { std::swap(first[0], first[1]); std::swap(last[0], last[1]); }
        if (last[0] < first[0]) std::swap(first, last);
        const double dx = last[0] - first[0];
        if (dx == 0) {
            const int x = int(first[0]), y = int(first[1]);
            if (inside(*this, x, y)) at(x, y) = ink;
            return;
        }
        for (int p = below(first[0]); p <= below(last[0]) + 1; ++p) {
            const double t = std::clamp((p - first[0]) / dx, 0., 1.);
            const double along = std::lerp(first[1], last[1], t);
            const int q = below(along);
            const double end = std::clamp(std::min(p - first[0] + 1, last[0] - p + 1), 0., 1.);
            for (int side = 0; side <= 1; ++side) {
                const int x = transposed ? q + side : p, y = transposed ? p : q + side;
                if (inside(*this, x, y)) mix(at(x, y), ink, end * (side ? along - q : 1 - (along - q)));
            }
        }
        return;
    }
    int x = int(first[0]), y = int(first[1]), x2 = int(last[0]), y2 = int(last[1]);
    const int dx = std::abs(x2 - x), dy = std::abs(y2 - y), sx = x2 > x ? 1 : -1, sy = y2 > y ? 1 : -1;
    const bool normalX = dy >= dx;
    int error = dx - dy;
    for (;;) {
        if (!normalX) {
            const int firstY = y - (weight - 1) / 2;
            for (int i = std::max(0, firstY); x >= 0 && x < width && i < std::min(height, firstY + weight); ++i)
                at(x, i) = ink;
        } else fill(ink, {x - (weight - 1) / 2, y, weight, 1});
        if (x == x2 && y == y2) break;
        const int twice = error * 2;
        if (twice > -dy) { error -= dy; x += sx; }
        if (twice < dx) { error += dx; y += sy; }
    }
}

void Image::lines(std::span<const XY> points, Ink ink, int weight, bool closed, bool antialias)
{
    for (std::size_t i = 1; i < points.size(); ++i) line(points[i - 1], points[i], ink, weight, antialias);
    if (closed && points.size() > 2) line(points.back(), points.front(), ink, weight, antialias);
}

void Image::ellipse(Rect rect, Ink ink, int weight)
{
    const auto c = clipped(rect, width, height);
    if (!c.w || !c.h) return;
    const auto x0 = rect.x + rect.w / 2., y0 = rect.y + rect.h / 2.;
    const auto a = rect.w / 2., b = rect.h / 2.;
    const auto r = a - weight, s = b - weight;
    for (int y = c.y; y < c.y + c.h; ++y) {
        const double dy = y + .5 - y0;
        const double outer = a * std::sqrt(std::max(0., 1 - dy * dy / (b * b)));
        const int lo = std::max(c.x, int(std::ceil(x0 - outer - .5)));
        const int hi = std::min(c.x + c.w - 1, below(x0 + outer - .5));
        if (weight && r > 0 && s > 0 && std::abs(dy) < s) {
            const double inner = r * std::sqrt(std::max(0., 1 - dy * dy / (s * s)));
            fill(ink, {lo, y, std::min(hi + 1, int(std::ceil(x0 - inner - .5))) - lo, 1});
            const int middle = std::max(lo, below(x0 + inner - .5) + 1);
            fill(ink, {middle, y, hi - middle + 1, 1});
        } else fill(ink, {lo, y, hi - lo + 1, 1});
    }
}

void Image::arc(Rect rect, Ink ink, double start, double end, int weight)
{
    const XY centre{rect.x + rect.w / 2., rect.y + rect.h / 2.};
    const XY radius{rect.w / 2. - weight / 2., rect.h / 2. - weight / 2.};
    std::vector<XY> path;
    const int steps = std::max(1, int(std::ceil(std::abs(end - start) * std::max(radius[0], radius[1]))));
    for (int i = 0; i <= steps; ++i) {
        const double phase = std::lerp(start, end, double(i) / steps);
        path.push_back({centre[0] + radius[0] * std::cos(phase), centre[1] - radius[1] * std::sin(phase)});
    }
    lines(path, ink, weight, false);
}

void Image::blend(const Image& source, int x, int y, bool premultiplied)
{
    const auto rect = clipped({x, y, source.width, source.height}, width, height);
    for (int j = rect.y; j < rect.y + rect.h; ++j) for (int i = rect.x; i < rect.x + rect.w; ++i) {
        const auto src = source.at(i - x, j - y);
        auto& dst = at(i, j);
        if (src[3] == 255) dst = src;
        else if (src[3]) {
            const unsigned alpha = src[3], keep = 255 - alpha;
            for (unsigned c = 0; c < 3; ++c) {
                if (premultiplied) dst[c] = Byte(std::min(255u, src[c] + dst[c] * keep / 255));
                else dst[c] = Byte((src[c] * alpha + dst[c] * keep + 127) / 255);
            }
            dst[3] = Byte(alpha + dst[3] * keep / 255);
        }
    }
}

Image Image::cut(Rect r) const
{
    if (r.x < 0 || r.y < 0 || r.w > width - r.x || r.h > height - r.y)
        throw std::runtime_error("Adelaide texture crop outside its source.");
    Image output(r.w, r.h);
    for (int y = 0; y < r.h; ++y) std::copy_n(pixels.begin() + std::ptrdiff_t(r.y + y) * width + r.x,
                                            r.w, output.pixels.begin() + std::ptrdiff_t(y) * r.w);
    return output;
}

Image Image::scaled(int columns, int rows) const
{
    if (columns == width && rows == height) return *this;
    Image horizontal(columns, height), output(columns, rows);
    const auto resample = [](int i, int sourceSize, int size, auto access) -> Ink {
        if (size == sourceSize) return access(i);
        std::array<double, 4> sums{};
        if (size > sourceSize) {
            const double pos = double(i) * (sourceSize - 1) / size;
            const int j = below(pos);
            const auto a = access(j), b = access(std::min(j + 1, sourceSize - 1));
            const unsigned weight = unsigned((pos - j) * 256);
            return {Byte((a[0] * (256 - weight) + b[0] * weight) / 256),
                    Byte((a[1] * (256 - weight) + b[1] * weight) / 256),
                    Byte((a[2] * (256 - weight) + b[2] * weight) / 256),
                    Byte((a[3] * (256 - weight) + b[3] * weight) / 256)};
        }
        const double scale = double(sourceSize) / size, start = i * scale, end = std::min(double(sourceSize), (i + 1) * scale);
        for (int j = below(start); j < int(std::ceil(end)); ++j) {
            const double weight = (std::min(end, j + 1.) - std::max(start, double(j))) / scale;
            const auto ink = access(j);
            for (unsigned c = 0; c < 4; ++c) sums[c] += ink[c] * weight;
        }
        return {Byte(sums[0] + 1e-9), Byte(sums[1] + 1e-9), Byte(sums[2] + 1e-9), Byte(sums[3] + 1e-9)};
    };
    for (int y = 0; y < height; ++y) for (int x = 0; x < columns; ++x)
        horizontal.at(x, y) = resample(x, width, columns, [&](int i) { return at(i, y); });
    for (int y = 0; y < rows; ++y) for (int x = 0; x < columns; ++x)
        output.at(x, y) = resample(y, height, rows, [&](int i) { return horizontal.at(x, i); });
    return output;
}

Texture Image::texture(unsigned channels, bool mips, bool repeat) const
{
    Texture result{unsigned(width), unsigned(height), 1, channels, false, repeat, repeat, mips, {}};
    result.pixels.reserve(pixels.size() * channels);
    appendPixels(result.pixels, *this, channels);
    return result;
}

void appendPixels(std::vector<Byte>& output, const Image& image, unsigned channels)
{
    if (channels < 1 || channels > 4) throw std::runtime_error("Invalid Adelaide texture channels.");
    for (auto ink : image.pixels) output.insert(output.end(), ink.begin(), ink.begin() + channels);
}

#if defined(_WIN32)
Image png(const std::filesystem::path& path)
{
    using Microsoft::WRL::ComPtr;
    struct Apartment {
        HRESULT status = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        ~Apartment() { if (SUCCEEDED(status)) CoUninitialize(); }
    } apartment;
    ComPtr<IWICImagingFactory> factory;
    ComPtr<IWICBitmapDecoder> decoder;
    ComPtr<IWICBitmapFrameDecode> frame;
    ComPtr<IWICFormatConverter> converter;
    const auto check = [&](HRESULT result) {
        if (FAILED(result)) throw std::runtime_error("Cannot decode Adelaide PNG " + path.string());
    };
    if (apartment.status != RPC_E_CHANGED_MODE) check(apartment.status);
    check(CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(factory.GetAddressOf())));
    check(factory->CreateDecoderFromFilename(path.c_str(), nullptr, GENERIC_READ,
                                             WICDecodeMetadataCacheOnDemand, decoder.GetAddressOf()));
    GUID container{};
    check(decoder->GetContainerFormat(&container));
    if (container != GUID_ContainerFormatPng) throw std::runtime_error("Adelaide artwork must be PNG.");
    check(decoder->GetFrame(0, frame.GetAddressOf()));
    UINT columns = 0, rows = 0;
    check(frame->GetSize(&columns, &rows));
    if (!columns || !rows || columns > 16384 || rows > 16384) throw std::runtime_error("Invalid artwork PNG dimensions.");
    Image output(int(columns), int(rows), {});
    check(factory->CreateFormatConverter(converter.GetAddressOf()));
    check(converter->Initialize(frame.Get(), GUID_WICPixelFormat32bppRGBA, WICBitmapDitherTypeNone,
                                nullptr, 0, WICBitmapPaletteTypeCustom));
    check(converter->CopyPixels(nullptr, columns * 4, UINT(output.pixels.size() * 4),
                                reinterpret_cast<Byte*>(output.pixels.data())));
    return output;
}

#else
Image png(const std::filesystem::path&) { throw std::runtime_error("Native artwork decoding requires WIC."); }
#endif

Image text(std::string_view characters, std::wstring_view family, int height, bool bold, bool italic, Ink ink, int spacing)
{
    const auto& fonts = FontSession::current();
    if (height < 1 || height > 512 || characters.size() > 4096)
        throw std::runtime_error("Invalid Adelaide label dimensions.");
    if (!spacing || characters.empty()) return fonts.glyphs(characters, family, height, bold, italic, ink);
    std::vector<Image> glyphs;
    int width = 0, rows = 0;
    while (!characters.empty()) {
        std::size_t size = 1;
        while (size < characters.size() && (Byte(characters[size]) & 0xc0) == 0x80) ++size;
        auto& glyph = glyphs.emplace_back(fonts.glyphs(characters.substr(0,size), family, height, bold, italic, ink));
        width += glyph.width + spacing;
        rows = std::max(rows, glyph.height);
        characters.remove_prefix(size);
    }
    Image result(width, rows + 3, {ink[0],ink[1],ink[2],0});
    int x = 0;
    for (const auto& glyph : glyphs) {
        for (int row = 0; row < glyph.height; ++row)
            std::copy_n(glyph.pixels.begin() + std::ptrdiff_t(row) * glyph.width, glyph.width,
                        result.pixels.begin() + std::ptrdiff_t(row) * result.width + x);
        x += glyph.width + spacing;
    }
    return result;
}

Image cropInk(const Image& surface)
{
    int left = surface.width, bottom = 0, right = 0, top = surface.height;
    for (int y = 0; y < surface.height; ++y) for (int x = 0; x < surface.width; ++x) {
        if (!surface.at(x, y)[3]) continue;
        left = std::min(left, x); right = std::max(right, x + 1);
        top = std::min(top, y); bottom = std::max(bottom, y + 1);
    }
    if (left >= right || top >= bottom) return Image(1, 1);
    return surface.cut({left, top, right - left, bottom - top});
}

void fittedText(Image& target, std::string_view label, Rect area, std::wstring_view family,
                int height, bool bold, bool italic, Ink ink)
{
    if (area.w <= 0 || area.h <= 0) return;
    const auto stamp = cropInk(text(label, family, height, bold, italic, ink));
    target.blend(stamp.scaled(area.w, area.h), area.x, area.y);
}

void drawPaths(Image& image, const Json& commands, const std::filesystem::path& artwork)
{
    for (const auto& op : commands.as_array()) {
        const auto& verb = op[0].as_string();
        if (verb == "image") {
            const auto filename = std::filesystem::path(utf16(op[1].as_string()));
            if (filename != filename.filename()) throw std::runtime_error("Invalid original artwork path.");
            const auto box = rectangle(op[2]);
            image.blend(png(artwork / filename).scaled(box.w, box.h), box.x, box.y);
            continue;
        }
        if (verb == "polariser") {
            const auto box = clipped(rectangle(op[1]), image.width, image.height);
            for (int y = 0; y < box.h; ++y) for (int x = 0; x < box.w; ++x) {
                const double edge = 2. * x / box.w - 1;
                const double light = 1.01 - .07 * y / box.h - .035 * edge * edge - .065 * std::exp(-y / 5.);
                auto& pixel = image.at(x + box.x, y + box.y);
                for (unsigned c = 0; c < 3; ++c) pixel[c] = Byte(std::clamp(pixel[c] * light, 0., 255.));
            }
            continue;
        }
        const auto ink = color(op[1]);
        if (verb == "fill") image.fill(ink, op[2].is_null() ? Rect{0, 0, image.width, image.height} : rectangle(op[2]));
        else if (verb == "rect") image.rectangle(rectangle(op[2]), ink, op[3].get<int>(), op[4].get<int>());
        else if (verb == "ellipse") image.ellipse(rectangle(op[2]), ink, op[3].get<int>());
        else if (verb == "arc") image.arc(rectangle(op[2]), ink, op[3].as_number(), op[4].as_number(), op[5].get<int>());
        else if (verb == "circle") {
            const int x = op[2][0].get<int>(), y = op[2][1].get<int>(), r = op[3].get<int>();
            image.ellipse({x - r, y - r, 2 * r, 2 * r}, ink, op[4].get<int>());
        } else if (verb == "polygon") image.polygon(points(op[2]), ink, op[3].get<int>());
        else if (verb == "lines" || verb == "aalines")
            image.lines(points(op[2]), ink, op[3].get<int>(), op[4].get<bool>(), verb == "aalines");
        else if (verb == "fitted_text")
            fittedText(image, op[2].as_string(), rectangle(op[3]), utf16(op[4].as_string()),
                       op[7].get<int>(), op[5].get<bool>(), op[6].get<bool>(), ink);
        else if (verb == "text") {
            const auto& face = op[5].as_string();
            const std::wstring_view family = face == "code" ? L"Consolas" : face == "title" ? L"Impact" : L"Segoe UI";
            const auto& options = op[7];
            auto glyph = cropInk(text(op[2].as_string(), family, op[4].get<int>(), face != "title", false, ink,
                                     options.value("spacing", 0)));
            const int maxWidth = options.value("max_w", glyph.width);
            if (maxWidth > 0 && maxWidth < glyph.width) glyph = glyph.scaled(maxWidth, glyph.height);
            int x = op[3][0].get<int>();
            const int y = op[3][1].get<int>() - glyph.height / 2;
            if (op[6].as_string() == "center") x -= glyph.width / 2;
            else if (op[6].as_string() == "right") x -= glyph.width;
            image.blend(glyph, x, y);
        } else throw std::runtime_error("Invalid authored drawing command " + verb);
    }
}

} // namespace df::asset_export
