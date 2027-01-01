#include "export_fonts.hpp"

#include <algorithm>
#include <cstring>
#include <map>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#endif

namespace df::asset_export {
namespace {
thread_local const FontSession* active = nullptr;
}

#ifdef _WIN32
namespace {
// The two DLLs are the original SDL native renderer and TrueType rasterizer.
// Use their public C ABI to keep the build independent of a package manager.
struct Surface {
    std::uint32_t flags;
    void* format;
    int w, h, pitch;
    void* pixels;
};
using GlyphColor = Ink;
constexpr std::uint32_t rgba32 = 0x16762004; // SDL_PIXELFORMAT_RGBA32 on little endian

std::string utf8(std::wstring_view text)
{
    const int size = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, text.data(), int(text.size()),
                                         nullptr, 0, nullptr, nullptr);
    if (!size) throw std::runtime_error("Cannot encode the Windows font file path.");
    std::string result(size, '\0');
    WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, text.data(), int(text.size()),
                        result.data(), size, nullptr, nullptr);
    return result;
}

class Module {
    HMODULE module_;
public:
    explicit Module(const std::filesystem::path& path) :
        module_(LoadLibraryExW(path.c_str(), nullptr, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32))
    {
        if (!module_) throw std::system_error(int(GetLastError()), std::system_category(), "Loading " + path.string());
    }
    Module(const Module&) = delete;
    Module& operator=(const Module&) = delete;
    ~Module() { FreeLibrary(module_); }
    template<class Function> Function call(const char* name) const {
        auto function = GetProcAddress(module_, name);
        if (!function) throw std::runtime_error(std::string("Missing SDL font function ") + name);
        return reinterpret_cast<Function>(function);
    }
};

std::wstring_view filename(std::wstring_view family, bool bold, bool italic)
{
    if (family == L"Impact") return L"impact.ttf";
    if (family == L"Consolas") return bold ? (italic ? L"consolaz.ttf" : L"consolab.ttf") : L"consola.ttf";
    if (family == L"Segoe UI") return bold ? (italic ? L"segoeuiz.ttf" : L"segoeuib.ttf") : L"segoeuil.ttf";
    if (family == L"Arial") return bold ? (italic ? L"arialbi.ttf" : L"arialbd.ttf") : L"arial.ttf";
    if (family == L"Times New Roman") return bold ? (italic ? L"timesbi.ttf" : L"timesbd.ttf") : L"times.ttf";
    if (family == L"Georgia") return bold ? (italic ? L"georgiaz.ttf" : L"georgiab.ttf") : L"georgia.ttf";
    throw std::runtime_error("Unsupported original Adelaide font family.");
}
} // namespace

struct FontSession::Data {
    Module sdl, ttf;
    int (*init)();
    void (*quit)();
    void* (*open)(const char*, int);
    void (*close)(void*);
    int (*height)(const void*);
    Surface* (*render)(void*, const char*, GlyphColor);
    Surface* (*convert)(Surface*, std::uint32_t, std::uint32_t);
    void (*free)(Surface*);
    const char* (*error)();
    std::filesystem::path fonts;
    std::map<std::pair<std::wstring_view, int>, void*> faces;

    explicit Data(const std::filesystem::path& directory)
        : sdl(directory / L"SDL2.dll"), ttf(directory / L"SDL2_ttf.dll"),
          init(ttf.call<decltype(init)>("TTF_Init")), quit(ttf.call<decltype(quit)>("TTF_Quit")),
          open(ttf.call<decltype(open)>("TTF_OpenFont")), close(ttf.call<decltype(close)>("TTF_CloseFont")),
          height(ttf.call<decltype(height)>("TTF_FontHeight")), render(ttf.call<decltype(render)>("TTF_RenderUTF8_Blended")),
          convert(sdl.call<decltype(convert)>("SDL_ConvertSurfaceFormat")),
          free(sdl.call<decltype(free)>("SDL_FreeSurface")), error(sdl.call<decltype(error)>("SDL_GetError"))
    {
        std::array<wchar_t, MAX_PATH> windows{};
        const auto count = GetWindowsDirectoryW(windows.data(), unsigned(windows.size()));
        if (!count || count >= windows.size()) throw std::runtime_error("Cannot find the Windows system fonts.");
        fonts = std::filesystem::path(windows.data()) / L"Fonts";
        if (init()) throw std::runtime_error(std::string("Cannot initialize native SDL_ttf: ") + error());
    }
    ~Data() {
        for (const auto& [_, font] : faces) if (font) close(font);
        quit();
    }
};

FontSession::FontSession(const std::filesystem::path& path)
{
    if (active) throw std::runtime_error("A native Adelaide font session is already open.");
    data_ = std::make_unique<Data>(std::filesystem::absolute(path));
    active = this;
}
FontSession::~FontSession() { active = nullptr; }

Image FontSession::glyphs(std::string_view label, std::wstring_view family, int points, bool bold, bool italic, Ink ink) const
{
    auto& data = *data_;
    const auto file = filename(family, bold, italic);
    const auto [entry, inserted] = data.faces.try_emplace(std::pair{file, points}, nullptr);
    if (inserted) entry->second = data.open(utf8((data.fonts / file).native()).c_str(), points);
    auto* font = entry->second;
    if (!font) throw std::runtime_error("Cannot open the original system font " + std::filesystem::path(file).string());
    if (label.empty()) return Image(1, data.height(font), {ink[0],ink[1],ink[2],0});
    using Bitmap = std::unique_ptr<Surface, decltype(data.free)>;
    Bitmap glyph(data.render(font, std::string(label).c_str(), ink), data.free);
    if (!glyph) throw std::runtime_error(std::string("Cannot render the Adelaide text: ") + data.error());
    Bitmap rgba(data.convert(glyph.get(), rgba32, 0), data.free);
    if (!rgba || rgba->pitch < rgba->w * 4)
        throw std::runtime_error(std::string("Invalid rasterized Adelaide glyph: ") + data.error());
    Image result(rgba->w, rgba->h);
    for (int row = 0; row < rgba->h; ++row)
        std::memcpy(result.pixels.data() + std::size_t(row) * rgba->w,
                    static_cast<const Byte*>(rgba->pixels) + row * rgba->pitch, std::size_t(rgba->w) * 4);
    return result;
}
#else
struct FontSession::Data {};
FontSession::FontSession(const std::filesystem::path&) { throw std::runtime_error("Adelaide font baking requires Windows."); }
FontSession::~FontSession() = default;
Image FontSession::glyphs(std::string_view, std::wstring_view, int, bool, bool, Ink) const
{
    throw std::runtime_error("Adelaide font baking requires Windows.");
}
#endif

const FontSession& FontSession::current()
{
    if (!active) throw std::runtime_error("Native Adelaide font session is closed.");
    return *active;
}

} // namespace df::asset_export
