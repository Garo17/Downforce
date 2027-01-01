#pragma once

#include "race.hpp"
#include <array>
#include <cstdint>
#include <filesystem>
#include <string_view>

namespace df::adelaide {

enum class CornerModel { v10, classic, attack };
inline constexpr std::array cornerTurns{196,226,344,651,807,956,1231,1319,1437,1793,2711,2868,2956,3083,3294,3451};
using CornerPlan=std::array<double,cornerTurns.size()*5>;

std::string_view cornerModelName(CornerModel kind);
std::string_view cornerPlanName(CornerModel kind);
CornerPlan readCornerPlan(const std::filesystem::path& path);
void validateCornerPlan(const CornerPlan& plan);
std::uint32_t cornerSteeringKey(const DriverModel& model);
bool originalAdelaide(const Circuit& circuit);

// Optional at launch. The result lists the active source of each plan.
std::string setCornerCandidateDirectory(const std::filesystem::path& directory);
void validateCornerCandidates(const DriverModel& model);
CornerPlan playableCornerPlan(const std::filesystem::path& data,CornerModel kind,const DriverModel& model);
void writeCornerCandidate(const std::filesystem::path& path,CornerModel kind,const DriverModel& model,
                          const CornerPlan& plan);

} // namespace df::adelaide
