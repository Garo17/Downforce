#pragma once

#include "grid_driver.hpp"
#include "json.hpp"
#include <functional>

namespace df::research {

inline constexpr int driversCount = 26;
inline constexpr int lapCount = 5; // Historical comparisons and the Suzuka demo.
// One series per CLI process. Select its rules before starting any simulation workers.
struct ResearchRules { int laps, requiredStops; };
inline constexpr ResearchRules fiveLapRules{lapCount,1}, threeLapRules{3,0};
inline ResearchRules raceRules = fiveLapRules;
inline ResearchRules savedRules(const Json& settings)
{
    const auto laps = settings.at("laps").as_integer();
    const auto stops = settings.at("required_stops").as_integer();
    for (auto rules : {fiveLapRules, threeLapRules})
        if (laps == rules.laps && stops == rules.requiredStops) return rules;
    throw std::invalid_argument("Unsupported research distance or stop requirement.");
}
inline constexpr int courseMetres = 3780;
inline constexpr unsigned firstGeneration = 373;
inline constexpr unsigned decisionTicks = 4;
inline constexpr std::size_t memoryTrafficCars = 5, racecraftTrafficCars = 6;
inline constexpr std::size_t trafficStateInputs = 7, hazardDistanceInputs = 2;
using MemoryTraffic = std::array<float,memoryTrafficCars*trafficStateInputs+hazardDistanceInputs>;
using RacecraftTraffic = std::array<float,racecraftTrafficCars*trafficStateInputs+hazardDistanceInputs>;
inline constexpr double pitDecision = -294., pitRejoin = 136., pitSpeed = 20.;
inline constexpr double pitLane = 11.4, pitStall = 15.35;
constexpr double pitBox(int index) { return -178. + 14. * (index / 2); }

struct Case {
    unsigned generation = firstGeneration, seed = 0;
    std::string kind;
    std::array<int, driversCount> grid{}; // car numbers, 7–32
    std::array<std::array<double, 2>, driversCount> setup{}; // fuel mass and grip multiplier
    std::array<int, driversCount> compound{}, callLap{};
    std::array<double, driversCount> initialWear{};
    Json json() const;
    static Case from(const Json&);
};

Case schedule(unsigned generation);
inline constexpr std::array validationSeeds{935410u,935411u,935412u,935413u,935414u};
Case validationSchedule(unsigned seed);

inline constexpr int trainingRounds = 3;
inline constexpr int requiredRoundWins = 2;
struct PairedStart {
    Case conditions;
    std::array<int,2> order; // P0 and P5 in the order they race
};
PairedStart shuffledPair(unsigned generation, int round);
Case recordedCase(const Json& selection);

class Model {
public:
    explicit Model(npz::Archive arrays);
    static std::shared_ptr<const Model> load(const std::filesystem::path& actorFile);
    const npz::Archive& archive() const { return arrays_; }
    bool hasTrafficInputs() const { return arrays_.contains("wi_traffic"); }
    std::array<std::string, driversCount> identities() const;
    std::span<const float> floats(std::string_view key, int driver = -1) const;
    const drivers::PilotWeights& pilot(int driver) const { return pilots_.at(driver); }
private:
    npz::Archive arrays_;
    std::map<std::string, std::vector<float>, std::less<>> floats_;
    std::array<drivers::PilotWeights, driversCount> pilots_;
};

struct Checkpoint {
    std::shared_ptr<const Model> model;
    Json lineage;
    static Checkpoint load(const std::filesystem::path& directory);
    static Checkpoint save(const std::filesystem::path& directory, std::shared_ptr<const Model> model,
                           const std::array<unsigned, driversCount>& generations, Json::Object fields);
    unsigned generation() const { return lineage.at("generation").get<unsigned>(); }
    const std::string& hash() const { return lineage.at("sha256").as_string(); }
    std::array<unsigned, driversCount> generations() const;
};

std::shared_ptr<const Model> mutate(const Model& parent, unsigned generation, int arm);
std::shared_ptr<const Model> withTrafficInputs(std::shared_ptr<const Model> model);
std::shared_ptr<const Model> mix(const Model& first, const Model& second,
                                 const std::array<int, driversCount>& choices);
std::shared_ptr<const Model> challenger(const Model& mixed, unsigned generation);

enum class PitPhase { race, approach, entry, queue, service, ready, exit, aborted };

struct PitLine {
    double x = 0., y = 0., dx = 1., dy = 0.;
    std::array<double, 2> project(double worldX, double worldY) const;
};

struct Observation {
    drivers::Observation motion;
    double progress = 0.; // signed unwrapped station in the model's one-metre road coordinates
    double roadHeight = 0.;
    int lastWallTick = -1;
    bool finished = false;
    int timedLaps = -1;
    bool damaged = false, engineOff = false, crashed = false, removed = false;
};

struct PitObservation {
    PitPhase phase = PitPhase::race;
    double timer = 0., duration = 7.;
    int crew = -1; // car index occupying this box, or -1
    double wear = 0., temperature = 84., life = 15., grip = 1.;
    int compound = 1, stops = 0;
    bool damage = false;
    bool serviceComplete = false;
};

struct Gearbox {
    std::array<double, 8> redline{}; // slot zero unused, positive redline speeds for fitted gears
    int gear = 1, count = 6;
};

struct PitCommand {
    int callCompound = 0;
    int callLap = 0;
    bool release = false, close = false;
    std::optional<PitPhase> queueChange;
};

struct Decision {
    Input input;
    PitCommand pit;
};

struct Trace {
    std::array<float, 126> memoryInputs{};
    std::array<float, 128> memory{};
    std::array<float, 16> intent{};
    std::array<float, 52> racecraftInputs{};
    std::array<float, 64> racecraft{};
    std::array<float, 6> racecraftOutputs{};
    std::array<float, 35> pitInputs{};
    std::array<float, 5> pitOutputs{};
    Input request;
    unsigned sourceTick = 0;
    bool usedPit = false;
    MemoryTraffic memoryTraffic{};
    RacecraftTraffic racecraftTraffic{};
};

class Actor {
public:
    using Grid = std::array<Observation, driversCount>;
    using PitBoard = std::array<PitObservation, driversCount>;
    using Gearboxes = std::array<Gearbox, driversCount>;
    using Order = std::array<int, driversCount>; // car indices from first to last
    using Controls = std::array<Decision, driversCount>;
    using Barrier = std::function<bool(double x, double y, double z)>;

