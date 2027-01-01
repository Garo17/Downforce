#pragma once
#include <array>
#include <string>
#include <string_view>

namespace df {
namespace desktop {class Window;}
struct RenderPreset {
    std::string_view name;
    int percentage,samples,filter;
};
inline constexpr std::array<RenderPreset,3> presets{{
    {"Standard",100,4,8},{"High",150,4,16},{"Ultra",200,8,16}
}};
inline constexpr std::array<std::string_view,4> pitOutfits{"standard","catgirls","schoolgirls","maids"};
namespace ui {
struct Front;
void displaySettings(Front&);
void applyDisplay(Front&);
int selectedQuality(Front&);
void switchToSoftware(Front&,desktop::Window&,std::string reason);
}
} // namespace df
