#include "research_compare.hpp"

#include <cmath>

namespace df::research {
namespace {

double rounded(double value) { return std::nearbyint(value*10000.)/10000.; }

Json median(std::vector<double> values)
{
    if (values.empty()) return nullptr;
    std::ranges::sort(values);
    const auto middle = values.size()/2;
    return rounded(values.size()%2 ? values[middle] : (values[middle-1]+values[middle])/2.);
}

using LapTimes = std::array<std::optional<double>,lapCount>;

LapTimes nonpit(const DriverResult& driver)
{
    LapTimes times{};
    for (std::size_t lap = 1; lap < driver.laps.size(); ++lap) times.at(lap) = driver.laps[lap];
    for (const auto& call : driver.pit.detail.at("call_log").as_array()) {
        if (call.as_array().size() != 4) throw std::runtime_error("Invalid research pit call.");
        const auto lap = call.at(1).get<unsigned>();
        if (lap == 0 || lap > lapCount) throw std::runtime_error("Research pit call lies outside the race.");
        if (call.at(3).as_bool()) {
            times[lap-1].reset();
            if (lap < lapCount) times[lap].reset();
        }
    }
    return times;
}

} // namespace

Json paceSummary(std::span<const RaceResult> races)
{
    std::size_t starts = 0, finished = 0, laps = 0, crashes = 0, stranded = 0;
    std::int64_t contacts = 0;
    std::vector<double> historical, flying;
    long double totalFlying = 0.;
    for (const auto& race : races) {
        contacts += race.contacts;
        for (const auto& driver : race.drivers) {
            ++starts;
            laps += driver.laps.size();
            crashes += driver.crash;
            stranded += driver.detail.at("reason") == Json("Stranded");
            if (!driver.classifiedPosition) continue;
            ++finished;
            historical.insert(historical.end(),driver.laps.begin()+1,driver.laps.end());
            for (auto time : nonpit(driver)) {
                if (!time) continue;
                flying.push_back(*time);
                totalFlying += *time;
            }
        }
    }
    return Json::object({{"starts",starts},{"classified",finished},{"completed_laps",laps},
        {"crashes",crashes},{"stranded",stranded},
        {"crash_pct",starts ? Json(rounded(100.*double(crashes)/double(starts))) : Json()},
        {"crashes_per_100_completed_laps",laps ? Json(rounded(100.*double(crashes)/double(laps))) : Json()},
        {"contacts",contacts},{"median_laps_2_5_s",median(std::move(historical))},
        {"nonpit_laps",flying.size()},{"median_nonpit_s",median(flying)},
        {"mean_nonpit_s",flying.empty() ? Json() : Json(rounded(double(totalFlying/flying.size())))},
        {"best_nonpit_s",flying.empty() ? Json() : Json(*std::ranges::min_element(flying))}});
}

MatchedPace matchedPace(std::span<const RaceResult> baseline,std::span<const RaceResult> candidate)
{
    if (baseline.size() != candidate.size()) throw std::runtime_error("Research comparison requires the same number of starts.");
    MatchedPace report;
    std::vector<double> finishes, oldTimes, newTimes, deltas;
    std::size_t faster = 0;
    for (std::size_t start = 0; start < baseline.size(); ++start) {
        const auto& before = baseline[start];
        const auto& after = candidate[start];
        if (before.raceCase.json() != after.raceCase.json())
            throw std::runtime_error("Research comparison requires identical starting conditions.");
        for (std::size_t i = 0; i < before.drivers.size(); ++i) {
            const auto& x = before.drivers[i];
            const auto& y = after.drivers[i];
            if (x.number != y.number || x.slot != y.slot)
                throw std::runtime_error("Research comparison requires matching drivers and grid slots.");
            if (!x.classifiedPosition || !y.classifiedPosition) continue;
            finishes.push_back((y.finish.value()-x.finish.value())/lapCount);
            const auto old = nonpit(x), updated = nonpit(y);
            for (std::size_t n = 1; n < old.size(); ++n) {
                if (!old[n] || !updated[n]) continue;
                const double delta = *updated[n]-*old[n];
                faster += delta < 0.;
                oldTimes.push_back(*old[n]);
                newTimes.push_back(*updated[n]);
                deltas.push_back(delta);
                report.laps.push_back(Json::object({{"seed",before.raceCase.seed},{"grid",before.raceCase.kind},
                    {"car",x.number},{"lap",n+1},{"baseline_s",*old[n]},{"candidate_s",*updated[n]},{"delta_s",delta}}));
            }
        }
    }
    report.summary = Json::object({{"matched_finishes",finishes.size()},
        {"median_race_delta_per_lap_s",median(std::move(finishes))},
        {"matched_nonpit_laps",report.laps.size()},{"faster",faster},
        {"baseline_median_s",median(std::move(oldTimes))},{"candidate_median_s",median(std::move(newTimes))},
        {"median_paired_delta_s",median(std::move(deltas))}});
    return report;
}

} // namespace df::research
