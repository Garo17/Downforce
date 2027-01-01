#include "academy_internal.hpp"

#include <future>
#include <iomanip>
#include <iostream>
#include <numeric>
#include <set>
#include <sstream>

namespace df::academy {
namespace {

using namespace brain;
constexpr std::array scales{.5f, 1.f, 2.f};
constexpr std::string_view version = "df89-rollout-1";
constexpr std::string_view wallRule = "separate-by-0.50m-v1";
constexpr double crashLimit = .005;

struct CourseIdentity {
    const Course& course;
    const Weights& weights;
    std::string model;

    CourseIdentity(const Course& track, const Weights& base) : course(track), weights(base), model(hashWeights(base)) {}

    Json json() const {
        return Json::object({{"format", version}, {"simulation", simulationVersion}, {"wall_rule", wallRule},
            {"track", course.identity}, {"starting_model", model}});
    }
};

struct Schedule {
    unsigned seed = 0, pairs = 0, laps = 0;
    std::vector<double> rates;

    void check() const {
        require(!rates.empty() && rates.size() <= 10000 && pairs && pairs <= 100 && laps && laps <= 10 &&
                std::uint64_t(seed) + rates.size() * pairs <= std::numeric_limits<unsigned>::max(),
                "Invalid DF-89 training schedule.");
        for (const auto rate : rates) require(rate == 1. || rate == 2., "Use a 1x or 2x steering rate.");
        std::set<Order> orders{standardOrder};
        for (unsigned s = 89001; s <= 89003; ++s) orders.insert(lineup(s));
        for (unsigned s = 89101; s <= 89104; ++s) orders.insert(lineup(s));
        for (unsigned s = seed; s < seed + rates.size() * pairs; ++s)
            require(orders.insert(lineup(s)).second, "A DF-89 practice grid overlaps another training or held-out grid.");
    }

    Json json(const CourseIdentity& course) const {
        auto config = course.json();
        config["seed"] = seed;
        config["pairs"] = pairs;
        config["laps"] = laps;
        config["rates"] = Json::array();
        for (const auto& rate : rates) config["rates"].push_back(rate);
        return config;
    }

