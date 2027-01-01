#include "pilot_benchmark.hpp"
#include "collision.hpp"

#include <chrono>
#include <future>
#include <iomanip>

namespace df::pilot {
namespace {

using Clock = std::chrono::steady_clock;
constexpr unsigned contactGap = 30;
constexpr unsigned recoveryLimit = 30 * 120;
constexpr unsigned recoveryStreak = 120;

struct ContactCounter : BenchmarkContacts {
    unsigned last = 0;

    void record(unsigned tick, const Car& car) {
        if (!car.wallContact) return;
        if (!last || tick - last > contactGap) ++episodes;
        last = tick;
        ++ticks;
    }
};

double secondsSince(Clock::time_point start) {
    return std::chrono::duration<double>(Clock::now() - start).count();
}

bool onRoad(const Circuit& circuit, const Car& car) {
    const CircuitPoint heading{std::cos(car.heading), std::sin(car.heading)};
    const CircuitPoint centre{car.x, car.y};
    for (std::size_t i = 0; i < wheelLongitudinal.size(); ++i) {
        const auto tyre = centre + heading * wheelLongitudinal[i] + heading.right() * wheelLateral[i];
        if (!circuit.racingSurfaceAt(tyre.x, tyre.y, car.z)) return false;
    }
    return true;
}

Race soloRace(const Course& course, const DriverModel& model, std::shared_ptr<drivers::PackSettings> pack,
              unsigned laps) {
    RaceSettings settings;
    settings.track = course.physics;
    settings.pack = std::move(pack);
    settings.entries = {VehicleSetup::club()};
    return Race(course.nodes, 1, static_cast<int>(laps), model, std::move(settings));
}

BenchmarkLaps timedLaps(const Course& course, Race race, unsigned laps) {
    const auto& circuit = *course.physics->circuit;
    const auto& car = race.cars.front();
    const auto& driver = race.pack()->driver(0);
    const auto& timer = *race.lapTimer(0);
    const double timeout = 2 * laps * race.length() / 10;
    BenchmarkLaps report;
    ContactCounter contacts;
    bool spoiled = false;
    const auto start = Clock::now();
    while (!race.finished() && race.elapsed < timeout) {
        const auto recoveries = driver.recoveries;
        race.step({}, true);
        contacts.record(race.ticks(), car);
        const bool offroad = !onRoad(circuit, car);
        const bool incident = car.wallContact || offroad || driver.recoveries != recoveries;
        report.offroad += offroad;
        report.peakSpeed = std::max(report.peakSpeed, car.speed);
        spoiled |= incident;
        if (timer.laps > report.times.size()) {
            report.times.push_back(*timer.last);
            report.clean += !spoiled;
        }
        // A forward crossing starts a new lap and leaves only the fractional tick on its clock.
        if (timer.active && timer.elapsed <= tickSeconds) spoiled = incident;
    }
    report.elapsed = secondsSince(start);
    report.ticks = race.ticks();
    report.invalid = car.invalidLaps;
    report.recoveries = driver.recoveries;
    report.decisions = driver.decisions;
    report.walls = contacts;
    return report;
}

bool faceRightWall(const Circuit& circuit, Car& car) {
    const auto& gate = circuit.gates.front();
    const auto toward = gate.forward.right();
    car.x = gate.center.x;
    car.y = gate.center.y;
    car.z = gate.elevation.value_or(car.z);
    car.heading = std::atan2(toward.y, toward.x);
    if (!collision::clear(circuit, car, 0.)) return false;
    // Match the original challenge's five-centimetre search from the timing line.
    for (double distance = .05; distance <= std::hypot(circuit.width, circuit.height); distance += .05) {
        const auto point = gate.center + toward * distance;
        const double lastX = car.x, lastY = car.y, lastZ = car.z;
        car.x = point.x;
        car.y = point.y;
        car.z = circuit.drivingHeight(car.x, car.y, car.z);
        if (collision::clear(circuit, car, 0.)) continue;
        car.x = lastX;
        car.y = lastY;
        car.z = lastZ;
        return true;
    }
    return false;
}

BenchmarkRecovery recoverAtWall(const Course& course, Race race) {
    const auto& circuit = *course.physics->circuit;
    auto& car = race.cars.front();
    BenchmarkRecovery report;
    report.started = faceRightWall(circuit, car);
    if (!report.started) return report;
    auto& pack = *race.pack();
    pack.reset(race.cars);
    const auto& driver = pack.driver(0);
    ContactCounter contacts;
    unsigned streak = 0;
    while (race.ticks() < recoveryLimit && streak < recoveryStreak) {
        const CircuitPoint before{car.x, car.y};
        race.step({}, true);
        contacts.record(race.ticks(), car);
        bool forward = false;
        if (contacts.episodes && !car.wallContact && car.speed >= 10 && onRoad(circuit, car)) {
            const auto& road = pack.plan().road;
            const auto& tangent = road.points[road.nearest(car.x, car.y, driver.index)];
            const auto displacement = CircuitPoint{car.x, car.y} - before;
            forward = displacement.dot({tangent.dx, tangent.dy}) >= 10 * tickSeconds;
        }
        streak = forward ? streak + 1 : 0;
    }
    report.ticks = race.ticks();
    report.walls = contacts;
    report.attempts = driver.recoveries;
    report.recovered = streak == recoveryStreak;
    return report;
}

void printContacts(std::ostream& output, const BenchmarkContacts& contacts) {
    output << contacts.episodes << " wall contacts (" << contacts.ticks * tickSeconds << " s)";
}

void printDriver(std::ostream& output, std::string_view title, const BenchmarkDriver& driver, unsigned expected) {
    const auto& lap = driver.laps;
    output << title << " | Lap times (s) ";
    if (lap.times.empty()) output << "none";
    for (std::size_t i = 0; i < lap.times.size(); ++i) {
        if (i) output << " / ";
        output << lap.times[i];
    }
    if (!lap.times.empty()) output << " | best " << std::ranges::min(lap.times) << " s";
    output << " | " << lap.times.size() << '/' << expected << " valid, " << lap.clean << '/' << expected
           << " clean, " << lap.invalid << " invalid, ";
    printContacts(output, lap.walls);
    output << ", " << lap.offroad * tickSeconds << " s off road, " << lap.recoveries << " recoveries, "
           << lap.decisions << " decisions, peak " << lap.peakSpeed * 3.6 << " km/h\n"
           << "    " << lap.ticks * tickSeconds << " s simulated in " << lap.elapsed << " s elapsed\n";
    const auto& wall = driver.wall;
    output << "    Wall challenge | ";
    if (wall.started) {
        output << (wall.recovered ? "Recovered in " : "Failed after ") << wall.ticks * tickSeconds << " s, ";
        printContacts(output, wall.walls);
        output << ", " << wall.attempts << " reverse attempts\n";
    } else output << "No clear start facing a right wall at the timing line\n";
}

} // namespace

BenchmarkReport benchmark(const Course& course, DriverModel model, unsigned laps) {
    if (!course.physics || !course.physics->circuit || !model || !model->controls || laps < 1 || laps > 10)
        throw std::invalid_argument("Benchmark requires a mapped circuit, a loaded GP1 policy and 1–10 laps.");
    BenchmarkReport report;
    const auto start = Clock::now();
    auto background = std::async(std::launch::async, [&] {
        TrainingGround ground(model);
        return ground.train(course, {}, &report.learningSeconds);
    });
    report.practice = background.get();
    report.practiceSeconds = secondsSince(start);
    if (!report.practice) throw std::runtime_error("Circuit practice did not finish.");

    auto base = std::make_shared<drivers::PackSettings>();
    base->plan = report.practice->plan;
    base->launch = false;
    base->assignments.push_back({});
    auto run = [&](const std::shared_ptr<drivers::PackSettings>& pack) {
        BenchmarkDriver result;
        result.laps = timedLaps(course, soloRace(course, model, pack, laps), laps);
        auto wallPack = std::make_shared<drivers::PackSettings>(*pack);
        wallPack->rolling.push_back({0, 0.});
        result.wall = recoverAtWall(course, soloRace(course, model, wallPack, 0));
        return result;
    };
    auto reference = std::make_shared<drivers::PackSettings>(*base);
    reference->feedback = [](const drivers::Vision& observation) {
        const auto [steer, gas, brake] = labels(observation);
        return Input{gas * .6, brake * .5, steer, 0, false};
    };
    auto prepared = std::make_shared<drivers::PackSettings>(*base);
    prepared->practice = report.practice->policy;
    report.reference = run(reference);
    report.imitation = run(base);
    report.prepared = run(prepared);
    return report;
}

void printBenchmark(std::ostream& output, const BenchmarkReport& report, unsigned laps, bool selectedPolicy) {
    const auto& practice = *report.practice;
    const auto& circuit = *practice.course.physics->circuit;
    output << std::fixed << std::setprecision(3) << circuit.name << (circuit.reverse ? " reverse" : " forward")
           << " | " << circuit.length << " m | GP1 club car, 120 Hz\n"
           << "Background practice " << report.practiceSeconds << " s, including " << report.learningSeconds
           << " s learning\n";
    for (const auto& trial : practice.trials) {
        output << "    Shakedown at " << trial.pace << " pace | ";
        if (trial.lap > 0) output << trial.lap << " s";
        else output << "no valid lap";
        output << ", " << trial.contacts * tickSeconds << " s in contact, " << trial.offroad * tickSeconds
               << " s off road\n";
    }
    const auto actions = [&](const char* context, const auto& choices) {
        output << context;
        for (auto action : choices) output << ' ' << action;
    };
    actions("Practice actions by sector | clear", practice.policy.clear);
    actions(" | traffic", practice.policy.traffic);
    output << "\nClean laps require all four tyres on road with zero contacts or recoveries.\n"
           << "Wall recovery requires contact, then one second on road at 10 m/s forward within 30 s.\n";
    printDriver(output, "Conventional reference", report.reference, laps);
    printDriver(output, selectedPolicy ? "Selected imitation policy" : "Shared imitation policy", report.imitation, laps);
    printDriver(output, "Race-prepared policy", report.prepared, laps);
}

} // namespace df::pilot
