#pragma once

#include <array>
#include <string_view>

namespace df {

// The Circuit Guide reuses the existing Adelaide street course for the finale.
// The selectable GP1 championship and the player's calendar are independent.
inline constexpr std::array<std::string_view,16> circuits1989{
    "Jacarepagua_1989", "Imola_1989", "Monaco_1989", "Mexico_City_1989",
    "Phoenix_1989", "Montreal_1989", "Paul_Ricard_1989", "Silverstone_1989",
    "Hockenheim_1989", "Hungaroring_1989", "Spa_Francorchamps_1989", "Monza_1989",
    "Estoril_1989", "Jerez_1989", "Suzuka_1989", "Adelaide_1995"
};

} // namespace df
