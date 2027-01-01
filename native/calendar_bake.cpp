#include "calendar_bake.hpp"

#include <stdexcept>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <wincodec.h>
#include <wrl/client.h>

#include "calendar_bake_layouts.hpp"
#include "circuit_raster.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <format>
#include <numbers>
#include <span>
#include <string>
#include <system_error>
#include <utility>
#include <vector>
#endif

namespace df::calendar {

#ifdef _WIN32
namespace {

namespace fs = std::filesystem;
using Microsoft::WRL::ComPtr;
using circuit_detail::nearestInteger;
using detail::Layout;
using detail::Pixel;

using Bgr = std::array<std::uint8_t, 3>;
using Rgba = std::array<std::uint8_t, 4>;
static_assert(sizeof(Bgr) == 3 && sizeof(Rgba) == 4);

constexpr Bgr grass{70, 148, 89};
constexpr Bgr black{0, 0, 0};
constexpr Bgr white{255, 255, 255};

void require(HRESULT result, const char* operation)
{
    if (FAILED(result)) throw std::system_error(static_cast<int>(result), std::system_category(), operation);
}

class Apartment {
public:
    Apartment() : result_(CoInitializeEx(nullptr, COINIT_MULTITHREADED))
    {
        if (result_ != RPC_E_CHANGED_MODE) require(result_, "Cannot initialize Windows Imaging Component");
    }
    ~Apartment() { if (SUCCEEDED(result_)) CoUninitialize(); }
    Apartment(const Apartment&) = delete;
    Apartment& operator=(const Apartment&) = delete;

private:
    HRESULT result_;
};

ComPtr<IWICImagingFactory> imagingFactory()
{
    ComPtr<IWICImagingFactory> factory;
    require(CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER,
                             IID_PPV_ARGS(factory.GetAddressOf())), "Cannot open Windows Imaging Component");
    return factory;
}

std::string pathText(const fs::path& path)
{
    const auto text = path.u8string();
    return std::string(reinterpret_cast<const char*>(text.data()), text.size());
}

struct Image {
    int width, height;
    std::vector<Bgr> pixels;

    Image(const Layout& layout, Bgr background)
        : width(layout.width), height(layout.height),
          pixels(static_cast<std::size_t>(width) * height, background) {}

