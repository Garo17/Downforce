#pragma once

#include "pilot.hpp"

namespace df::pilot {

inline std::string pathText(const Path& path) {
    const auto encoded = path.u8string();
    return {encoded.begin(), encoded.end()};
}

} // namespace df::pilot
