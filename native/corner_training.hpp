#pragma once

#include "corner_trial.hpp"

namespace df::adelaide {

struct CornerSearch {
    std::filesystem::path output,resume;
    CornerModel kind=CornerModel::v10;
    std::optional<unsigned> seed,generations,population,through;
    unsigned workers=1;
    bool fresh=false;
};

Json trainCornerPlans(const DriverModel& model,const std::filesystem::path& data,const CornerSearch& options);
Json cornerSearchStatus(const CornerSearch& options);

} // namespace df::adelaide