    static Schedule load(const Path& folder, const CourseIdentity& course) {
        const auto doc = read_json(folder / "Reinforce.json");
        Schedule result{doc.at("seed").get<unsigned>(), doc.at("pairs").get<unsigned>(),
                        doc.at("laps").get<unsigned>(), {}};
        for (const auto& rate : doc.at("rates").as_array()) result.rates.push_back(rate.as_number());
        result.check();
        require(result.json(course).dump() == doc.dump(), "DF-89 training was run with a different track, physics or model.");
        return result;
    }
};

struct Job {
    Path path;
    Grid grid;
    const Theta* policy = nullptr;
};

struct Evidence {
    Job job;
    std::string model;
    std::string steering;
    std::string split;
    std::string key;
};

Path roundPath(const Path& folder, std::size_t index) {
    return folder / ("Round-" + std::to_string(index + 1));
}

Grid grid(Order order, unsigned laps, double rate) {
    Grid result;
    result.order = order;
    result.laps = laps;
    result.rate = rate;
    return result;
}

Rollout cached(const CourseIdentity& context, const Job& job, bool simulate) {
    const auto policy = hashTheta(*job.policy);
    const auto prefix = context.json();
    if (std::filesystem::exists(job.path)) {
        const auto doc = read_json(job.path);
        require(doc.at("identity").dump() == prefix.dump() && doc.at("policy").as_string() == policy,
                "DF-89 race cache belongs to a different checkpoint: " + job.path.string());
        auto result = Rollout::fromJson(doc.at("race"));
        require(result.grid == job.grid, "DF-89 race cache was recorded on a different grid: " + job.path.string());
        return result;
    }
    require(simulate, "Run DF-89 evaluation before reporting: " + job.path.string());
    const auto result = run(context.course, job.grid, context.weights.playable(job.policy));
    std::filesystem::create_directories(job.path.parent_path());
    write_json_atomic(job.path, Json::object({{"identity", prefix}, {"policy", policy}, {"race", result.json()}}));
    return result;
}

std::vector<Rollout> many(const CourseIdentity& context, const std::vector<Job>& jobs, unsigned workers, bool simulate = true) {
    require(workers > 0 && workers <= 32, "Use between one and 32 academy workers.");
    std::vector<Rollout> result;
    result.reserve(jobs.size());
    const auto take = [&](Rollout race) {
        if (simulate) {
            const auto crashes = std::count_if(race.drivers.begin(), race.drivers.end(), [](const Row& row) { return row.crash; });
            std::cout << jobs[result.size()].path.stem().string() << " return " << race.meanReward() << ", "
                      << race.passes << " passes, " << race.contacts << " contacts, " << crashes << " crashes.\n" << std::flush;
        }
        result.push_back(std::move(race));
    };
    if (workers == 1) {
        for (const auto& job : jobs) take(cached(context, job, simulate));
    } else {
        std::vector<std::future<Rollout>> pending;
        for (std::size_t start = 0; start < jobs.size(); start += workers) {
            pending.clear();
            for (auto i = start; i < std::min(jobs.size(), start + workers); ++i)
                pending.push_back(std::async(std::launch::async, [&, i] { return cached(context, jobs[i], simulate); }));
            for (auto& item : pending) take(item.get());
        }
    }
    return result;
}

Theta shifted(Theta theta, unsigned seed, float sign) {
    const auto perturbation = noise(seed);
    for (std::size_t d = 0; d < nDrivers; ++d)
        for (std::size_t k = 0; k < 2; ++k)
            for (std::size_t j = 0; j < nOutputs; ++j) theta[d][k][j] += sign * perturbation[d][k][j];
    return theta;
}

struct History {
    Theta theta{};
    std::vector<std::pair<Path, Rollout>> races;
};

History rounds(const CourseIdentity& context, const Schedule& config, const Path& folder,
               unsigned workers, bool simulate) {
    History history;
    for (std::size_t round = 0; round < config.rates.size(); ++round) {
        const auto path = roundPath(folder, round);
        const auto first = config.seed + static_cast<unsigned>(round) * config.pairs;
        std::vector<Theta> policies;
        std::vector<Job> jobs;
        policies.reserve(2 * config.pairs);
        jobs.reserve(2 * config.pairs);
        if (simulate) std::cout << "DF-89 training round " << round + 1 << '/' << config.rates.size() << '\n' << std::flush;
        for (unsigned seed = first; seed < first + config.pairs; ++seed) {
            const auto shuffled = grid(lineup(seed), config.laps, config.rates[round]);
            for (const float sign : {1.f, -1.f}) {
                const auto name = "race-" + std::to_string(seed) + (sign > 0 ? "-positive.json" : "-negative.json");
                jobs.push_back({path / name, shuffled, &policies.emplace_back(shifted(history.theta, seed, sign))});
            }
        }
        auto results = many(context, jobs, workers, simulate);
        std::vector<Pair> pairs;
        for (std::size_t i = 0; i < results.size(); i += 2)
            pairs.push_back({first + static_cast<unsigned>(i / 2), results[i], results[i+1]});
        const auto before = hashTheta(history.theta);
        history.theta = update(history.theta, pairs);
        const auto thetaFile = path / "Readout.npz";
        const auto commitFile = path / "Round.json";
        static_assert(sizeof(Theta) == nDrivers * 2 * nOutputs * sizeof(float));
        const auto flat = [](const Theta& data) {
            std::array<float, nDrivers * 2 * nOutputs> result{};
            std::memcpy(result.data(), &data, sizeof(data));
            return result;
        };
        const auto values = flat(history.theta);
        const auto commit = Json::object({{"round", round + 1}, {"seed", first}, {"pairs", config.pairs},
            {"prior", before}, {"next", hashTheta(history.theta)}, {"rate", config.rates[round]}});
        if (std::filesystem::exists(commitFile)) {
            require(read_json(commitFile).dump() == commit.dump(), "DF-89 round commit does not match the paired evidence.");
            const auto prior = npz::read(thetaFile).at("theta").values<float>({nDrivers, 2, nOutputs});
            require(std::equal(prior.begin(), prior.end(), values.begin()), "DF-89 readout checkpoint is inconsistent.");
        } else {
            require(simulate, "The last DF-89 training round has not finished.");
            replace(thetaFile, [&](const Path& pending) {
                npz::write(pending, {{"theta", npz::Array::make<float>({nDrivers, 2, nOutputs}, values)}});
            });
            write_json_atomic(commitFile, commit);
        }
        for (std::size_t i = 0; i < results.size(); ++i)
            history.races.emplace_back(jobs[i].path, std::move(results[i]));
    }
    return history;
}

std::string stepName(float scale) {
    return scale == .5f ? "step-0.5" : scale == 1.f ? "step-1.0" : "step-2.0";
}

std::vector<std::pair<std::string, Grid>> heldOut(std::string_view split, double rate) {
    std::vector<std::pair<std::string, Grid>> results;
    if (split == "validation") {
        for (unsigned seed = 89001; seed <= 89003; ++seed)
            results.emplace_back(std::to_string(seed), grid(lineup(seed), 2, rate));
    } else {
        require(split == "test", "Unknown DF-89 evaluation split.");
        results.emplace_back("standard", grid(standardOrder, 3, rate));
        for (unsigned seed = 89101; seed <= 89104; ++seed)
            results.emplace_back(std::to_string(seed), grid(lineup(seed), 3, rate));
    }
    return results;
}

void append(std::vector<Job>& jobs, const Path& folder, const Theta& theta, std::string_view split, double rate) {
    for (const auto& [key, cases] : heldOut(split, rate))
        jobs.push_back({folder / (std::string(split) + "-" + key + ".json"), cases, &theta});
}

std::vector<int> reductions(std::span<const int> reduced) {
    std::set<int> unique(reduced.begin(), reduced.end());
    for (const auto number : unique)
        require(number >= firstNumber && number < firstNumber + static_cast<int>(nDrivers), "Unknown car in DF-89 reductions.");
    return {unique.begin(), unique.end()};
}

std::string selectedName(float factor, std::span<const int> reduced) {
    auto name = stepName(factor);
    for (const auto car : reduced) name += "-reduce-" + std::to_string(car);
    return name;
}

struct Selection {
    float factor = 0.f;
    std::vector<int> reduced;
    Json score;

