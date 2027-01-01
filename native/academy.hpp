#pragma once

#include "json.hpp"
#include "memory.hpp"
#include "race.hpp"

namespace df::academy {

using Path = std::filesystem::path;
using Order = std::array<int, brain::nDrivers>;
using Actions = std::array<float, 9>;
using Theta = std::array<std::array<brain::Outputs, 2>, brain::nDrivers>;

inline constexpr Order standardOrder{9, 16, 14, 8, 12, 15, 18, 21, 10, 17, 22, 23, 11,
                                     7, 24, 13, 26, 20, 19, 28, 29, 25, 30, 31, 27, 32};
inline constexpr std::size_t legacyInputs = 76, legacyOutputs = 11, forecast = 12;

struct Network {
    enum Block : std::size_t { wi, wh, bi, bh, out, bias, count };
    unsigned width = 0;
    std::array<std::vector<float>, count> weights;

    explicit Network(unsigned hidden = 128);
    friend bool operator==(const Network&, const Network&) = default;
};

struct Weights {
    brain::Inputs mean{}, scale{};
    std::vector<Network> drivers;
    std::size_t inputs = brain::nInputs, outputs = brain::nOutputs;
    std::vector<float> reinforcedWeights, reinforcedBias;

    static Weights load(const Path& base, const Path& reinforced = {});
    brain::Model playable(const Theta* theta = nullptr, bool useReinforced = false) const;
    void applyReinforced();
    void save(const Path& path) const;
};

struct Practice {
    // Rows are time-major and cars in ascending number order, even on a shuffled grid.
    std::vector<brain::Inputs> observations;
    std::vector<Actions> actions;
    std::vector<float> plans;
    std::size_t planChannels = 0;
    std::array<std::size_t, brain::nDrivers> lengths{};
    Order order = standardOrder;
    std::array<unsigned, brain::nDrivers> delays{};

    std::size_t frames() const { return observations.size() / brain::nDrivers; }
    static Practice load(const Path& path);
    void save(const Path& path) const;
};

std::vector<brain::Outputs> practiceTargets(std::span<const brain::Inputs> inputs,
                                             std::span<const Actions> actions);

struct Course {
    std::vector<Node> nodes;
    DriverModel specialists;
    std::string identity;

    static Course load(const Path& assets);
    static Course load(const Path& assets,const Path& candidates);
};

struct Grid {
    Order order = standardOrder;
    unsigned laps = 3;
    double rate = 2.;
    std::optional<unsigned> delay;
    std::optional<unsigned> variation;
    DriverRng driverRng=DriverRng::lehmer;
    friend bool operator==(const Grid&, const Grid&) = default;
};

Order lineup(std::uint32_t seed);
Theta noise(std::uint32_t seed);
Practice collect(const Course& course, const Grid& grid, const Weights* teacher = nullptr);

struct Row {
    int number = 0, slot = 0, position = 0;
    unsigned laps = 0, passes = 0, lost = 0, defences = 0, contacts = 0, walls = 0;
    unsigned slides = 0, caught = 0, decisions = 0, invalid = 0;
    bool crash = false;
    double time = 0., slideSeconds = 0.;
    std::string reason;
    std::vector<double> lapTimes;

    double reward(unsigned goal) const;
};

struct Rollout {
    Grid grid;
    std::array<Row, brain::nDrivers> drivers;
    unsigned contacts = 0, passes = 0, invalid = 0;
    double meanReward() const;
    bool clean() const;
    Json json() const;
    static Rollout fromJson(const Json& doc);
};

Rollout run(const Course& course, const Grid& grid, brain::Model model);

struct Pair {
    std::uint32_t seed;
    Rollout positive, negative;
};

Theta update(const Theta& theta, std::span<const Pair> pairs, float rate = .50f);
Theta scaled(const Theta& theta, float factor, std::span<const int> reduced = {});

enum class FitDevice { automatic, cpu, cuda };

struct FitOptions {
    std::vector<Path> practice;
    Path folder, teacher, reinforced;
    unsigned epochs = 32, individualEpochs = 8, workers = 1, batch = 128;
    unsigned seed = 198907;
    float blend = .15f;
    std::optional<unsigned> steps; // Finish this many epoch boundaries, then return a resumable run.
    FitDevice device = FitDevice::automatic;
};

void fit(const FitOptions& options);

struct ReinforceOptions {
    Path folder;
    std::vector<double> rates{2, 2, 2, 2, 2};
    unsigned seed = 198912, pairs = 5, laps = 2, workers = 5;
};

void reinforce(const Course& course, const Weights& weights, const ReinforceOptions& options);
void evaluate(const Course& course, const Weights& weights, const Path& folder,
              bool select, std::string_view split, std::span<const int> reduced, unsigned workers);
void report(const Course& course, const Weights& weights, const Path& folder,
            const Path& destination, const Path& exportFile = {});

} // namespace df::academy
