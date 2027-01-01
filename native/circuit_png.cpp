#include "circuit_raster.hpp"
#include "png.hpp"
#include <algorithm>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <wincodec.h>
#include <wrl/client.h>
#endif

namespace df {
namespace {

using Image=PngImage;

void checkDimensions(int columns, int rows)
{
    if (columns <= 0 || rows <= 0 || columns > circuit_detail::maxDimension || rows > circuit_detail::maxDimension
        || static_cast<std::size_t>(columns) * rows > circuit_detail::maxPixels) {
        throw std::runtime_error("Circuit PNG must fit within 8,192 pixels on each side and 16 million pixels in total.");
    }
}

#ifdef _WIN32

using Microsoft::WRL::ComPtr;

void require(HRESULT result, const char* operation)
{
    if (FAILED(result)) throw std::runtime_error(operation);
}

class Apartment {
public:
    Apartment() : initialized_(CoInitializeEx(nullptr, COINIT_MULTITHREADED)) {
        if (initialized_ != RPC_E_CHANGED_MODE) require(initialized_, "Cannot initialize Windows Imaging Component.");
    }
    ~Apartment() { if (SUCCEEDED(initialized_)) CoUninitialize(); }

private:
    HRESULT initialized_;
};

ComPtr<IWICImagingFactory> imagingFactory()
{
    ComPtr<IWICImagingFactory> factory;
    require(CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER,
                             IID_PPV_ARGS(factory.GetAddressOf())), "Cannot open Windows Imaging Component.");
    return factory;
}

Image readImage(const std::filesystem::path& path, unsigned maxColumns)
{
    Apartment apartment;
    const auto factory = imagingFactory();
    ComPtr<IWICBitmapDecoder> decoder;
    require(factory->CreateDecoderFromFilename(path.c_str(), nullptr, GENERIC_READ, WICDecodeMetadataCacheOnDemand,
                                               &decoder), "Cannot read circuit as a PNG.");
    GUID container{};
    require(decoder->GetContainerFormat(&container), "Cannot identify circuit PNG format.");
    if (container != GUID_ContainerFormatPng) throw std::runtime_error("Cannot read circuit as a PNG.");
    ComPtr<IWICBitmapFrameDecode> frame;
    require(decoder->GetFrame(0, &frame), "Cannot read circuit PNG pixels.");
    UINT columns{}, rows{};
    require(frame->GetSize(&columns, &rows), "Cannot read circuit PNG dimensions.");
    if (columns > circuit_detail::maxDimension || rows > circuit_detail::maxDimension) {
        throw std::runtime_error("Circuit PNG must fit within 8,192 pixels on each side.");
    }
    checkDimensions(static_cast<int>(columns), static_cast<int>(rows));
    ComPtr<IWICBitmapSource> source = frame;
    if (maxColumns && columns > maxColumns) {
        rows = std::max(1u, (rows * maxColumns + columns / 2) / columns);
        columns = maxColumns;
        ComPtr<IWICBitmapScaler> scaler;
        require(factory->CreateBitmapScaler(&scaler), "Cannot open PNG scaler.");
        require(scaler->Initialize(frame.Get(), columns, rows, WICBitmapInterpolationModeFant), "Cannot scale PNG.");
        source = scaler;
    }
    ComPtr<IWICFormatConverter> converter;
    require(factory->CreateFormatConverter(&converter), "Cannot convert circuit PNG colours.");
    require(converter->Initialize(source.Get(), GUID_WICPixelFormat32bppRGBA, WICBitmapDitherTypeNone,
                                 nullptr, 0, WICBitmapPaletteTypeCustom), "Cannot convert circuit PNG to RGBA.");
    Image image{static_cast<int>(columns), static_cast<int>(rows), std::vector<std::uint8_t>(static_cast<std::size_t>(columns) * rows * 4)};
    require(converter->CopyPixels(nullptr, columns * 4, static_cast<UINT>(image.rgba.size()), image.rgba.data()), "Cannot read circuit PNG pixels.");
    return image;
}

#else

Image readImage(const std::filesystem::path&, unsigned)
{
    throw std::runtime_error("Circuit PNG decoding requires Windows Imaging Component.");
}

#endif

Image readCircuitImage(const std::filesystem::path& path)
{
    auto image = readImage(path, 0);
    for (std::size_t i = 0; i < image.rgba.size(); i += 4) {
        if (image.rgba[i + 3] < 128) {
            image.rgba[i] = 0;
            image.rgba[i + 1] = 128;
            image.rgba[i + 2] = 0;
        }
    }
    return image;
}

} // namespace

PngImage loadPng(const std::filesystem::path& path, unsigned maxColumns) {return readImage(path,maxColumns);}