    Json json() const {
        Json list = Json::array();
        for (const auto car : reduced) list.push_back(car);
        return Json::object({{"scale", double(factor)}, {"reduced", std::move(list)}, {"validation_returns", score}});
    }
};

Selection selectPolicy(const CourseIdentity& context, const Path& folder, const Theta& theta,
                       std::span<const int> reduced, unsigned workers, bool simulate) {
    Selection result;
    result.reduced = reductions(reduced);
    result.score = Json::object();
    std::array<Theta, scales.size()> policies;
    std::vector<Job> validation;
    for (std::size_t i = 0; i < scales.size(); ++i) {
        policies[i] = scaled(theta, scales[i]);
        append(validation, folder / stepName(scales[i]), policies[i], "validation", 2.);
    }
    const auto results = many(context, validation, workers, simulate);
    const auto decision = chooseOnValidation(results, heldOut("validation", 2.).size());
    for (std::size_t i = 0; i < scales.size(); ++i) {
        const auto variant = stepName(scales[i]);
        result.score[variant] = decision.scores[i] ? Json(*decision.scores[i]) : Json();
    }
    if (decision.winner) result.factor = scales[*decision.winner];
    if (!result.factor && simulate) write_json_atomic(folder / "Validation failure.json", result.json());
    require(result.factor > 0.f, "No DF-89 candidate completed every validation lap without a crash or invalid lap.");
    return result;
}

std::vector<Evidence> comparisons(const Path& folder, const Theta& base, const Theta& theta,
                                  const Selection& choice) {
    std::vector<Evidence> output;
    const auto name = selectedName(choice.factor, choice.reduced);
    for (auto split : {"validation", "test"}) {
        for (const double rate : {2., 1.}) {
            if (rate == 1. && std::string_view(split) == "validation") continue;
            const auto steering = rate == 2. ? "2x" : "1x";
            const auto original = rate == 2. ? "base-2x" : "base";
            const auto selected = rate == 2. ? name : name + "-1x";
            for (const auto& [key, layout] : heldOut(split, rate)) {
                const auto filename = std::string(split) + "-" + key + ".json";
                output.push_back({{folder / original / filename, layout, &base}, "Original", steering, split, key});
                output.push_back({{folder / selected / filename, layout, &theta}, "RL", steering, split, key});
            }
        }
    }
    return output;
}

std::vector<Job> replays(const Path& folder, const History& history, const Selection& choice, const Theta& theta) {
    std::vector<Job> jobs;
    for (const auto& [path, race] : history.races) {
        if (std::none_of(race.drivers.begin(), race.drivers.end(), [](const auto& row) { return row.crash; })) continue;
        const auto name = selectedName(choice.factor, choice.reduced);
        const auto filename = "replay-" + path.filename().string();
        jobs.push_back({folder / name / filename, grid(race.grid.order, race.grid.laps, 2.), &theta});
    }
    return jobs;
}

struct Total {
    unsigned starts = 0, laps = 0, crashes = 0, dnf = 0, decisions = 0, passes = 0, lost = 0;
    unsigned defences = 0, contacts = 0, walls = 0, slides = 0, caught = 0, races = 0;
    double time = 0., reward = 0.;

