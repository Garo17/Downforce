#pragma once

#include "json.hpp"

namespace df::legacy::detail {
// The original unattended session uses the standard Python JSON encoding for
// its checksum. Decode and validate that existing format before conversion.
const Json& delegated(const Json& envelope);
std::string unattendedChecksum(const Json& state);
std::string floatText(double value);
void checkRaceIncidents(const Json& race);
} // namespace df::legacy::detail
