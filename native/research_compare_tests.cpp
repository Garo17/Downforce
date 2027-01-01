#include "research_compare.hpp"

#include <iostream>

namespace {
using namespace df;
using namespace df::research;
namespace fs = std::filesystem;

constexpr std::string_view founder = "8897c60b603c3fb79124df1839bf29409935adf7b64bc5926a1e10cedf457967";

void check(bool condition,const char* message)
{
    if (!condition) throw std::runtime_error(message);
}

template<class Operation> void rejects(Operation run)
{
    try { run(); }
    catch (const std::runtime_error&) { return; }
    throw std::runtime_error("Comparison accepted an invalid input.");
}

void scoring()
{
    RaceResult before,after;
    before.raceCase = after.raceCase = validationSchedule(validationSeeds[0]);
    for (std::size_t i = 0; i < before.drivers.size(); ++i) {
        auto& x = before.drivers[i];
        auto& y = after.drivers[i];
        x.number = y.number = int(i)+7;
        const auto slot = std::ranges::find(before.raceCase.grid,x.number)-before.raceCase.grid.begin();
        x.slot = y.slot = int(slot)+1;
        x.classifiedPosition = y.classifiedPosition = int(i)+1;
        x.laps = {119.,120.,121.,122.,123.};
        y.laps = {110.,119.,120.,121.,122.};
        x.finish = 605.;
        y.finish = 592.;
        x.pit.detail["call_log"] = Json::array({Json::array({0.,2,1.,true})});
        y.pit.detail["call_log"] = Json::array({Json::array({0.,2,1.,false}),Json::array({1.,3,1.,true})});
        x.detail["reason"] = y.detail["reason"] = nullptr;
    }
    after.drivers[0].crash = true;
    after.drivers[0].classifiedPosition = 0;
    after.drivers[0].laps.resize(3);
    after.drivers[0].finish.reset();
    after.drivers[0].detail["reason"] = "Accident";
    const auto paired = matchedPace({&before,1},{&after,1});
    check(paired.laps.size() == 25 && paired.summary.at("median_paired_delta_s").as_number() == -1. &&
          paired.summary.at("median_race_delta_per_lap_s").as_number() == -2.6 &&
          paired.summary.at("faster").as_integer() == 25,"Matched comparison included a pit lap or a retired driver.");
    for (const auto& lap : paired.laps) check(lap.at("lap").as_integer() == 5,"Wrong lap in matched report.");
    const auto stats = paceSummary({&after,1});
    check(stats.at("crash_pct").as_number() == 3.8462 && stats.at("completed_laps").as_integer() == 128 &&
          stats.at("classified").as_integer() == 25 && stats.at("nonpit_laps").as_integer() == 50,
          "Comparison used the wrong populations for crashes or lap pace.");
    ++after.drivers[4].slot;
    rejects([&] { matchedPace({&before,1},{&after,1}); });
    --after.drivers[4].slot;
    after.raceCase.initialWear[4] += .01;
    rejects([&] { matchedPace({&before,1},{&after,1}); });
    for (auto& driver : after.drivers) {
        driver.laps.clear();
        driver.classifiedPosition = 0;
    }
    const auto empty = paceSummary({&after,1});
    check(empty.at("crashes").as_integer() == 1 && empty.at("crashes_per_100_completed_laps").is_null() &&
          empty.at("median_nonpit_s").is_null() && empty.at("median_laps_2_5_s").is_null(),
          "An empty grid result lost crashes or reported a lap time.");
}

void originalEvidence(const fs::path& path)
{
    const auto races = archivedValidation(path,founder);
    const auto expected = Json::parse(R"({"starts":130,"classified":77,"completed_laps":464,"crashes":13,
        "stranded":39,"crash_pct":10.0,"crashes_per_100_completed_laps":2.8017,"contacts":59,
        "median_laps_2_5_s":117.0202,"nonpit_laps":171,"median_nonpit_s":114.7032,
        "mean_nonpit_s":115.7944,"best_nonpit_s":105.2001719081377})");
    check(paceSummary(races) == expected,"Archived G373 comparison totals changed.");
    check(paceSummary({&races[2],1}).at("crashes").as_integer() == 2 &&
          paceSummary({&races[3],1}).at("crashes").as_integer() == 11 &&
          paceSummary({&races[2],1}).at("classified").as_integer() == 0 &&
          paceSummary({&races[3],1}).at("classified").as_integer() == 0,
          "Archived reverse-pace and pursuit results lost their non-finisher crashes.");
    const auto identical = matchedPace(races,races);
    check(identical.laps.size() == 171 && identical.summary.at("matched_finishes").as_integer() == 77 &&
          identical.summary.at("median_paired_delta_s").as_number() == 0.,"Archived self-comparison differs.");
    rejects([&] { archivedValidation(path,"wrong-model-hash"); });
}

void nativeEvidence(const fs::path& output)
{
    const auto report = read_json(output/"Comparison.json");
    const auto generation = report.at("generation").get<unsigned>();
    check(report.at("source") == Json("native-simulation") && report.at("original").at("source") == Json("archived-results"),
          "Native and original result provenance was mixed.");
    ValidationRaces base, candidate;
    for (std::size_t i = 0; i < validationSeeds.size(); ++i) {
        const auto seed = validationSeeds[i];
        const auto file = std::to_string(seed)+".json";
        for (auto* field : {&base,&candidate}) {
            const bool initial = field == &base;
            const auto data = read_json(output/"Native"/("G"+std::to_string(initial ? firstGeneration : generation))/file);
            check(data.at("simulator") == report.at("simulator") && data.at("circuit_snapshot") == report.at("circuit_snapshot") &&
                  data.at("sha256") == report.at(initial ? "baseline_sha256" : "selected") &&
                  data.at("case") == validationSchedule(seed).json() && data.at("physics_ticks").get<unsigned>() > 120 &&
                  data.at("version") == Json("df-research-1"),"Wrong provenance on a native comparison race.");
            (*field)[i] = RaceResult::from(data);
        }
    }
    check(report.at("baseline") == paceSummary(base) && report.at("candidate") == paceSummary(candidate) &&
          report.at("paired") == matchedPace(base,candidate).summary,"Comparison exports differ from the ten native races.");
    for (const auto* file : {"Races.csv","Matched laps.csv","Drivers.csv"})
        check(fs::file_size(output/file) > 5,"A comparison CSV is missing.");
}

} // namespace

int wmain(int argc,wchar_t** argv) try {
    if (argc > 3) throw std::invalid_argument("research-compare-tests [original-G373-directory [native-comparison-directory]]");
    scoring();
    if (argc >= 2) originalEvidence(argv[1]);
    if (argc >= 3) nativeEvidence(argv[2]);
    std::cout << "Five-lap comparison checks passed.\n";
    return 0;
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
