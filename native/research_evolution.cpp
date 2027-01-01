#include "research_adaptive.hpp"
#include "random_stream.hpp"
#include "research_rng.hpp"

#include <bit>
#include <cmath>
#include <numbers>
#include <numeric>


namespace df::research {
namespace {

constexpr std::array startingOrder{9,16,14,8,12,15,18,21,10,17,22,23,11,7,24,13,26,20,19,28,29,25,30,31,27,32};
constexpr std::array<double, driversCount> referencePace{
    95.34569219700126,95.4004687592855,95.54405318854211,95.59828662219812,
    95.73331451358527,94.57422313555425,95.55555101849072,95.5524952675311,
    95.5729034755908,95.51293190672203,96.06079193971084,95.74069879192336,
    96.31690942242321,94.32977874657884,94.77900258617169,95.81364332040121,
    95.17987197337374,96.04835129426978,95.50137362599361,95.51741735801056,
    96.25427203483918,96.57795775590813,95.90730682264628,96.69393303606049,
    95.85872092126496,96.64138380567715};
constexpr std::array gridKinds{"standard", "shuffled", "reverse-pace", "pursuit", "mirrored"};
constexpr unsigned shuffledGrid = 1;

double rounded(double value, double scale) { return std::nearbyint(value * scale) / scale; }

void require(bool condition, const char* message)
{
    if (!condition) throw std::runtime_error(message);
}

template<class Transform> void change(npz::Array& tensor, Transform&& transform)
{
    auto data = tensor.values<float>();
    transform(data);
    std::memcpy(tensor.bytes.data(), data.data(), tensor.bytes.size());
}

} // namespace

Json Case::json() const
{
    Json starts = Json::array(), tyres = Json::array();
    for (int i = 0; i < driversCount; ++i) {
        starts.push_back(Json::array({setup[i][0], setup[i][1]}));
        tyres.push_back(Json::array({compound[i], initialWear[i]}));
    }
    return Json::object({{"seed", seed}, {"kind", kind}, {"grid", Json::array({grid.begin(), grid.end()})},
        {"setup", std::move(starts)}, {"stalled", nullptr}, {"nominal_grip", 1.18}, {"laps", raceRules.laps},
        {"required", raceRules.requiredStops > 0}, {"required_stops", raceRules.requiredStops}, {"pit_generation", generation},
        {"continuous_localization", true}, {"check_departure_arc", true}, {"tyres", std::move(tyres)},
        {"calls", Json::array({callLap.begin(), callLap.end()})}});
}

Case Case::from(const Json& value)
{
    Case result;
    result.generation = value.at("pit_generation").get<unsigned>();
    result.seed = value.at("seed").get<unsigned>();
    result.kind = value.at("kind").as_string();
    require(result.generation >= firstGeneration && result.seed > 0 &&
            std::find(gridKinds.begin(), gridKinds.end(), result.kind) != gridKinds.end() &&
            value.at("stalled").is_null() && value.at("nominal_grip").as_number() == 1.18 &&
            value.at("required").as_bool() == (raceRules.requiredStops > 0) &&
            value.at("required_stops").as_integer() == raceRules.requiredStops &&
            value.at("laps").as_integer() == raceRules.laps && value.at("continuous_localization").as_bool() &&
            value.at("check_departure_arc").as_bool(), "Incompatible five-lap research case.");
    for (const auto* key : {"grid", "setup", "tyres", "calls"})
        require(value.at(key).as_array().size() == driversCount, "Research case requires 26 entries.");
    std::array<bool, driversCount> seen{};
    for (int i = 0; i < driversCount; ++i) {
        const auto number = value.at("grid").at(i).get<int>();
        require(number >= 7 && number <= 32 && !seen[number-7], "Invalid research starting grid.");
        seen[number-7] = true;
        result.grid[i] = number;
        const auto& setup = value.at("setup").at(i);
        const auto& tyres = value.at("tyres").at(i);
        require(setup.size() == 2 && tyres.size() == 2, "Invalid research car setup.");
        result.setup[i] = {setup.at(0).as_number(), setup.at(1).as_number()};
        result.compound[i] = tyres.at(0).get<int>();
        result.initialWear[i] = tyres.at(1).as_number();
        result.callLap[i] = value.at("calls").at(i).get<int>();
        require(result.setup[i][0] > 0. && result.setup[i][1] > .98 && result.setup[i][1] < 1.02 &&
                result.compound[i] >= 1 && result.compound[i] <= 2 && result.initialWear[i] >= 0. &&
                result.initialWear[i] < 1. && (raceRules.requiredStops ? result.callLap[i] > 0 && result.callLap[i] < raceRules.laps : result.callLap[i] == 0),
                "Invalid five-lap research starting conditions.");
    }
    return result;
}

namespace {

Case scheduleFor(unsigned generation,unsigned seed,unsigned kind)
{
    Case result;
    result.generation = generation;
    result.seed = seed;
    result.kind = gridKinds[kind];
    auto slowest = startingOrder;
    std::stable_sort(slowest.begin(), slowest.end(), [](int a, int b) {
        if (referencePace[a-7] == referencePace[b-7]) return a < b;
        return referencePace[a-7] > referencePace[b-7];
    });
    RandomStream setup(result.seed);
    result.grid = startingOrder;
    if (kind == shuffledGrid || kind == 4) {
        EvolutionStream shuffle(result.seed - unsigned(kind == 4));
        for (int i = driversCount - 1; i > 0; --i) std::swap(result.grid[i], result.grid[shuffle.interval(i)]);
        if (kind == 4) std::reverse(result.grid.begin(), result.grid.end());
    } else if (kind == 2) {
        result.grid = slowest;
    } else if (kind == 3) {
        std::array<int, 13> pairs{};
        std::iota(pairs.begin(), pairs.end(), 0);
        setup.shuffle(pairs);
        for (int i = 0; i < 13; ++i) {
            result.grid[2*i] = slowest[pairs[i]];
            result.grid[2*i+1] = slowest[pairs[i]+13];
        }
    }
    RandomStream tyres(result.seed + 907);
    for (int i = 0; i < driversCount; ++i) {
        double fuel = setup.uniform(3., 5.), grip = setup.uniform(.990, 1.009);
        if (kind == 3) {
            const bool slower = std::find(slowest.begin(), slowest.begin()+13, i+7) != slowest.begin()+13;
            fuel += slower ? 1.5 : 0.;
            grip += slower ? -.003 : .003;
        }
        result.setup[i] = {rounded(fuel, 1000.), rounded(grip, 100000.)};
        result.compound[i] = i % 5 == static_cast<int>(result.seed % 5) ? 2 : 1;
        result.initialWear[i] = rounded(tyres.uniform(.015, .30), 10000.);
        result.callLap[i] = raceRules.requiredStops ? 1 + (i / 2 + result.seed % 4 + 2 * (i % 2)) % 4 : 0;
    }
    return result;
}

} // namespace

Case schedule(unsigned generation)
{
    require(generation >= firstGeneration && generation < 1000000, "Invalid research generation.");
    return scheduleFor(generation,570000+generation,(generation-354)%gridKinds.size());
}

PairedStart shuffledPair(unsigned generation, int round)
{
    require(generation >= firstGeneration && generation < 1000000 && round >= 1 && round <= trainingRounds,
            "Invalid five-lap training round.");
    const auto seed = 570000u+generation+1000000u*unsigned(round-1);
    EvolutionStream order(9000000u+seed);
    const bool challengerFirst = (order.next32() >> 31) != 0;
    return {scheduleFor(generation,seed,shuffledGrid),
            challengerFirst ? std::array{5,0} : std::array{0,5}};
}

Case recordedCase(const Json& selection)
{
    const auto generation = selection.at("generation").get<unsigned>();
    const auto& conditions = selection.at("case");
    auto actual = Case::from(conditions);
    if (const auto* document = selection.find("rounds")) {
        const auto& rounds = document->as_array();
        require(rounds.size() == trainingRounds && conditions == rounds.front().at("case"),
                "Research selection must contain three rounds and the first round's start.");
        for (int i = 0; i < trainingRounds; ++i) {
            const auto pair = shuffledPair(generation,i+1);
            require(rounds[i].at("round").get<int>() == i+1 && rounds[i].at("case") == pair.conditions.json() &&
                    rounds[i].at("race_order") == Json::array({pair.order[0],pair.order[1]}),
                    "Recorded training round does not match its shared grid and race order.");
        }
    } else {
        require(actual.json() == schedule(generation).json(),"Recorded starting conditions differ from the archived schedule.");
    }
    return actual;
}

Case validationSchedule(unsigned seed)
{
    const auto found = std::ranges::find(validationSeeds,seed);
    require(found != validationSeeds.end(), "Unknown five-lap validation seed.");
    return scheduleFor(firstGeneration,seed,unsigned(found-validationSeeds.begin()));
}

std::shared_ptr<const Model> mutate(const Model& parent, unsigned generation, int arm)
{
    require(generation > firstGeneration && generation < 1000000 && (arm == 2 || arm == 3),
            "Expected a G374+ research mutation of arm 2 or 3.");
    auto arrays = parent.archive();
    constexpr double scale = .65;
    const double driveScale = (arm == 2 ? .42 : -.24) * scale;
    const std::array<std::uint32_t, 4> pcgSeed{1989, 302, generation, unsigned(arm/2)};
    EvolutionStream driving(pcgSeed), craft(93000 + 4 * generation + arm), strategy(700 * generation + arm);
    constexpr std::pair<const char*, double> driveNoise[]{
        {"wi",.00014},{"wh",.00019},{"bi",.0003},{"bh",.0003},{"motor",.00014},{"offsets",.0002},
        {"s4",.00016},{"p5",.0004},{"p3",.000028},{"s2",.000025}};
    for (auto [key, deviation] : driveNoise) change(arrays.at(key), [&](auto& data) {
        for (auto& value : data) value = static_cast<float>(value + driveScale * driving.normal(0., deviation));
    });
    auto varyColumns = [&](const char* key, std::span<const double> deviations) {
        change(arrays.at(key), [&](auto& data) {
            for (std::size_t i = 0; i < data.size(); ++i)
                data[i] = static_cast<float>(data[i] + (driveScale * driving.normal<double>()) * deviations[i % deviations.size()]);
        });
    };
    varyColumns("tuning", std::array{.00085,.14,.003,.017,.05,.003,.04,.0015});
    varyColumns("spacing", std::array{.014,.038,.047});
    constexpr std::pair<const char*, double> craftNoise[]{
        {"rc_w1",.0025},{"rc_b1",.006},{"rc_w2",.002},{"rc_b2",.006},{"rc_wx",.003},
        {"rc_wh",.003},{"rc_bh",.007},{"rc_wo",.009},{"rc_bo",.026}};
    for (auto [key, deviation] : craftNoise) change(arrays.at(key), [&](auto& data) {
        const auto amplitude = float(deviation * (.23 * scale));
        for (auto& value : data) value += amplitude * craft.normal<float>();
    });
    if (parent.hasTrafficInputs()) {
        EvolutionStream traffic(5104000u+4*generation+unsigned(arm));
        for (const auto* key : {"wi_traffic","rc_w1_traffic"}) change(arrays.at(key),[&](auto& data) {
            for (auto& value : data) value += .002f*traffic.normal<float>();
        });
    }
    if (arrays.contains("reverse")) {
        EvolutionStream reverse(6154000u+4*generation+unsigned(arm));
        change(arrays.at("reverse"),[&](auto& data) {
            for (size_t i=0;i<data.size();++i)
                data[i]+=(i%reverseWidth<8 ? .012f : .001f)*reverse.normal<float>();
        });
    }
    change(arrays.at("tuning"), [&](auto& data) {
        const auto original = parent.floats("tuning");
        for (int i = 0; i < driversCount; ++i)
            data[i*8] = static_cast<float>(std::clamp(original[i*8] * (1 + strategy.normal(arm == 2 ? .010 : -.005, .014 * scale)), .73, 1.025));
    });
    change(arrays.at("tyre_response"), [&](auto& data) {
        for (auto& value : data) value = static_cast<float>(std::clamp(value + strategy.normal(0., .15 * scale), 0., 1.2));
    });
    change(arrays.at("pit_bias"), [&](auto& data) {
        for (int i = 0; i < driversCount; ++i)
            data[i*5+3] = static_cast<float>(data[i*5+3] + strategy.normal(arm == 2 ? .026 : -.008, .068 * scale));
    });
    const auto mask = parent.floats("pit_mask");
    for (int head : {0, 1, 3, 4}) {
        const double deviation = (head < 2 ? .007 : .014) * scale;
        auto maskIndex = [head](int i, int cell) { return (i*5+head)*128+cell; };
        change(arrays.at("pit_head"), [&](auto& data) {
            for (int i = 0; i < driversCount; ++i) {
                const double gain = 1 + strategy.normal(0., deviation);
                for (int j = 0; j < 128; ++j) {
                    const auto index = maskIndex(i, j);
                    data[index] = static_cast<float>(data[index] * gain);
                }
            }
            for (int i = 0; i < driversCount; ++i) for (int j = 0; j < 128; ++j) {
                const auto index = maskIndex(i, j);
                data[index] = static_cast<float>(data[index] + strategy.normal(0., deviation * .055) * mask[index]);
            }
        });
        if (head >= 3) change(arrays.at("pit_b"), [&](auto& data) {
            for (int i = 0; i < driversCount; ++i) for (int j = 0; j < 128; ++j) {
                const auto index = i*128+j;
                data[index] = static_cast<float>(data[index] + strategy.normal(0., deviation * .07) * mask[maskIndex(i, j)]);
            }
        });
    }
    return std::make_shared<Model>(std::move(arrays));
}

std::shared_ptr<const Model> challenger(const Model& mixed, unsigned generation)
{
    const auto push = mutate(mixed, generation, 2), ease = mutate(mixed, generation, 3);
    EvolutionStream directions(354000 + generation);
    std::array<int, driversCount> choices{};
    for (auto& choice : choices) choice = static_cast<int>(directions.next32() >> 31);
    return mix(*push, *ease, choices);
}

namespace {
// Keep the two pedal outputs together with their encoder. The other two
// motor rows are steering and shift, and p0 is the gearbox map.
std::pair<size_t,size_t> controlRange(std::string_view key,size_t width)
{
    if (key=="motor" || key=="offsets") return {0,width/2};
    if (key=="tuning") return {3,6};
    if (key=="spacing" || key=="reverse" ||
        (key.size()==2 && key[0]=='p' && key[1]>='1' && key[1]<='6')) return {0,width};
    return {0,0};
}
}

Inheritance inheritControls(std::shared_ptr<const Model> parent,const Json& lineage,unsigned generation)
{
    Inheritance result{parent};
    // A guarded grid never copies another driver's everyday controls, including
    // when it is used as the seed for a normal paired racing series.
    if (lineage.contains("independent_controls") && lineage.at("independent_controls").as_bool()) return result;
    const auto* scores=lineage.find("control_scores");
    if (!scores) return result; // Older seeds have no comparable driver results.
    DriverScores merit{};
    std::array<int,driversCount> order{};
    for (int i=0;i<driversCount;++i) {
        order[i]=i;
        merit[i]=scores->at(i).as_number();
    }
    std::stable_sort(order.begin(),order.end(),[&](int a,int b){return merit[a]>merit[b];});
    RandomStream rng(8819200u+generation);
    auto arrays=parent->archive();
    for (int i=0;i<driversCount;++i) {
        if (rng.below(3)!=0) continue;
        const int donor=order[rng.below(driversCount/4)];
        if (merit[donor]<=merit[i] || merit[donor]<=0.) continue;
        result.donors[i]=donor+7;
        for (auto& [key,tensor]:arrays) {
            const auto width=tensor.bytes.size()/driversCount/sizeof(float);
            const auto [begin,end]=controlRange(key,width);
            if (begin==end) continue;
            const auto& source=parent->archive().at(key).bytes;
            std::memcpy(tensor.bytes.data()+(i*width+begin)*sizeof(float),
                        source.data()+(donor*width+begin)*sizeof(float),(end-begin)*sizeof(float));
        }
    }
    result.model=std::make_shared<Model>(std::move(arrays));
    return result;
}

std::shared_ptr<const Model> obstacleChallenger(const Model& parent,unsigned generation)
{
    auto arrays=parent.archive();
    EvolutionStream rng(21397000u+generation);
    for (auto& [key,tensor]:arrays) {
        const auto width=tensor.bytes.size()/driversCount/sizeof(float);
        // Only the racecraft branch and the reverse head may learn in drills.
        // Even the recurrent traffic encoder feeds the everyday motor outputs.
        if (key!="reverse" && !key.starts_with("rc_")) continue;
        const float sd=key=="rc_w1_traffic"?.032f:key=="rc_bo"?.067f:
            key=="rc_wo"?.019f:key=="rc_w1"?.007f:.002f;
        change(tensor,[&](auto& data) {
            for (int i=0;i<driversCount;++i)
                for (size_t j=0;j<width;++j) {
                    const float noise=key=="reverse" && j%reverseWidth<8 ? .045f : sd;
                    data[i*width+j]+=noise*rng.normal<float>();
                }
        });
    }
    return std::make_shared<Model>(std::move(arrays));
}

} // namespace df::research
