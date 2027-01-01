#pragma once

#include "research.hpp"

namespace df::research {

using ValidationRaces = std::array<RaceResult,validationSeeds.size()>;

struct ComparisonOptions {
    std::filesystem::path originalBaseline, baselineSeed, candidate, originalCandidate, output;
    unsigned workers = 2;
    bool check = false;
    std::string simulator, circuit;
    std::function<void(std::string_view)> progress;
};

struct MatchedPace {
    Json summary;
    Json::Array laps;
};

Json paceSummary(std::span<const RaceResult> races);
MatchedPace matchedPace(std::span<const RaceResult> baseline,std::span<const RaceResult> candidate);
ValidationRaces archivedValidation(const std::filesystem::path& directory,std::string_view modelHash);
Json comparePace(const ComparisonOptions&,const Evaluate& = {});

} // namespace df::research
