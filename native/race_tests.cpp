#include "race.hpp"
#include "memory.hpp"
#include "grid_networks.hpp"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>
#include <numbers>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

using df::Car;
using df::Node;
using df::Race;

void require(bool condition, const char* message)
{
    if (!condition)
        throw std::runtime_error(message);
}

std::vector<Node> circle()
{
    std::vector<Node> nodes;
    constexpr int count = 480;
    for (int i = 0; i < count; ++i) {
        const double angle = 2.0 * std::numbers::pi * i / count;
        nodes.push_back({static_cast<float>(80.0 * std::cos(angle)),
                         static_cast<float>(80.0 * std::sin(angle)), 0.0f, 8.0f, 8.0f});
    }
    return nodes;
}

std::vector<Node> readNodes(const char* path)
{
    std::ifstream file(path);
    require(static_cast<bool>(file), "Unable to read circuit CSV.");
    std::vector<Node> nodes;
    std::string line;
    while (std::getline(file, line)) {
        std::replace(line.begin(), line.end(), ',', ' ');
        std::istringstream fields(line);
        Node node{};
        require(static_cast<bool>(fields >> node.x >> node.y >> node.z >> node.left >> node.right),
                "Circuit CSV requires five numeric columns.");
        nodes.push_back(node);
    }
    return nodes;
}

void checkInput()
{
    Race race(circle(), 1, 0);
    const double startHeading = race.cars.front().heading;
    for (int i = 0; i < 120; ++i)
        race.step({1.0, 0.0, 0.2}, false);
    const auto& car = race.cars.front();
    require(car.speed > 7.0 && car.speed < 15.0, "Manual throttle failed to launch the car.");
    require(car.heading > startHeading && car.steer > 0.0, "Positive steer must turn clockwise.");
    require(std::abs(race.elapsed - 1.0) < 1e-9, "Fixed step must run at 120 Hz.");
    const double before = car.speed;
    for (int i = 0; i < 120; ++i)
        race.step({0.0, 1.0, 0.0}, false);
    require(car.speed < 0.25 * before, "Manual brake failed to slow the car.");
    for (int i = 0; i < 600; ++i)
        race.step({1.0, 0.0, 0.0}, false);
    require(std::abs(car.offset) < 8.1, "Continuous throttle drove through the wall.");
    require(car.lap == 1 && car.last == 0.0, "Crossing only the start cannot complete a lap.");
    race.recover();
    require(car.speed == 0.0 && car.gear == 1 && std::abs(car.offset) < 0.1,
            "Recovery failed to place the player at rest on the circuit.");
    race.reset();
    require(race.elapsed == 0.0 && car.lap == 1 && car.best == 0.0,
            "Reset failed to restore the session.");
}

void checkSolo(const std::vector<Node>& nodes, double limit)
{
    Race race(nodes, 1, 0);
    int impacts = 0;
    bool sawHighGear = false;
    double highestSpeed = 0.0;
    while (race.elapsed < limit && race.cars.front().lap < 3) {
        race.step({}, true);
        const auto& car = race.cars.front();
        impacts += car.impact > 2.0;
        sawHighGear = sawHighGear || car.gear >= 2;
        highestSpeed = std::max(highestSpeed, car.speed);
        require(std::isfinite(car.x) && std::isfinite(car.y) && std::isfinite(car.rpm),
                "The solo integration produced invalid numbers.");
    }
    const auto& car = race.cars.front();
    std::cout << "Solo " << race.length() << " m: lap " << car.lap << ", last " << car.last
              << " s, best " << car.best << " s, " << impacts << " wall impacts, "
              << highestSpeed * 3.6 << " km/h peak, at " << car.trackDistance << " m\n";
    require(car.lap == 3 && car.last > 0.0 && car.best > 0.0, "Solo AI must complete two timed laps.");
    require(!race.finished(), "An open time trial must stay active.");
    require(sawHighGear, "Auto gearbox did not upshift.");
    require(impacts == 0, "Solo AI touched the wall.");
}

void checkRecoveryTiming()
{
    Race race(circle(), 1, 2);
    const auto& car = race.cars.front();
    while (race.elapsed < 5.0)
        race.step({}, true);
    const double recoveryTime = race.elapsed;
    const double recoveryDistance = car.trackDistance;
    race.recover();
    require(race.elapsed == recoveryTime && std::abs(recoveryDistance - car.trackDistance) < 0.01,
            "Recovery must preserve the clock and cannot advance track position.");
    while (race.elapsed < 30.0 && car.lap == 1)
        race.step({}, true);
    require(car.lap == 2 && car.last > 0.0 && car.best == 0.0,
            "A recovered lap counts toward race distance and is excluded from the best time.");
    while (race.elapsed < 50.0 && !race.finished())
        race.step({}, true);
    require(race.finished() && car.lap == 2 && car.best == car.last,
            "A subsequent clean lap must set the best time and finish the race.");
}