    void consume(const Row& row, unsigned goal) {
        starts += std::min(goal, row.laps + 1);
        laps += row.laps;
        crashes += row.crash;
        dnf += row.laps != goal;
        decisions += row.decisions;
        passes += row.passes;
        lost += row.lost;
        defences += row.defences;
        contacts += row.contacts;
        walls += row.walls;
        slides += row.slides;
        caught += row.caught;
        time += row.time;
        reward += row.reward(goal);
        ++races;
    }

    double crashRate() const { return starts ? double(crashes) / starts : 0.; }

    void csv(std::ostream& out, int number) const {
        out << number << ',' << starts << ',' << laps << ',' << crashes << ',' << crashRate() << ',' << crashLimit << ','
            << (crashRate() > crashLimit) << ',' << dnf << ',' << decisions << ',' << passes << ',' << lost << ','
            << defences << ',' << contacts << ',' << walls << ',' << slides << ',' << caught << ',';
        if (!dnf && races) out << time / races;
        out << ',' << (races ? reward / races : 0.) << '\n';
    }
};

using Totals = std::array<Total, nDrivers>;
constexpr auto headings = "Car,Laps started,Laps completed,Crashes,Crash rate,Limit,Over limit,DNFs,Decisions,Passes,"
                          "Passed by rivals,Defences,Contacts,Wall touches,Slides,Recovered within 1s,Mean finish time (s),Mean return\n";

void sum(Totals& totals, const Rollout& result) {
    for (std::size_t i = 0; i < nDrivers; ++i) totals[i].consume(result.drivers[i], result.grid.laps);
}

void csv(std::ostream& out, const Totals& drivers, std::string_view prefix = {}) {
    for (std::size_t i = 0; i < nDrivers; ++i) {
        out << prefix;
        drivers[i].csv(out, firstNumber + static_cast<int>(i));
    }
}

} // namespace

ValidationChoice chooseOnValidation(std::span<const Rollout> races, std::size_t grids) {
    require(grids && !races.empty() && races.size() % grids == 0, "Every DF-89 candidate needs the same validation grids.");
    ValidationChoice result;
    result.scores.resize(races.size() / grids);
    for (std::size_t i = 0; i < result.scores.size(); ++i) {
        const auto candidate = races.subspan(i * grids, grids);
        double score = 0.;
        bool eligible = true;
        for (std::size_t g = 0; g < grids; ++g) {
            require(candidate[g].grid == races[g].grid, "Mismatched DF-89 validation grids.");
            eligible &= candidate[g].clean();
            score += candidate[g].meanReward();
        }
        if (!eligible) continue;
        score /= static_cast<double>(grids);
        result.scores[i] = score;
        if (!result.winner || score > *result.scores[*result.winner]) result.winner = i;
    }
    return result;
}

void reinforce(const Course& course, const Weights& weights, const ReinforceOptions& options) {
    const CourseIdentity context(course, weights);
    const Schedule schedule{options.seed, options.pairs, options.laps, options.rates};
    schedule.check();
    const RunLock lock(options.folder);
    const auto configFile = options.folder / "Reinforce.json";
    if (std::filesystem::exists(configFile)) {
        const auto old = Schedule::load(options.folder, context);
        require(old.seed == schedule.seed && old.pairs == schedule.pairs && old.laps == schedule.laps &&
                old.rates.size() <= schedule.rates.size() && std::equal(old.rates.begin(), old.rates.end(), schedule.rates.begin()),
                "Resume with the original DF-89 training schedule or append new rounds.");
    } else {
        require(!std::filesystem::exists(roundPath(options.folder, 0)), "The DF-89 training identity is missing.");
    }
    write_json_atomic(configFile, schedule.json(context));
    const auto history = rounds(context, schedule, options.folder, options.workers, true);
    std::cout << "Completed " << history.races.size() << " matched DF-89 rollouts.\n";
}

void evaluate(const Course& course, const Weights& weights, const Path& folder,
              bool select, std::string_view split, std::span<const int> reduced, unsigned workers) {
    const CourseIdentity context(course, weights);
    const RunLock lock(folder);
    const Theta base{};
    std::vector<Job> jobs;
    if (!select) {
        require(reduced.empty(), "Driver reductions require a trained DF-89 checkpoint.");
        if (split.empty() || split == "validation") append(jobs, folder / "base-2x", base, "validation", 2.);
        if (split.empty() || split == "test") append(jobs, folder / "base-2x", base, "test", 2.);
        require(!jobs.empty(), "Choose validation or test for DF-89 baseline evaluation.");
        (void)many(context, jobs, workers);
        return;
    }
    require(split.empty(), "Selection starts with validation and runs held-out comparison grids afterward.");
    const auto schedule = Schedule::load(folder, context);
    const auto history = rounds(context, schedule, folder, workers, false);
    const auto output = roundPath(folder, schedule.rates.size() - 1) / "Evaluation";
    const auto choice = selectPolicy(context, output, history.theta, reduced, workers, true);
    const auto theta = scaled(history.theta, choice.factor, choice.reduced);
    auto chosen = choice.json();
    chosen["checkpoint"] = hashTheta(history.theta);
    chosen["policy"] = hashTheta(theta);
    write_json_atomic(folder / "Selection.json", chosen);
    std::cout << "Selected validation scale " << choice.factor << '\n' << std::flush;
    for (const auto& item : comparisons(output, base, theta, choice)) jobs.push_back(item.job);
    for (const auto& item : replays(output, history, choice, theta)) jobs.push_back(item);
    (void)many(context, jobs, workers);
}

void report(const Course& course, const Weights& weights, const Path& folder,
            const Path& destination, const Path& exportFile) {
    const CourseIdentity context(course, weights);
    const RunLock lock(folder);
    const auto schedule = Schedule::load(folder, context);
    const auto history = rounds(context, schedule, folder, 1, false);
    const auto evaluations = roundPath(folder, schedule.rates.size() - 1) / "Evaluation";
    const auto selected = read_json(folder / "Selection.json");
    std::vector<int> reduced;
    for (const auto& value : selected.at("reduced").as_array()) reduced.push_back(value.get<int>());
    const auto choice = selectPolicy(context, evaluations, history.theta, reduced, 1, false);
    const auto theta = scaled(history.theta, choice.factor, choice.reduced);
    auto expected = choice.json();
    expected["checkpoint"] = hashTheta(history.theta);
    expected["policy"] = hashTheta(theta);
    require(selected.dump() == expected.dump(), "DF-89 selection does not match its training and validation evidence.");

    Totals training;
    for (const auto& [path, race] : history.races) sum(training, race);
    const auto minLaps = std::min_element(training.begin(), training.end(), [](const auto& a, const auto& b) { return a.laps < b.laps; })->laps;
    bool ok = minLaps >= 100;
    std::ostringstream trainingCsv, comparisonCsv, incidentsCsv;
    const auto stream = [](std::ostringstream& out) -> auto& { return out << std::setprecision(10); };
    stream(trainingCsv) << headings;
    csv(trainingCsv, training);
    stream(comparisonCsv) << "Set,Grid,Model,Steering rate,Laps,Mean finish time (s),Passes,Contacts,Crashes,DNFs,Invalid laps,Mean return\n";
    stream(incidentsCsv) << "Training race,Car,Slot,Training crash,Replay laps,Replay contacts,Replay crash\n";

    const Theta base{};
    std::map<std::tuple<std::string, std::string, std::string>, Totals> totals;
    for (const auto& entry : comparisons(evaluations, base, theta, choice)) {
        const auto race = cached(context, entry.job, false);
        sum(totals[{entry.split, entry.model, entry.steering}], race);
        const auto laps = race.grid.laps;
        const auto dnf = std::count_if(race.drivers.begin(), race.drivers.end(), [=](const Row& r) { return r.laps < laps; });
        const auto crashes = std::count_if(race.drivers.begin(), race.drivers.end(), [](const Row& r) { return r.crash; });
        const auto time = std::accumulate(race.drivers.begin(), race.drivers.end(), 0., [](double seconds, const Row& r) { return seconds + r.time; });
        comparisonCsv << entry.split << ',' << entry.key << ',' << entry.model << ',' << entry.steering << ',' << laps << ',';
        if (!dnf) comparisonCsv << time / nDrivers;
        comparisonCsv << ',' << race.passes << ',' << race.contacts << ',' << crashes << ',' << dnf << ','
                      << race.invalid << ',' << race.meanReward() << '\n';
        if (entry.model == "RL" && entry.steering == "2x") ok &= !dnf && !race.invalid;
    }
    std::filesystem::create_directories(destination);
    for (const auto& split : {"validation", "test"}) {
        std::ostringstream byDriver;
        stream(byDriver) << "Model,Steering rate," << headings;
        for (const auto& [group, drivers] : totals) {
            const auto& [set, tag, rate] = group;
            if (set != split) continue;
            if (tag == "RL" && rate == "2x") {
                for (const auto& driver : drivers) ok &= driver.crashRate() <= crashLimit;
            }
            csv(byDriver, drivers, tag + ',' + rate + ',');
        }
        const auto score = [&](const std::string& tag) {
            const auto& rows = totals.at({split, tag, "2x"});
            return std::accumulate(rows.begin(), rows.end(), 0., [](double score, const Total& row) { return score + row.reward / row.races; }) / nDrivers;
        };
        ok &= score("RL") > score("Original");
        const auto name = split == std::string_view("validation") ? "Validation by driver.csv" : "Test by driver.csv";
        write_file_atomic(destination / name, byDriver.str());
    }
    const auto reruns = replays(evaluations, history, choice, theta);
    for (const auto& job : reruns) {
        const auto race = cached(context, job, false);
        ok &= race.clean();
        const auto filename = job.path.filename().string().substr(7);
        const auto original = std::find_if(history.races.begin(), history.races.end(), [&](const auto& item) {
            return item.first.filename().string() == filename;
        });
        require(original != history.races.end(), "Missing original DF-89 training incident.");
        for (std::size_t i = 0; i < nDrivers; ++i) {
            const auto& row = race.drivers[i];
            incidentsCsv << filename << ',' << row.number << ',' << row.slot << ',' << original->second.drivers[i].crash
                         << ',' << row.laps << ',' << row.contacts << ',' << row.crash << '\n';
        }
    }
    write_file_atomic(destination / "Training.csv", trainingCsv.str());
    write_file_atomic(destination / "Race comparison.csv", comparisonCsv.str());
    write_file_atomic(destination / "Incident replays.csv", incidentsCsv.str());
    write_json_atomic(destination / "Summary.json", Json::object({{"eligible", ok}, {"minimum_training_laps", minLaps},
         {"training_races", history.races.size()}, {"selection", selected}}));
    std::cout << "DF-89 report completed. Training minimum " << minLaps << " laps, export "
              << (ok ? "eligible" : "ineligible") << ".\n";
    if (!exportFile.empty()) {
        require(ok, "The selected readout did not meet DF-89 export requirements.");
        require(exportFile.extension() == ".dfai" && !std::filesystem::exists(exportFile),
                "Use a new .dfai path for a verified readout export.");
        const auto model = weights.playable(&theta);
        replace(exportFile, [&](const Path& pending) { model.save(pending); });
    }
}

} // namespace df::academy