    Actor(std::shared_ptr<const Model> model, const drivers::Road& road,
          const drivers::Networks& networks, Case raceCase, PitLine line, Barrier barrier,
          DriverRng rng=DriverRng::lehmer, bool recovery=true);
    void enableAdaptiveRecovery();
    bool stranded(int driver, unsigned tick, unsigned moved) const;
    ~Actor();
    Actor(Actor&&) noexcept;
    Actor& operator=(Actor&&) noexcept;

    // Call before the first advance and once per simulation tick. The returned
    // inputs include the 120 Hz actuator lag and one-tick shift events.
    const Controls& step(unsigned tick, const Grid& live, const PitBoard& pits,
                        const Gearboxes& gears, const Order& order);
    const Trace& trace(int driver) const;
    unsigned delay(int driver) const;

private:
    class Impl;
    std::unique_ptr<Impl> self_;
};

struct PitResult {
    int attempts = 0, entered = 0, stops = 0, rejoined = 0, miss = 0, early = 0, unsafe = 0;
    double queued = 0., exitWait = 0.;
    Json detail = Json::object();
};

struct DriverResult {
    int number = 0, slot = 0, delay = 0, contacts = 0, walls = 0, invalid = 0;
    double distance = 0., bonus = 0., cost = 0.;
    std::vector<double> laps;
    std::optional<double> finish;
    bool crash = false, cleanFinish = false;
    PitResult pit;
    Json detail = Json::object();
    // Assigned by classify, never supplied by a simulation adapter.
    int classifiedPosition = 0;
};

struct RaceResult {
    Case raceCase;
    std::array<DriverResult, driversCount> drivers{};
    int contacts = 0, invalid = 0;
    unsigned ticks = 0, collisionChecks = 0;
    Json detail = Json::object();
    void classify();
    void verify() const;
    Json json(std::string_view modelHash, std::string_view simulator) const;
    static RaceResult from(const Json&);
};

// The judge only consumes race events and poses. It never affects the actor,
// timing gates, service state or collision solver.
class Judge {
public:
    Judge(const Case&, const drivers::Road&);
    ~Judge();
    Judge(Judge&&) noexcept;
    Judge& operator=(Judge&&) noexcept;
    void observe(unsigned tick, const Actor::Grid&, const Actor::PitBoard&, const Actor::Order&);
    bool contact(unsigned postAdvanceTick, int first, int second);
    void incident(unsigned postAdvanceTick, int driver, std::string_view reason, double cost);
    void apply(RaceResult&) const;
private:
    class Impl;
    std::unique_ptr<Impl> self_;
};

enum class TrainingScoring { pace, distanceAndPosition };

double merit(const DriverResult& driver, bool pace = true);
double positionScore(int classifiedPosition);
double trainingScore(const DriverResult& driver, TrainingScoring scoring);
Json totals(const RaceResult& race, TrainingScoring scoring = TrainingScoring::pace);

struct Selection {
    std::optional<int> winner; // Only the archived pace rules choose a whole field.
    std::array<int, driversCount> drivers{}; // winning arm for each numbered driver
    int matched = 0;
    std::optional<double> gain;
    std::string rule = "classification";
    Json comparison() const;
};

Selection select(const RaceResult& incumbent, const RaceResult& challenger,
                 TrainingScoring scoring = TrainingScoring::pace);

using Evaluate = std::function<RaceResult(std::shared_ptr<const Model>, const Case&)>;

struct TrainingOptions {
    std::filesystem::path output, seed;
    unsigned through = 0, workers = 2;
    std::string simulator;
    bool adaptiveRecovery = false;
    std::function<void(std::string_view)> progress;
};

// An independent output series may start from any verified G373+ GRID/Mixed
// pair. Completed races and selections are committed separately for resume.
Json train(const TrainingOptions&, const Evaluate&);
std::array<Checkpoint,2> verifiedSeed(const std::filesystem::path& seed);
Checkpoint verifiedMixedGrid(const std::filesystem::path& generation, const Json& selection);
Json status(const std::filesystem::path& output,const std::filesystem::path& seedDirectory={});

} // namespace df::research
