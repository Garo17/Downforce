#include "academy_internal.hpp"

#include "collision.hpp"
#include "grid_driver.hpp"
#include "research_rng.hpp"

#include <iostream>
#include <numeric>
#include <set>
#include <sstream>

namespace df::academy {
namespace {

using namespace brain;
constexpr unsigned ticksPerDecision = 4;
constexpr double carLength = 4.6;
constexpr double incidentGap = .35;
constexpr double wallClearance = .5;
constexpr double hardCrash = 20.;
constexpr unsigned strandTicks = 1200;

Race makeRace(const Course& course, const Grid& grid, brain::Model model, bool recurrent) {
    checkOrder(grid.order);
    require(grid.laps > 0 && grid.laps <= 10 && (grid.rate == 1. || grid.rate == 2.) &&
            (!grid.delay || *grid.delay <= 24), "Invalid DF-89 grid settings.");
    require(course.specialists && course.specialists->controls && course.specialists->adelaide &&
            course.specialists->adelaide->circuit, "The DF-89 academy needs the mapped Adelaide circuit.");
    model.controls = course.specialists->controls;
    model.adelaide = course.specialists->adelaide;
    RaceSettings settings;
    settings.grid.assign(grid.order.begin(), grid.order.end());
    settings.steeringRate = grid.rate;
    settings.delayTicks = grid.delay;
    settings.variationSeed = grid.variation;
    settings.driverRng = grid.driverRng;
    settings.recoverStalled = false;
    settings.recurrent = recurrent;
    auto result = Race(course.nodes, static_cast<int>(nDrivers), static_cast<int>(grid.laps),
                       std::make_shared<Model>(std::move(model)), std::move(settings));
    require(result.gridField() != nullptr, "The original DF-89 controllers did not attach to the race.");
    return result;
}

struct Status {
    bool wall = false;
    double landmark = 0, slideStart = 0;
    unsigned moved = 0, eventCount = 0;
    bool sliding = false;
};

bool active(const Car& car) {
    return !car.finished && !car.retired;
}

void observeSlide(const Race& race, std::size_t i, Status& status, Row& row) {
    const auto& obs = race.gridField()->observation(i);
    const auto side = std::abs(obs.instruments[1] * 4.);
    const auto incidents = row.contacts + row.walls;
    if (obs.speed > 12. && side > .105 * obs.speed) {
        if (!status.sliding) {
            status.slideStart = race.elapsed;
            status.eventCount = incidents;
            status.sliding = true;
            ++row.slides;
        }
    } else if (status.sliding && side < .06 * std::max(1., obs.speed)) {
        if (obs.speed > 12. && race.elapsed - status.slideStart < 1. && status.eventCount == incidents)
            ++row.caught;
        status.sliding = false;
    }
    if (status.sliding) row.slideSeconds += ticksPerDecision * tickSeconds;
}

bool observeTerminal(Race& race, std::size_t i, Status& status, Row& row) {
    auto& car = race.cars[i];
    if (car.impact >= hardCrash) {
        row.crash = true;
        row.reason = car.impactAlong < -.65 && car.impact >= 23. ? "Engine failure" : "Accident";
    } else if (car.finished) {
        return true;
    } else if (race.ticks() - status.moved >= strandTicks) {
        row.reason = "Stranded";
    } else {
        if (race.ticks() % ticksPerDecision == 1 && race.progress(i) >= status.landmark + carLength) {
            status.landmark = race.progress(i);
            status.moved = race.ticks();
        }
        return false;
    }
    race.retire(i);
    return true;
}

Order classification(const Race& race, const Rollout& result) {
    Order indices;
    std::iota(indices.begin(), indices.end(), 0);
    std::stable_sort(indices.begin(), indices.end(), [&](int a, int b) {
        const auto& left = race.cars[a];
        const auto& right = race.cars[b];
        const bool finishedLeft = left.finished && !result.drivers[a].crash;
        const bool finishedRight = right.finished && !result.drivers[b].crash;
        if (finishedLeft != finishedRight) return finishedLeft;
        if (finishedLeft) return race.finishTime(a) < race.finishTime(b);
        const bool retiredLeft = left.retired || result.drivers[a].crash;
        const bool retiredRight = right.retired || result.drivers[b].crash;
        if (retiredLeft != retiredRight) return !retiredLeft;
        return race.progress(a) > race.progress(b);
    });
    return indices;
}

template<class T> Json array(std::span<const T> data) {
    Json::Array result;
    result.reserve(data.size());
    for (const auto value : data) result.emplace_back(value);
    return Json::array(std::move(result));
}

} // namespace

Order lineup(std::uint32_t seed) {
    // The legacy grid uses NumPy's SeedSequence/PCG64 and bounded shuffle.
    // The underlying random stream is shared with the five-lap experiments.
    research::EvolutionStream random(seed);
    auto order = standardOrder;
    for (std::size_t n = order.size() - 1; n > 0; --n)
        std::swap(order[n], order[random.interval(static_cast<unsigned>(n))]);
    return order;
}

Theta noise(std::uint32_t seed) {
    const std::array entropy{seed, 89u};
    research::EvolutionStream random(entropy);
    Theta theta{};
    for (auto& controller : theta)
        for (auto& parameter : controller)
            for (auto& value : parameter) value = static_cast<float>(std::clamp(random.normal<double>(), -2., 2.));
    return theta;
}

Practice collect(const Course& course, const Grid& grid, const Weights* teacher) {
    auto race = makeRace(course, grid, teacher ? teacher->playable(nullptr, true) : *course.specialists, teacher != nullptr);
    const auto& field = *race.gridField();
    Practice output;
    output.order = grid.order;
    output.planChannels = teacher ? teacher->outputs : 0;
    for (std::size_t i = 0; i < nDrivers; ++i) output.delays[i] = field.pilot(i).delay;
    const auto limit = 150. * grid.laps;
    bool finished = false;
    while (!finished && race.elapsed < limit) {
        std::array<int, nDrivers> gears{};
        for (std::size_t i = 0; i < nDrivers; ++i) gears[i] = race.cars[i].gear;
        for (unsigned t = 0; t < ticksPerDecision; ++t) {
            std::array<bool, nDrivers> wasRacing{};
            for (std::size_t i = 0; i < nDrivers; ++i) wasRacing[i] = active(race.cars[i]);
            race.step({}, true);
            for (std::size_t i = 0; i < nDrivers; ++i) {
                const auto& car = race.cars[i];
                require(std::isfinite(car.speed) && std::isfinite(car.trackDistance), "Non-finite DF-89 practice telemetry.");
                if (car.retired || car.invalidLaps || (wasRacing[i] && car.impact >= hardCrash))
                    throw std::runtime_error("Practice interrupted at " + std::to_string(race.elapsed) +
                                             " seconds for car " + std::to_string(car.number));
            }
        }
        for (std::size_t i = 0; i < nDrivers; ++i) {
            const auto& pilot = field.pilot(i);
            const auto& act = pilot.request;
            const auto& car = race.cars[i];
            const auto& obs = field.observation(i);
            const auto rivalGap = pilot.rival < 0 ? 0. :
                std::remainder(field.observation(i, pilot.rival).station - obs.station, double(field.road().points.size()));
            output.observations.push_back(pilot.sensors);
            output.actions.push_back({static_cast<float>(act.gas), static_cast<float>(act.brake), static_cast<float>(act.steer),
                static_cast<float>(car.gear - gears[i]), static_cast<float>(pilot.offset), static_cast<float>(pilot.lane),
                static_cast<float>(pilot.check), static_cast<float>(pilot.queue), static_cast<float>(rivalGap)});
            if (teacher) output.plans.insert(output.plans.end(), pilot.intent.begin(), pilot.intent.begin() + output.planChannels);
            if (car.finished && !output.lengths[i]) {
                output.lengths[i] = static_cast<std::size_t>(race.finishTime(i) / (ticksPerDecision * tickSeconds));
            }
        }
        finished = std::all_of(race.cars.begin(), race.cars.end(), [](const Car& car) { return car.finished; });
        if (output.frames() % 900 == 0) std::cout << race.elapsed << " simulated practice seconds\n" << std::flush;
    }
    if (!finished) {
        std::ostringstream message;
        message << "DF-89 practice timed out at " << race.elapsed << "s. Unfinished cars";
        for (std::size_t i = 0; i < nDrivers; ++i) {
            const auto& car = race.cars[i];
            if (!car.finished)
                message << ' ' << car.number << " (lap " << car.lap << ", " << race.progress(i)
                        << " m, " << car.speed << " m/s)";
        }
        if (!teacher && !grid.delay) message << ". Use --observation-ms 100 or supply a recurrent --teacher.";
        throw std::runtime_error(message.str());
    }
    return output;
}

double Row::reward(unsigned goal) const {
    const double loss = .10 * slideSeconds + .25 * (double(slides) - caught);
    return 95. * goal - time + .40 * (double(passes) - lost) + .10 * defences - loss
           - 1.75 * contacts - 4. * walls - 20. * (double(goal) - laps) - 30. * crash;
}

double Rollout::meanReward() const {
    double total = 0.;
    for (const auto& row : drivers) total += row.reward(grid.laps);
    return total / drivers.size();
}

bool Rollout::clean() const {
    return invalid == 0 && std::all_of(drivers.begin(), drivers.end(), [&](const auto& row) {
        return !row.crash && row.laps == grid.laps;
    });
}

Rollout run(const Course& course, const Grid& grid, brain::Model model) {
    auto race = makeRace(course, grid, std::move(model), true);
    const auto& field = *race.gridField();
    const auto& circuit = *race.settings().track->circuit;
    Rollout result;
    result.grid = grid;
    std::array<Status, nDrivers> status{};
    std::array<std::array<bool, nDrivers>, nDrivers> ahead{};
    std::array<std::array<double, nDrivers>, nDrivers> latestContact{};
    std::array<int, nDrivers> duels;
    duels.fill(-1);
    for (std::size_t i = 0; i < nDrivers; ++i) {
        auto& row = result.drivers[i];
        row.number = race.cars[i].number;
        row.slot = race.cars[i].position;
        status[i].landmark = race.progress(i);
        latestContact[i].fill(-1.);
        for (std::size_t j = 0; j < nDrivers; ++j) ahead[i][j] = race.cars[i].position > race.cars[j].position;
    }

    auto pending = nDrivers;
    while (pending && race.elapsed < 145. * grid.laps + 25.) {
        std::array<bool, nDrivers> wasRacing{};
        for (std::size_t i = 0; i < nDrivers; ++i) wasRacing[i] = active(race.cars[i]);
        race.step({}, true);
        for (auto [a, b] : race.contactsThisTick()) {
            auto& latest = latestContact[a][b];
            if (race.elapsed - latest > incidentGap) {
                ++result.contacts;
                if (wasRacing[a]) ++result.drivers[a].contacts;
                if (wasRacing[b]) ++result.drivers[b].contacts;
            }
            latest = race.elapsed;
        }
        const bool decision = race.ticks() % ticksPerDecision == 1;
        for (std::size_t i = 0; i < nDrivers; ++i) {
            const auto& car = race.cars[i];
            if (!wasRacing[i]) continue;
            require(std::isfinite(car.speed) && std::isfinite(car.trackDistance), "Non-finite DF-89 evaluation telemetry.");
            auto& row = result.drivers[i];
            auto& state = status[i];
            if (car.wallContact) {
                if (!state.wall) ++row.walls;
                state.wall = true;
            } else if (state.wall && collision::clear(circuit, car, wallClearance)) {
                state.wall = false;
            }
            row.invalid = car.invalidLaps;
            const bool terminal = observeTerminal(race, i, state, row);
            if (!row.crash) {
                row.laps = car.finished ? grid.laps : static_cast<unsigned>(car.lap - 1);
                if (row.laps > row.lapTimes.size()) row.lapTimes.push_back(car.last);
            }
            if (terminal) {
                --pending;
                continue;
            }
            if (decision) {
                ++row.decisions;
                observeSlide(race, i, state, row);
            }
        }
        if (!decision) continue;
        for (std::size_t i = 0; i < nDrivers; ++i) {
            const int old = duels[i];
            duels[i] = field.pilot(i).rival;
            if (!active(race.cars[i])) continue;
            const auto progress = race.progress(i);
            if (old >= 0 && duels[i] < 0 && active(race.cars[old]) && race.progress(old) - progress > carLength)
                ++result.drivers[old].defences;
            for (std::size_t j = 0; j < nDrivers; ++j) {
                if (ahead[i][j] && active(race.cars[j]) && progress - race.progress(j) >= carLength) {
                    ahead[i][j] = false;
                    ahead[j][i] = true;
                    ++result.drivers[i].passes;
                    ++result.drivers[j].lost;
                    ++result.passes;
                }
            }
        }
    }
    const auto order = classification(race, result);
    for (std::size_t place = 0; place < order.size(); ++place) {
        const auto i = order[place];
        auto& row = result.drivers[i];
        row.position = static_cast<int>(place + 1);
        row.time = race.cars[i].finished && !row.crash ? race.finishTime(i) : 145. * grid.laps;
        if (row.reason.empty() && !race.cars[i].finished) row.reason = "Time limit";
        result.invalid += row.invalid;
    }
    return result;
}

Json Rollout::json() const {
    Json rows = Json::array();
    for (const auto& row : drivers) {
        rows.push_back(Json::object({{"number", row.number}, {"slot", row.slot}, {"position", row.position},
            {"laps", row.laps}, {"passes", row.passes}, {"lost", row.lost}, {"defences", row.defences},
            {"contacts", row.contacts}, {"walls", row.walls}, {"slides", row.slides}, {"caught", row.caught},
            {"decisions", row.decisions}, {"invalid", row.invalid}, {"crash", row.crash}, {"time", row.time},
            {"slide_s", row.slideSeconds}, {"reason", row.reason}, {"times", array(std::span(row.lapTimes))},
            {"reward", row.reward(grid.laps)}}));
    }
    auto doc = Json::object({{"grid", array(std::span<const int>(grid.order))}, {"laps", grid.laps}, {"rate", grid.rate},
        {"delay", grid.delay ? Json(*grid.delay) : Json()}, {"variation", grid.variation ? Json(*grid.variation) : Json()},
        {"drivers", std::move(rows)}, {"contacts", contacts}, {"passes", passes}, {"invalid", invalid}});
    if (grid.variation && grid.driverRng==DriverRng::lehmer) doc["driver_rng"]="randomlehmer-1";
    return doc;
}

Rollout Rollout::fromJson(const Json& doc) {
    Rollout result;
    const auto& order = doc.at("grid").as_array();
    require(order.size() == nDrivers, "Wrong DF-89 result grid.");
    for (std::size_t i = 0; i < nDrivers; ++i) result.grid.order[i] = order[i].get<int>();
    checkOrder(result.grid.order);
    result.grid.laps = doc.at("laps").get<unsigned>();
    result.grid.rate = doc.at("rate").as_number();
    if (!doc.at("delay").is_null()) result.grid.delay = doc.at("delay").get<unsigned>();
    if (!doc.at("variation").is_null()) {
        result.grid.variation = doc.at("variation").get<unsigned>();
        if (const auto* rng=doc.find("driver_rng"))
            require(rng->as_string()=="randomlehmer-1","Unknown DF-89 driver RNG.");
        else result.grid.driverRng=DriverRng::legacy;
    }
    require(result.grid.laps && result.grid.laps <= 10 && (result.grid.rate == 1. || result.grid.rate == 2.) &&
            (!result.grid.delay || *result.grid.delay <= 24), "Invalid settings in DF-89 result.");
    const auto& rows = doc.at("drivers").as_array();
    require(rows.size() == nDrivers, "Wrong driver count in DF-89 result.");
    std::array<bool, nDrivers> positions{};
    for (std::size_t i = 0; i < nDrivers; ++i) {
        auto& row = result.drivers[i];
        const auto& saved = rows[i];
        row.number = saved.at("number").get<int>();
        row.slot = saved.at("slot").get<int>();
        row.position = saved.at("position").get<int>();
        require(row.number == firstNumber + static_cast<int>(i) && row.slot >= 1 && row.slot <= static_cast<int>(nDrivers) &&
                result.grid.order[row.slot - 1] == row.number && row.position >= 1 && row.position <= static_cast<int>(nDrivers) &&
                !positions[row.position - 1], "Wrong driver, slot or race classification in DF-89 result.");
        positions[row.position - 1] = true;
        row.laps = saved.at("laps").get<unsigned>();
        row.passes = saved.at("passes").get<unsigned>();
        row.lost = saved.at("lost").get<unsigned>();
        row.defences = saved.at("defences").get<unsigned>();
        row.contacts = saved.at("contacts").get<unsigned>();
        row.walls = saved.at("walls").get<unsigned>();
        row.slides = saved.at("slides").get<unsigned>();
        row.caught = saved.at("caught").get<unsigned>();
        row.decisions = saved.at("decisions").get<unsigned>();
        row.invalid = saved.at("invalid").get<unsigned>();
        row.crash = saved.at("crash").as_bool();
        row.time = saved.at("time").as_number();
        row.slideSeconds = saved.at("slide_s").as_number();
        row.reason = saved.at("reason").as_string();
        for (const auto& time : saved.at("times").as_array()) row.lapTimes.push_back(time.as_number());
        require(row.laps == row.lapTimes.size() && row.laps <= result.grid.laps &&
                row.time > 0 && row.slideSeconds >= 0 && row.caught <= row.slides &&
                saved.at("reward").as_number() == row.reward(result.grid.laps) &&
                std::all_of(row.lapTimes.begin(), row.lapTimes.end(), [](double time) { return time > 0; }),
                "Invalid DF-89 race statistics.");
    }
    result.contacts = doc.at("contacts").get<unsigned>();
    result.passes = doc.at("passes").get<unsigned>();
    result.invalid = doc.at("invalid").get<unsigned>();
    unsigned passes = 0, lost = 0, invalid = 0;
    for (const auto& row : result.drivers) { passes += row.passes; lost += row.lost; invalid += row.invalid; }
    require(result.passes == passes && passes == lost && result.invalid == invalid, "Inconsistent DF-89 race totals.");
    return result;
}

Theta update(const Theta& theta, std::span<const Pair> pairs, float rate) {
    require(!pairs.empty() && std::isfinite(rate) && rate > 0, "Invalid DF-89 policy update.");
    std::array<std::array<std::array<double, nOutputs>, 2>, nDrivers> changes{};
    for (const auto& pair : pairs) {
        const auto& pos = pair.positive;
        const auto& neg = pair.negative;
        require(pos.grid == neg.grid && pos.grid.order == lineup(pair.seed), "DF-89 reinforcement requires matched starting grids.");
        const auto sample = noise(pair.seed);
        for (std::size_t d = 0; d < nDrivers; ++d) {
            const auto advantage = std::tanh((pos.drivers[d].reward(pos.grid.laps) - neg.drivers[d].reward(pos.grid.laps)) / 1.5);
            for (std::size_t k = 0; k < 2; ++k)
                for (std::size_t i = 0; i < nOutputs; ++i) changes[d][k][i] += advantage * sample[d][k][i];
        }
    }
    auto result = theta;
    for (std::size_t d = 0; d < nDrivers; ++d)
        for (std::size_t k = 0; k < 2; ++k)
            for (std::size_t i = 0; i < nOutputs; ++i) {
                const double value = result[d][k][i] + rate * changes[d][k][i] / static_cast<double>(pairs.size());
                require(std::isfinite(value), "Non-finite DF-89 readout update.");
                result[d][k][i] = static_cast<float>(std::clamp(value, -1.5, 1.5));
            }
    return result;
}

Theta scaled(const Theta& theta, float factor, std::span<const int> reduced) {
    require(std::isfinite(factor) && factor > 0, "Invalid DF-89 validation scale.");
    std::set<int> drivers(reduced.begin(), reduced.end());
    for (const int number : drivers)
        require(number >= firstNumber && number < firstNumber + static_cast<int>(nDrivers), "Unknown DF-89 driver number.");
    auto result = theta;
    for (std::size_t d = 0; d < nDrivers; ++d) {
        const bool reduce = drivers.contains(firstNumber + static_cast<int>(d));
        for (auto& block : result[d])
            for (auto& value : block) value = std::clamp(value * factor, -1.5f, 1.5f) * (reduce ? .25f : 1.f);
    }
    return result;
}

} // namespace df::academy