void checkDrivers(const std::vector<Node>& nodes, const df::DriverModel& model)
{
    Race race(nodes, 26, 3, model);
    df::RaceSettings referenceSettings;
    referenceSettings.track=race.settings().track;
    Race reference(nodes, 26, 3,{},referenceSettings);
    for (int t = 0; t < 600; ++t) {
        race.step({}, true);
        reference.step({}, true);
    }
    require(race.decisions() == 26 * 150 && !reference.decisions(), "Incorrect neural decision rate.");
    const auto first = race.cars;
    int changed = 0;
    for (std::size_t j=0; j<first.size(); ++j)
        changed += std::abs(first[j].trackDistance - reference.cars[j].trackDistance) > 0.001;
    require(changed >= 20, "Driver readouts did not affect traffic.");
    race.reset();
    require(race.decisions() == 0, "Reset did not clear decisions.");
    for (int t = 0; t < 600; ++t) race.step({},true);
    for (std::size_t j=0; j<first.size(); ++j)
        require(first[j].x == race.cars[j].x && first[j].y == race.cars[j].y,
                "Reset leaked driver memory.");
    Race solo(nodes, 1, 0, model), manual(nodes, 1, 0,{},referenceSettings);
    for (int t = 0; t < 360; ++t) {
        solo.step({.7,0,0},false);
        manual.step({.7,0,0},false);
    }
    require(solo.cars.front().x == manual.cars.front().x && solo.cars.front().y == manual.cars.front().y,
            "The neural controls must not override the player.");
    std::cout << "Neural grid: " << changed << " changed trajectories. Reset and manual control passed.\n";
}

void checkGrid(const std::vector<Node>& nodes, const df::DriverModel& model)
{
    Race race(nodes, 26, 3, model);
    require(race.cars.front().position == 14 && race.cars.front().number == 7,
            "The player must occupy the #7 Williams starting slot.");
    int finishers = 0;
    int impacts = 0;
    double strongestImpact = 0.0;
    bool positionsChanged = false;
    while (race.elapsed < 460.0 && finishers < 26) {
        race.step({}, true);
        finishers = 0;
        for (const auto& car : race.cars) {
            impacts += car.impact > 2.0;
            strongestImpact = std::max(strongestImpact, car.impact);
            finishers += car.finished;
        }
        positionsChanged = positionsChanged || race.cars.front().position != 14;
    }
    std::cout << "Grid: " << finishers << " finishers at " << race.elapsed << " s, "
              << race.cars.front().position << " player position, " << impacts << " impact pulses, "
              << strongestImpact << " m/s peak impact\n";
    for (const auto& car : race.cars) {
        if (!car.finished)
            std::cout << "  #" << car.number << " lap " << car.lap << ", " << car.trackDistance
                      << " m, " << car.speed << " m/s\n";
    }
    require(finishers == 26 && race.finished(), "Full grid did not finish the race.");
    require(positionsChanged, "Grid must allow standings to change on track.");
    require(impacts <= 100, "Grid traffic caused too many impacts above 2 m/s.");
    std::vector<int> positions;
    for (const auto& car : race.cars) {
        require(car.lap == 3 && car.last > 0.0, "Finished cars must have a complete final lap.");
        positions.push_back(car.position);
    }
    std::sort(positions.begin(), positions.end());
    for (int i = 0; i < 26; ++i)
        require(positions[i] == i + 1, "Every car must have a unique finishing position.");
}

void checkObstruction(const std::vector<Node>& nodes, const df::DriverModel& model)
{
    Race race(nodes, 26, 3, model);
    // Hand a moving car to a driver who stops near the Senna approach.
    while (race.elapsed < 9.0) race.step({}, true);
    auto waiting = [&] {
        return std::any_of(race.cars.begin()+1, race.cars.end(),
                           [](const Car& c) { return !c.finished; });
    };
    while (race.elapsed < 550 && waiting()) race.step({0,1,0}, false);
    require(!waiting() && !race.finished(), "Opponents must pass a stationary player.");
    std::cout << "All 25 rivals passed a stopped car and finished.\n";
}
} // namespace

int main(int argc, char** argv)
{
    try {
        checkInput();
        checkSolo(circle(), 50.0);
        checkRecoveryTiming();
        if (argc == 2 || argc == 3) {
            const auto nodes = readNodes(argv[1]);
            df::DriverModel model;
            if (argc == 3) {
                model = df::drivers::loadModel(argv[2],std::filesystem::path(argv[2]).parent_path()/"data");
                checkDrivers(nodes, model);
            }
            checkSolo(nodes, 240.0);
            checkGrid(nodes, model);
            checkObstruction(nodes, model);
        }
        std::cout << "Race tests passed.\n";
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
