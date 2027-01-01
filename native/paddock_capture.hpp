#pragma once
#include "career.hpp"

namespace df {
class Race;
namespace paddock_capture {
inline constexpr int columns=60,rows=32;
inline constexpr double metres=.45;
Json exposures(const career::SessionSpec& session,const Race& race);
}
}