    void drawSpan(int x, int end, int y, Bgr colour)
    {
        if (y < 0 || y >= height || end <= 0 || x >= width) return;
        const auto row = pixels.begin() + static_cast<std::ptrdiff_t>(y) * width;
        std::fill(row + std::max(x, 0), row + std::min(end, width), colour);
    }
};

double splineCoordinate(int a, int b, int c, int d, double u, double square, double cube)
{
    return (2 * b + (c - a) * u + (2 * a - 5 * b + 4 * c - d) * square
            + (-a + 3 * b - 3 * c + d) * cube) / 2.0;
}

std::vector<Pixel> spline(std::span<const Pixel> knots)
{
    std::vector<Pixel> points;
    const auto size = knots.size();
    for (std::size_t i = 0; i < size; ++i) {
        const auto a = knots[(i + size - 1) % size], b = knots[i];
        const auto c = knots[(i + 1) % size], d = knots[(i + 2) % size];
        const int count = static_cast<int>(1.5 * std::hypot(double(c.x - b.x), double(c.y - b.y)));
        for (int j = 0; j < count; ++j) {
            const double u = double(j) / count;
            const double square = u * u, cube = std::pow(u, 3.0);
            points.push_back({nearestInteger(splineCoordinate(a.x, b.x, c.x, d.x, u, square, cube)),
                              nearestInteger(splineCoordinate(a.y, b.y, c.y, d.y, u, square, cube))});
        }
    }
    return points;
}

void drawStroke(Image& image, std::span<const Pixel> points, int radius, Bgr colour)
{
    // Pygame's filled midpoint disk spans [center - r, center + r) on
    // each axis. Precompute its half-widths and reuse the mask at every point.
    std::vector<int> halfWidths(static_cast<std::size_t>(radius));
    int x = 0, y = radius, error = 1 - radius;
    while (x < y) {
        if (error >= 0) {
            --y;
            error -= 2 * y;
        }
        ++x;
        error += 2 * x + 1;
        halfWidths[y - 1] = std::max(halfWidths[y - 1], x);
        halfWidths[x - 1] = std::max(halfWidths[x - 1], y);
    }
    for (const auto point : points) {
        for (int row = 0; row < radius; ++row) {
            const int halfWidth = halfWidths[row];
            image.drawSpan(point.x - halfWidth, point.x + halfWidth, point.y - row - 1, colour);
            image.drawSpan(point.x - halfWidth, point.x + halfWidth, point.y + row, colour);
        }
    }
}

Image heightImage()
{
    Image image(detail::highTorLayout, {});
    std::vector<double> ridge(image.width), saddleX(image.width);
    for (int x = 0; x < image.width; ++x) {
        ridge[x] = 10.5 * (1.0 - std::cos((x - 155) * std::numbers::pi / 510.0));
        const double offset = (x - 300) / 155.0;
        saddleX[x] = offset * offset;
    }
    for (int y = 0; y < image.height; ++y) {
        const double bank = 2.75 * std::cos((y + 52) * std::numbers::pi / 305.0);
        const double offset = (y - 411) / 138.0;
        const double saddleY = offset * offset;
        for (int x = 0; x < image.width; ++x) {
            const double saddle = 6.0 * std::exp(-(saddleX[x] + saddleY));
            const double altitude = 4.0 + ridge[x] + bank + saddle;
            const int total = nearestInteger(altitude * 765.0 / 100.0);
            // The importer reads mean RGB. Preserve the remainder of the
            // total across the three channels, in BGR storage order.
            image.pixels[static_cast<std::size_t>(y) * image.width + x] = {
                static_cast<std::uint8_t>((total + 2) / 3), static_cast<std::uint8_t>((total + 1) / 3),
                static_cast<std::uint8_t>(total / 3)};
        }
    }
    return image;
}

void writeImage(IWICImagingFactory& factory, const fs::path& path, Image image)
{
    ComPtr<IWICStream> stream;
    require(factory.CreateStream(&stream), "Cannot create calendar PNG stream");
    require(stream->InitializeFromFilename(path.c_str(), GENERIC_WRITE), "Cannot open staged calendar PNG");
    ComPtr<IWICBitmapEncoder> encoder;
    require(factory.CreateEncoder(GUID_ContainerFormatPng, nullptr, &encoder), "Cannot create calendar PNG encoder");
    require(encoder->Initialize(stream.Get(), WICBitmapEncoderNoCache), "Cannot start calendar PNG encoder");
    ComPtr<IWICBitmapFrameEncode> frame;
    require(encoder->CreateNewFrame(&frame, nullptr), "Cannot start calendar PNG image");
    require(frame->Initialize(nullptr), "Cannot start calendar PNG frame");
    require(frame->SetSize(static_cast<UINT>(image.width), static_cast<UINT>(image.height)), "Cannot set calendar PNG size");
    auto format = GUID_WICPixelFormat24bppBGR;
    require(frame->SetPixelFormat(&format), "Cannot set calendar PNG colours");
    if (format != GUID_WICPixelFormat24bppBGR) throw std::runtime_error("Calendar PNG encoder rejected 24-bit colour.");
    require(frame->WritePixels(static_cast<UINT>(image.height), static_cast<UINT>(image.width * sizeof(Bgr)),
                               static_cast<UINT>(image.pixels.size() * sizeof(Bgr)),
                               reinterpret_cast<BYTE*>(image.pixels.data())), "Cannot write calendar PNG pixels");
    require(frame->Commit(), "Cannot finish calendar PNG frame");
    require(encoder->Commit(), "Cannot finish calendar PNG");
}

std::vector<Rgba> readImage(IWICImagingFactory& factory, const fs::path& path, const Layout& layout)
{
    try {
        ComPtr<IWICBitmapDecoder> decoder;
        require(factory.CreateDecoderFromFilename(path.c_str(), nullptr, GENERIC_READ,
                                                  WICDecodeMetadataCacheOnDemand, &decoder), "Cannot open PNG");
        GUID container{};
        require(decoder->GetContainerFormat(&container), "Cannot identify image format");
        if (container != GUID_ContainerFormatPng) throw std::runtime_error("Image is not a PNG.");
        ComPtr<IWICBitmapFrameDecode> frame;
        require(decoder->GetFrame(0, &frame), "Cannot read PNG frame");
        UINT width{}, height{};
        require(frame->GetSize(&width, &height), "Cannot read PNG dimensions");
        if (width != static_cast<UINT>(layout.width) || height != static_cast<UINT>(layout.height)) {
            throw std::runtime_error(std::format("Expected {} x {} pixels, found {} x {}.",
                                                layout.width, layout.height, width, height));
        }
        ComPtr<IWICFormatConverter> converter;
        require(factory.CreateFormatConverter(&converter), "Cannot open PNG colour converter");
        require(converter->Initialize(frame.Get(), GUID_WICPixelFormat32bppRGBA, WICBitmapDitherTypeNone,
                                      nullptr, 0, WICBitmapPaletteTypeCustom), "Cannot convert PNG to RGBA");
        std::vector<Rgba> pixels(static_cast<std::size_t>(width) * height);
        require(converter->CopyPixels(nullptr, static_cast<UINT>(width * sizeof(Rgba)),
                                      static_cast<UINT>(pixels.size() * sizeof(Rgba)),
                                      reinterpret_cast<BYTE*>(pixels.data())), "Cannot read PNG pixels");
        return pixels;
    } catch (const std::exception& error) {
        throw std::runtime_error(pathText(path) + ": " + error.what());
    }
}

std::string rgbaText(Rgba rgba)
{
    return std::format("({},{},{},{})", rgba[0], rgba[1], rgba[2], rgba[3]);
}

template<class Action>
void forEachImage(Action action)
{
    for (const auto& layout : detail::layouts) action(layout.filename, layout);
    action(detail::heightMap, detail::highTorLayout);
    action(detail::surfaceMap, detail::highTorLayout);
}

} // namespace

