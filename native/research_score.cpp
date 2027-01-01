#include "research.hpp"

#include <cmath>
#include <tuple>

namespace df::research {
namespace {

void require(bool condition, const char* message)
{
    if (!condition) throw std::runtime_error(message);
}

double median(std::vector<double> values)
{
    std::sort(values.begin(),values.end());
    const auto middle = values.size()/2;
    return values.size()%2 ? values[middle] : (values[middle-1]+values[middle])/2.;
}

double round3(double value) { return std::nearbyint(value*1000.)/1000.; }

int points(int position) { return position > 0 ? 27-position : 0; }

Json finiteOptional(const std::optional<double>& value) { return value ? Json(*value) : Json(nullptr); }

void verifyPit(const PitResult& p)
{
    require(p.attempts >= p.entered && p.entered >= p.stops && p.stops >= p.rejoined && p.rejoined >= 0 &&
            p.stops <= 1 && p.miss >= 0 && p.early >= 0 && p.unsafe >= 0 &&
            std::isfinite(p.queued) && p.queued >= 0. && std::isfinite(p.exitWait) && p.exitWait >= 0.,
            "Invalid five-lap pit service result.");
    const auto* visits = p.detail.find("visits");
    require(visits || p.stops == 0,"A complete research tyre change requires a service visit record.");
    if (visits) {
        int completed = 0;
        for (const auto& visit : visits->as_array()) {
            if (!visit.at("completed").as_bool()) continue;
            ++completed;
            require(visit.at("wear_after").as_number() == 0., "A completed research tyre change must install an unworn set.");
            const double duration = visit.at("end").as_number()-visit.at("start").as_number();
            require(duration > 0., "Research pit visit has invalid timing.");
            if (const auto* along = visit.find("along"))
                require(std::abs(along->as_number()) < 1.6 && std::abs(visit.at("across").as_number()) < 1.05 &&
                        std::abs(visit.at("heading").as_number()) < .20, "Research pit service started outside its marks.");
            if (const auto* ticks = visit.find("service_ticks"))
                require(std::abs(duration-ticks->get<unsigned>()*tickSeconds) < .00001,
                        "Research pit visit does not match recorded service ticks.");
        }
        require(completed == p.stops, "Research pit visit tally is inconsistent.");
    }
}

} // namespace

void RaceResult::classify()
{
    std::vector<DriverResult*> eligible;
    for (auto& d : drivers) {
        d.classifiedPosition = 0;
        if (d.finish && d.pit.rejoined >= raceRules.requiredStops) eligible.push_back(&d);
    }
    std::sort(eligible.begin(),eligible.end(),[](const auto* a,const auto* b) {
        return std::tie(a->finish,a->number) < std::tie(b->finish,b->number);
    });
    for (std::size_t i = 0; i < eligible.size(); ++i) eligible[i]->classifiedPosition = int(i)+1;
}

void RaceResult::verify() const
{
    Case::from(raceCase.json());
    require(ticks && ticks <= 120u*(raceRules.laps*145+60) && collisionChecks == ticks && contacts >= 0 && invalid >= 0,
            "Research race requires a full collision check at every physics tick.");
    std::array<bool,driversCount> slots{};
    int invalids = 0;
    RaceResult expected = *this;
    expected.classify();
    for (int i = 0; i < driversCount; ++i) {
        const auto& d = drivers[i];
        require(d.number == i+7 && d.slot >= 1 && d.slot <= driversCount && !slots[d.slot-1] &&
                raceCase.grid[d.slot-1] == d.number,"Research results must use the expected driver numbers and slots.");
        slots[d.slot-1] = true;
        require(d.contacts >= 0 && d.walls >= 0 && d.invalid >= 0 && std::isfinite(d.distance) &&
                std::isfinite(d.bonus) && std::isfinite(d.cost) && d.cost >= 0. &&
                d.laps.size() <= std::size_t(raceRules.laps) && std::ranges::all_of(d.laps,[](double lap) { return lap > 0. && std::isfinite(lap); }),
                "Invalid research driver score or telemetry.");
        if (d.finish) require(*d.finish > 0. && std::isfinite(*d.finish) && d.laps.size() == std::size_t(raceRules.laps) && !d.crash,
                              "A research finisher must complete the scheduled distance.");
        verifyPit(d.pit);
        invalids += d.invalid;
        require(d.classifiedPosition == expected.drivers[i].classifiedPosition,"Research classification does not follow the stop requirement.");
    }
    require(invalid == invalids,"Research invalid-lap tally is inconsistent.");
}

RaceResult RaceResult::from(const Json& data)
{
    RaceResult result;
    result.raceCase = Case::from(data.at("case"));
    result.contacts = data.at("contacts").get<int>();
    result.invalid = data.at("invalid").get<int>();
    result.ticks = data.at("physics_ticks").get<unsigned>();
    result.collisionChecks = data.at("collision_checks").get<unsigned>();
    require(data.at("physical_bodies").as_integer() == driversCount && data.at("scheduled").as_integer() == raceRules.laps &&
            data.at("seed").get<unsigned>() == result.raceCase.seed && data.at("collisions").as_bool() &&
            !data.at("traffic_masked").as_bool() && data.at("drivers").as_array().size() == driversCount,
            "Incompatible research race result.");
    result.detail = data;
    result.detail.as_object().erase("drivers");
    for (int i = 0; i < driversCount; ++i) {
        auto& d = result.drivers[i];
        const auto& row = data.at("drivers").at(i);
        d.detail = row;
        d.detail.as_object().erase("pit");
        d.number = row.at("number").get<int>();
        d.slot = row.at("slot").get<int>();
        d.delay = row.at("delay").get<int>();
        d.contacts = row.at("contacts").get<int>();
        d.walls = row.at("walls").get<int>();
        d.invalid = row.at("invalid").get<int>();
        d.distance = row.at("distance").as_number();
        d.bonus = row.at("bonus").as_number();
        d.cost = row.at("cost").as_number();
        d.crash = row.at("crash").as_bool();
        d.cleanFinish = row.at("pass").as_bool();
        if (const auto& finish = row.at("finish"); !finish.is_null()) d.finish = finish.as_number();
        if (const auto& classified = row.at("classified_position"); !classified.is_null()) d.classifiedPosition = classified.get<int>();
        require(row.at("classification_points").get<int>() == points(d.classifiedPosition), "Inconsistent research classification points.");
        for (const auto& lap : row.at("laps").as_array()) d.laps.push_back(lap.as_number());
        const auto& pit = row.at("pit");
        d.pit = {pit.at("attempts").get<int>(),pit.at("entered").get<int>(),pit.at("stops").get<int>(),pit.at("rejoined").get<int>(),
                 pit.at("miss").get<int>(),pit.at("early").get<int>(),pit.at("unsafe").get<int>(),pit.at("queued").as_number(),
                 pit.at("exit_wait").as_number(),pit};
    }
    result.verify();
    return result;
}

Json RaceResult::json(std::string_view modelHash, std::string_view simulator) const
{
    Json data = detail;
    data["version"] = "df-research-1";
    data["simulator"] = simulator;
    data["sha256"] = modelHash;
    data["seed"] = raceCase.seed;
    data["case"] = raceCase.json();
    data["contacts"] = contacts;
    data["invalid"] = invalid;
    data["physics_ticks"] = ticks;
    data["collision_checks"] = collisionChecks;
    data["physical_bodies"] = driversCount;
    data["scheduled"] = raceRules.laps;
    data["collisions"] = true;
    data["traffic_masked"] = false;
    data["standard"] = raceCase.kind == "standard";
    Json rows = Json::array();
    for (const auto& d : drivers) {
        const auto& p = d.pit;
        auto pit = p.detail;
        pit["attempts"] = p.attempts;
        pit["entered"] = p.entered;
        pit["stops"] = p.stops;
        pit["rejoined"] = p.rejoined;
        pit["miss"] = p.miss;
        pit["early"] = p.early;
        pit["unsafe"] = p.unsafe;
        pit["queued"] = p.queued;
        pit["exit_wait"] = p.exitWait;
        Json row = d.detail;
        const auto required = Json::object({{"number",d.number},{"slot",d.slot},{"delay",d.delay},{"contacts",d.contacts},
            {"walls",d.walls},{"invalid",d.invalid},{"distance",d.distance},{"bonus",d.bonus},{"cost",d.cost},{"crash",d.crash},
            {"pass",d.cleanFinish},{"finish",finiteOptional(d.finish)},{"laps",Json::array({d.laps.begin(),d.laps.end()})},
            {"classified_position",d.classifiedPosition ? Json(d.classifiedPosition) : Json(nullptr)},
            {"classification_points",points(d.classifiedPosition)},{"pit",std::move(pit)}});
        for (const auto& [name, value] : required.as_object()) row[name] = value;
        rows.push_back(std::move(row));
    }
    data["drivers"] = std::move(rows);
    return data;
}

double merit(const DriverResult& d, bool pace)
{
    const auto& pit = d.pit;
    const bool legal = d.classifiedPosition != 0;
    const double penalty = d.cost+(pace?0.:28.)*d.crash;
    const double time = pace && legal && d.finish ? std::clamp(620.-*d.finish,-30.,30.) : 0.;
    const double progress = std::min(double(raceRules.laps),d.distance/courseMetres);
    return 105.*legal+time+points(d.classifiedPosition)+12.*pit.rejoined+3.*pit.stops+10.*progress+
           .20*d.bonus-penalty-.025*std::min(60.,pit.queued+pit.exitWait);
}

double positionScore(int classifiedPosition)
{
    return classifiedPosition > 0 ? 100.*(driversCount-classifiedPosition)/(driversCount-1) : 0.;
}

double trainingScore(const DriverResult& driver, TrainingScoring scoring)
{
    if (scoring == TrainingScoring::pace) return merit(driver);
    const double fraction = driver.finish ? 1. : driver.distance/(raceRules.laps*courseMetres);
    return 100.*std::clamp(fraction,0.,1.) + positionScore(driver.classifiedPosition);
}

Json totals(const RaceResult& race, TrainingScoring scoring)
{
    int finishers = 0, calls = 0, entries = 0, changes = 0, rejoins = 0, pitFinish = 0, cleanFinish = 0;
    int miss = 0, early = 0, unsafe = 0, waited = 0, crashes = 0, legal = 0, laps = 0, walls = 0;
    double sum = 0.;
    std::vector<double> flying;
    for (const auto& d : race.drivers) {
        finishers += d.finish.has_value();
        calls += d.pit.attempts;
        entries += d.pit.entered;
        changes += d.pit.stops;
        rejoins += d.pit.rejoined;
        pitFinish += d.finish.has_value() && d.pit.rejoined > 0;
        cleanFinish += d.cleanFinish;
        miss += d.pit.miss;
        early += d.pit.early;
        unsafe += d.pit.unsafe;
        waited += d.pit.queued > 0. || d.pit.exitWait > .35;
        crashes += d.crash;
        legal += d.classifiedPosition != 0;
        laps += int(d.laps.size());
        walls += d.walls;
        if (d.classifiedPosition && d.laps.size() > 1) flying.insert(flying.end(),d.laps.begin()+1,d.laps.end());
        sum += scoring == TrainingScoring::pace ? merit(d,race.raceCase.generation>firstGeneration) : trainingScore(d,scoring);
    }
    const auto lap = flying.empty() ? Json(nullptr) : Json(round3(median(std::move(flying))));
    return Json::object({{"starts",driversCount},{"finishers",finishers},{"calls",calls},{"entries",entries},{"changes",changes},
        {"rejoins",rejoins},{"pit_finish",pitFinish},{"clean_finish",cleanFinish},{"miss",miss},{"early",early},{"unsafe",unsafe},
        {"crews_waited",waited},{"contacts",race.contacts},{"crashes",crashes},{"invalid",race.invalid},{"legal_finishes",legal},
        {"laps_completed",laps},{"wall_hits",walls},{"average_merit",round3(sum/driversCount)},{"median_flying_lap",lap}});
}

Json Selection::comparison() const
{
    return Json::object({{"matched",matched},{"challenger_gain_s_per_lap",finiteOptional(gain)},{"rule",rule}});
}

Selection select(const RaceResult& incumbent, const RaceResult& challengerRace, TrainingScoring scoring)
{
    require(incumbent.raceCase.json() == challengerRace.raceCase.json() && incumbent.raceCase.generation > firstGeneration,
            "Research candidates require matching G374+ race conditions.");
    Selection result;
    std::vector<double> gains;
    for (int i = 0; i < driversCount; ++i) {
        const auto& a = incumbent.drivers[i];
        const auto& b = challengerRace.drivers[i];
        require(a.number == b.number,"Research results must pair by car number.");
        if (scoring == TrainingScoring::pace && a.classifiedPosition && b.classifiedPosition)
            gains.push_back((*a.finish-*b.finish)/raceRules.laps);
        const double first = trainingScore(a,scoring), second = trainingScore(b,scoring);
        result.drivers[i] = second > first ? 5 : 0;
    }
    if (scoring == TrainingScoring::distanceAndPosition) {
        result.rule = "per-driver";
        return result;
    }
    result.matched = int(gains.size());
    if (!gains.empty()) result.gain = median(std::move(gains));
    const std::array stats{totals(incumbent),totals(challengerRace)};
    auto field = [&](int arm) {
        return std::tuple{stats[arm].at("legal_finishes").as_integer(),-stats[arm].at("crashes").as_integer(),
                          stats[arm].at("average_merit").as_number()};
    };
    result.winner = field(1) > field(0) ? 5 : 0;
    const auto legalA = std::get<0>(field(0)), legalB = std::get<0>(field(1));
    if (std::min(legalA,legalB) < 24 || std::abs(legalA-legalB) > 1 ||
        std::min(std::get<1>(field(0)),std::get<1>(field(1))) < -1 || !result.gain || *result.gain == 0.) return result;
    const auto& fast = stats[*result.gain > 0. ? 1 : 0];
    const auto& slow = stats[*result.gain > 0. ? 0 : 1];
    for (const auto* key : {"contacts","early","unsafe"})
        if (fast.at(key).as_integer() > slow.at(key).as_integer()) return result;
    const auto fastLegal = fast.at("legal_finishes").as_integer(), slowLegal = slow.at("legal_finishes").as_integer();
    if (fast.at("finishers").as_integer()-fastLegal > slow.at("finishers").as_integer()-slowLegal) return result;
    const bool risk = fast.at("crashes").as_integer() > slow.at("crashes").as_integer() || fastLegal < slowLegal;
    if (std::abs(*result.gain) >= (risk ? .50 : .25)) {
        result.rule = risk ? "pace with risk" : "pace";
        result.winner = *result.gain > 0. ? 5 : 0;
    }
    return result;
}

} // namespace df::research