void Circuit::loadPainted()
{
    const auto image = readCircuitImage(path);
    columns = image.columns;
    rows = image.rows;
    width = double(columns) / cellsPerMetre;
    height = double(rows) / cellsPerMetre;
    cells.resize(image.rgba.size() / 4, 0);
    std::size_t road = 0;
    for (std::size_t i = 0; i < cells.size(); ++i) {
        const auto r = image.rgba[i * 4], g = image.rgba[i * 4 + 1], b = image.rgba[i * 4 + 2];
        if (std::min({r, g, b}) >= 200) {
            cells[i] = static_cast<std::uint8_t>(DrivingSurface::road);
            ++road;
        } else if (std::max({r, g, b}) < 50) cells[i] = static_cast<std::uint8_t>(DrivingSurface::barrier);
    }
    if (!road) throw std::runtime_error("No white road found. Paint a closed white loop.");
    groundCells = cells;
    loadLayer("height", 100.0F);
    loadLayer("surface", 1.0F, 0.5F);
    loadLayer("bumps", 0.1F);
    loadLayer("drainage", 1.0F);
}

void Circuit::loadLayer(std::string_view layer, float scale, float bias)
{
    auto filename = path.stem();
    filename += '.' + std::string(layer) + ".png";
    const auto sibling = path.parent_path() / filename;
    if (!std::filesystem::is_regular_file(sibling)) return;
    const auto image = readCircuitImage(sibling);
    if (image.columns != columns || image.rows != rows) {
        throw std::runtime_error(std::string(layer) + " layer must be " + std::to_string(columns) + " by " + std::to_string(rows) + " pixels.");
    }
    auto& pixels = layers[std::string(layer)];
    pixels.resize(cells.size());
    const float factor = scale / 255.0F;
    for (std::size_t i = 0; i < pixels.size(); ++i) {
        const auto mean = float(image.rgba[i * 4] + image.rgba[i * 4 + 1] + image.rgba[i * 4 + 2]) / 3.0F;
        pixels[i] = mean * factor + bias;
    }
}

void savePaintedCircuit(const std::filesystem::path& path, int columns, int rows,
                        std::span<const std::uint8_t> cells)
{
    checkDimensions(columns, rows);
    if (cells.size() != static_cast<std::size_t>(columns) * rows
        || std::ranges::any_of(cells, [](const auto cell) { return cell > 2; })
        || std::ranges::find(cells, 1) == cells.end()) {
        throw std::runtime_error("A painted circuit needs valid surface cells and white road.");
    }
#ifdef _WIN32
    Apartment apartment;
    const auto factory = imagingFactory();
    ComPtr<IStream> stream;
    require(CreateStreamOnHGlobal(nullptr, TRUE, &stream), "Cannot create circuit PNG stream.");
    ComPtr<IWICBitmapEncoder> encoder;
    require(factory->CreateEncoder(GUID_ContainerFormatPng, nullptr, &encoder), "Cannot create circuit PNG encoder.");
    require(encoder->Initialize(stream.Get(), WICBitmapEncoderNoCache), "Cannot start circuit PNG encoder.");
    ComPtr<IWICBitmapFrameEncode> frame;
    require(encoder->CreateNewFrame(&frame, nullptr), "Cannot start circuit PNG image.");
    require(frame->Initialize(nullptr), "Cannot start circuit PNG frame.");
    require(frame->SetSize(static_cast<UINT>(columns), static_cast<UINT>(rows)), "Cannot set circuit PNG size.");
    WICPixelFormatGUID format = GUID_WICPixelFormat24bppBGR;
    require(frame->SetPixelFormat(&format), "Cannot set circuit PNG colours.");
    if (format != GUID_WICPixelFormat24bppBGR) throw std::runtime_error("PNG encoder rejected RGB input.");
    constexpr std::array<std::array<std::uint8_t, 3>, 3> colours{{{70, 148, 89}, {255, 255, 255}, {0, 0, 0}}};
    std::vector<std::uint8_t> pixels(cells.size() * 3);
    for (std::size_t i = 0; i < cells.size(); ++i) {
        std::ranges::copy(colours[cells[i]], pixels.begin() + static_cast<std::ptrdiff_t>(i * 3));
    }
    require(frame->WritePixels(static_cast<UINT>(rows), static_cast<UINT>(columns * 3), static_cast<UINT>(pixels.size()),
                               pixels.data()), "Cannot write circuit PNG pixels.");
    require(frame->Commit(), "Cannot finish circuit PNG frame.");
    require(encoder->Commit(), "Cannot finish circuit PNG.");
    STATSTG info{};
    require(stream->Stat(&info, STATFLAG_NONAME), "Cannot determine circuit PNG extent.");
    LARGE_INTEGER start{};
    require(stream->Seek(start, STREAM_SEEK_SET, nullptr), "Cannot read encoded circuit PNG.");
    std::string bytes(static_cast<std::size_t>(info.cbSize.QuadPart), '\0');
    ULONG read = 0;
    require(stream->Read(bytes.data(), static_cast<ULONG>(bytes.size()), &read), "Cannot read encoded circuit PNG.");
    if (read != bytes.size()) throw std::runtime_error("Encoded circuit PNG is truncated.");
    write_file_atomic(path, bytes);
#else
    (void) path;
    throw std::runtime_error("Circuit PNG encoding requires Windows Imaging Component.");
#endif
}

} // namespace df