void build(const fs::path& newDirectory)
{
    if (newDirectory.empty()) throw std::invalid_argument("Choose a new calendar output directory.");
    auto destination = fs::absolute(newDirectory).lexically_normal();
    if (!destination.has_filename()) destination = destination.parent_path();
    if (fs::exists(fs::symlink_status(destination))) {
        throw std::invalid_argument("Calendar output already exists: " + pathText(destination));
    }

    Apartment apartment;
    const auto factory = imagingFactory();
    static std::atomic<unsigned> serial{};
    const auto pending = destination.parent_path() / std::format(".calendar-bake-{}-{}-{}",
        GetCurrentProcessId(), std::chrono::steady_clock::now().time_since_epoch().count(), ++serial);
    if (!fs::create_directory(pending)) throw std::runtime_error("Cannot reserve calendar output staging directory.");
    try {
        for (const auto& layout : detail::layouts) {
            const auto points = spline(layout.knots);
            Image course(layout, grass);
            drawStroke(course, points, layout.roadRadius + layout.verge + 3, black);
            drawStroke(course, points, layout.roadRadius + layout.verge, grass);
            drawStroke(course, points, layout.roadRadius, white);
            writeImage(*factory.Get(), pending / layout.filename, std::move(course));
        }
        Image surface(detail::highTorLayout, {128, 128, 128});
        drawStroke(surface, spline(detail::highTorLayout.knots), detail::highTorLayout.roadRadius, {148, 148, 148});
        writeImage(*factory.Get(), pending / detail::surfaceMap, std::move(surface));
        writeImage(*factory.Get(), pending / detail::heightMap, heightImage());
        if (!MoveFileExW(pending.c_str(), destination.c_str(), MOVEFILE_WRITE_THROUGH)) {
            throw std::system_error(static_cast<int>(GetLastError()), std::system_category(),
                                    "Cannot publish new calendar output directory");
        }
    } catch (...) {
        std::error_code error;
        forEachImage([&](const char* filename, const Layout&) { fs::remove(pending / filename, error); });
        fs::remove(pending, error);
        throw;
    }
}

void compare(const fs::path& generated, const fs::path& reference)
{
    Apartment apartment;
    const auto factory = imagingFactory();
    std::string errors;
    forEachImage([&](const char* filename, const Layout& layout) {
        try {
            const auto actual = readImage(*factory.Get(), generated / filename, layout);
            const auto expected = readImage(*factory.Get(), reference / filename, layout);
            std::size_t changed = 0, first = 0;
            for (std::size_t i = 0; i < actual.size(); ++i) {
                if (actual[i] != expected[i]) {
                    if (changed == 0) first = i;
                    ++changed;
                }
            }
            if (changed > 0) {
                errors += std::format("\n{}: {} of {} pixels differ. First difference at ({}, {}): expected RGBA {}, got {}.",
                                      filename, changed, actual.size(), first % layout.width, first / layout.width,
                                      rgbaText(expected[first]), rgbaText(actual[first]));
            }
        } catch (const std::exception& error) {
            errors += '\n';
            errors += error.what();
        }
    });
    if (!errors.empty()) throw std::runtime_error("Calendar PNG comparison failed." + errors);
}

#else

void build(const std::filesystem::path&)
{
    throw std::runtime_error("Calendar PNG baking requires Windows Imaging Component.");
}

void compare(const std::filesystem::path&, const std::filesystem::path&)
{
    throw std::runtime_error("Calendar PNG comparison requires Windows Imaging Component.");
}

#endif

} // namespace df::calendar
