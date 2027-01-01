#include "research_adaptive.hpp"

#include <charconv>
#include <cmath>
#include <fstream>
#include <future>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#else
#include <fcntl.h>
#include <sys/file.h>
#include <unistd.h>
#endif

namespace df::research {
namespace {

using Path = std::filesystem::path;
constexpr std::string_view seed373 = "8897c60b603c3fb79124df1839bf29409935adf7b64bc5926a1e10cedf457967";
constexpr std::string_view paceFormat = "df-research-training-1";
constexpr std::string_view fieldAverageFormat = "df-research-training-2";
constexpr std::string_view mixedFormat = "df-research-training-3";
constexpr std::string_view trafficFormat = "df-research-training-4";
constexpr std::array arms{0,5};

void require(bool condition, const char* message)
{
    if (!condition) throw std::runtime_error(message);
}

class Lock {
public:
    explicit Lock(const Path& path) {
#ifdef _WIN32
        file_ = CreateFileW(path.c_str(),GENERIC_READ|GENERIC_WRITE,FILE_SHARE_READ|FILE_SHARE_WRITE,nullptr,
                            OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr);
        if (file_ == INVALID_HANDLE_VALUE) throw std::runtime_error("Cannot open training lock.");
        OVERLAPPED range{};
        if (!LockFileEx(file_,LOCKFILE_EXCLUSIVE_LOCK|LOCKFILE_FAIL_IMMEDIATELY,0,1,0,&range)) {
            CloseHandle(file_);
            throw std::runtime_error("The training series is already in use.");
        }
#else
        file_ = open(path.c_str(),O_CREAT|O_RDWR,0600);
        if (file_ < 0) throw std::runtime_error("Cannot open training lock.");
        if (flock(file_,LOCK_EX|LOCK_NB) != 0) {
            close(file_);
            throw std::runtime_error("The training series is already in use.");
        }
#endif
    }
    ~Lock() {
#ifdef _WIN32
        CloseHandle(file_);
#else
        close(file_);
#endif
    }
    Lock(const Lock&) = delete;
    Lock& operator=(const Lock&) = delete;
private:
#ifdef _WIN32
    HANDLE file_;
#else
    int file_;
#endif
};

Path generationPath(const Path& output, unsigned gen) { return output/"Series"/("Gen"+std::to_string(gen)); }
Path armPath(const Path& generation, int arm) { return generation/("P"+std::to_string(arm)); }
Path resultPath(const Path& arm, unsigned seed) { return arm/(std::to_string(seed)+".json"); }

Json paceRules()
{
    return Json::object({{"version",1},{"push",.010},{"ease",-.005},{"crash_cost",30},{"seconds_per_point",1},
                         {"minimum_classified",24},{"pace_gain",.25},{"extra_crash_gain",.50}});
}

TrainingScoring scoringFor(const Json& configured)
{
    const auto format = configured.at("format").as_string();
    if (format == paceFormat) return TrainingScoring::pace;
    require(format == fieldAverageFormat || format == mixedFormat || format == trafficFormat,
            "This output is not a native training series.");
    return TrainingScoring::distanceAndPosition;
}

Json pairingRules()
{
    return Json::object({{"rounds",trainingRounds},{"wins_required",requiredRoundWins},
                         {"grid","shuffled"},{"race_order","random-sequential"}});
}

Json upgradeConfig(Json configured)
{
    const auto format = configured.at("format").as_string();
    if (format == fieldAverageFormat) configured["pairing"] = pairingRules();
    if (format == fieldAverageFormat || format == mixedFormat) {
        configured["format"] = trafficFormat;
        configured["traffic_inputs"] = 1;
    }
    return configured;
}

Json config(const Checkpoint& grid, const Checkpoint& mixed, std::string_view simulator, TrainingScoring scoring)
{
    const bool pace = scoring == TrainingScoring::pace;
    auto configured = Json::object({{"format",pace ? paceFormat : trafficFormat},{"source_generation",grid.generation()},
        {"source_sha256",grid.hash()},{"source_mixed_sha256",mixed.hash()},{"simulator",simulator},
        {"laps",raceRules.laps},{"required_stops",raceRules.requiredStops},{"cars",driversCount},{"candidates",Json::array({0,5})}});
    if (pace) configured["pace_rules"] = paceRules();
    else {
        configured["scoring"] = Json::object({{"method","distance-and-position"},{"distance_points",100},
                                               {"first_place_points",100},{"last_place_points",0}});
        configured["pairing"] = pairingRules();
        configured["traffic_inputs"] = 1;
    }
    return configured;
}

std::array<Checkpoint,2> loadSeed(const Path& path)
{
    auto grid = Checkpoint::load(path/"GRID"), mixed = Checkpoint::load(path/"Mixed");
    require(grid.generation() == mixed.generation(),"Seed GRID and Mixed do not share a generation.");
    if (grid.generation() == firstGeneration)
        require(grid.hash() == seed373 && mixed.hash() == seed373,"The G373 checkpoint does not match the five-lap founder.");
    return {std::move(grid),std::move(mixed)};
}

void copyMissing(const Path& source, const Path& destination)
{
    if (std::filesystem::exists(destination)) return;
    const auto size = std::filesystem::file_size(source);
    require(size > 0 && size < 32u<<20,"Invalid research seed file size.");
    std::ifstream file(source,std::ios::binary);
    std::string bytes(static_cast<std::size_t>(size),'\0');
    require(bool(file.read(bytes.data(),static_cast<std::streamsize>(bytes.size()))),"Cannot read the research seed file.");
    write_file_atomic(destination,bytes);
}

bool savedSeed(const Path& dir)
{
    for (auto branch : {"GRID","Mixed"})
        for (auto file : {"actor.npz","lineage.json"}) if (!std::filesystem::is_regular_file(dir/branch/file)) return false;
    return true;
}

std::vector<unsigned> completed(const Path& output, unsigned seed)
{
    std::vector<unsigned> results;
    const auto series = output/"Series";
    if (!std::filesystem::is_directory(series)) return results;
    for (const auto& path : std::filesystem::directory_iterator(series)) {
        if (!path.is_directory() || !std::filesystem::is_regular_file(path.path()/"selection.json")) continue;
        const auto name = path.path().filename().string();
        if (!name.starts_with("Gen")) continue;
        unsigned generation = 0;
        auto parse = std::from_chars(name.data()+3,name.data()+name.size(),generation);
        if (parse.ec == std::errc{} && parse.ptr == name.data()+name.size() && generation > seed)
            results.push_back(generation);
    }
    std::sort(results.begin(),results.end());
    for (std::size_t i = 0; i < results.size(); ++i)
        require(results[i] == seed+i+1,"The completed research generation sequence is not contiguous.");
    return results;
}

std::optional<int> winningArm(const Json& row)
{
    const auto* value = row.find("winner");
    if (!value) return std::nullopt;
    const auto winner = value->get<int>();
    require(winner == 0 || winner == 5,"Invalid research selection winner.");
    return winner;
}

const Json::Array& candidateArms(const Json& row)
{
    const auto& candidates = row.at("arms").as_array();
    require(candidates.size() == 2 && candidates[0].at("arm").as_integer() == 0 &&
            candidates[1].at("arm").as_integer() == 5,"Research selection requires arms P0 and P5.");
    return candidates;
}

std::array<Checkpoint,2> selected(const Path& dir, const Json& row, unsigned generation)
{
    auto pair = loadSeed(dir);
    const auto& candidates = candidateArms(row);
    require(pair[0].generation() == generation && row.at("generation").get<unsigned>() == generation &&
            recordedCase(row).generation == generation &&
            pair[0].hash() == row.at("grid").as_string(),
            "Selected research checkpoint is inconsistent.");
    const auto& choices = row.at("driver_choices");
    require(choices.as_array().size() == driversCount && choices == pair[1].lineage.at("choices"),
            "Selected mixed field lineage is inconsistent.");
    if (const auto winner = winningArm(row)) {
        require(pair[0].hash() == candidates[*winner == 0 ? 0 : 1].at("sha256").as_string(),
                "Selected grid differs from its recorded candidate.");
    } else {
        require(row.at("grid_source").as_string() == "Mixed" && pair[0].lineage == pair[1].lineage,
                "The incumbent must match the saved mixed field.");
        const auto& rounds = row.at("rounds").as_array();
        for (int i = 0; i < driversCount; ++i) {
            int challengerWins = 0;
            for (const auto& round : rounds) {
                const int arm = round.at("driver_choices").at(i).get<int>();
                require(arm == 0 || arm == 5,"Invalid driver choice in training round.");
                challengerWins += arm == 5;
            }
            require(choices.at(i).get<int>() == (challengerWins >= requiredRoundWins ? 5 : 0),
                    "The mixed field does not match the best-of-three driver choices.");
        }
    }
    return pair;
}

std::array<Checkpoint,2> selected(const Path& dir, unsigned generation)
{
    return selected(dir,read_json(dir/"selection.json"),generation);
}

RaceResult evaluate(const Path& dir, const Case& conditions, const Checkpoint& checkpoint,
                    std::string_view simulator, const Evaluate& run)
{
    const auto path = resultPath(dir,conditions.seed);
    if (std::filesystem::exists(path)) {
        const auto saved = read_json(path);
        require(saved.at("version").as_string() == "df-research-1" && saved.at("simulator").as_string() == simulator &&
                saved.at("sha256").as_string() == checkpoint.hash(),"Cached research race uses different physics or weights.");
        auto result = RaceResult::from(saved);
        require(result.raceCase.json() == conditions.json(),"Cached research race uses different starting conditions.");
        return result;
    }
    auto result = run(checkpoint.model,conditions);
    require(result.raceCase.json() == conditions.json(),"Research simulation returned a different race case.");
    result.classify();
    result.verify();
    write_json_atomic(path,result.json(checkpoint.hash(),simulator));
    return result;
}

std::string csvCell(const Json& cell)
{
    if (cell.is_null()) return {};
    if (cell.is_bool()) return cell.as_bool() ? "True" : "False";
    auto value = cell.is_string() ? cell.as_string() : cell.dump();
    if (value.find_first_of("\"\r\n,") == std::string::npos) return value;
    std::string escaped = "\"";
    for (auto c : value) {
        escaped += c;
        if (c == '"') escaped += '"';
    }
    escaped += '"';
    return escaped;
}

void csvRow(std::string& output, const Json& row, std::span<const char* const> columns)
{
    bool first = true;
    for (const auto* key : columns) {
        if (!first) output += ',';
        first = false;
        if (const auto* value = row.find(key)) output += csvCell(*value);
    }
    output += "\r\n";
}

void csvHeader(std::string& output, std::span<const char* const> columns)
{
    output = "\xef\xbb\xbf";
    bool first = true;
    for (const auto* column : columns) {
        if (!first) output += ',';
        first = false;
        output += column;
    }
    output += "\r\n";
}

void statistics(const Path& output, const std::vector<unsigned>& generations, TrainingScoring scoring)
{
    if (generations.empty()) return;
    constexpr const char* generationColumns[]{"generation","seed","grid_type","laps","required_stops","selected","arm","sha256",
        "starts","finishers","calls","entries","changes","rejoins","pit_finish","clean_finish","miss","early","unsafe",
        "crews_waited","contacts","crashes","invalid","legal_finishes","laps_completed","wall_hits","average_merit","median_flying_lap","round"};
    constexpr const char* driverColumns[]{"generation","seed","group","car","grid","position","track_position","points","elapsed_s",
        "laps","lap_times","reason","crash","contacts","walls","attempts","tyres_changed","rejoined","early_release","unsafe_release",
        "queued_s","exit_wait_s","pit_penalty","selection_score","retained","round"};
    const bool pace = scoring == TrainingScoring::pace;
    const auto raceColumns = std::span(generationColumns).first(std::size(generationColumns)-(pace?1:0));
    const auto carColumns = std::span(driverColumns).first(std::size(driverColumns)-(pace?2:0));
    std::string races, drivers;
    csvHeader(races,raceColumns);
    csvHeader(drivers,carColumns);
    auto round3 = [](double value) { return std::nearbyint(value*1000.)/1000.; };
    for (auto generation : generations) {
        const auto dir = generationPath(output,generation);
        const auto selection = read_json(dir/"selection.json");
        const auto winner = winningArm(selection);
        const auto* pairedRounds = selection.find("rounds");
        const auto rounds = pairedRounds ? pairedRounds->as_array() : Json::Array{selection};
        for (const auto& round : rounds) {
            const auto conditions = Case::from(round.at("case"));
            const auto roundNumber = round.value("round",Json());
            for (auto row : candidateArms(round)) {
                const auto arm = row.at("arm").get<int>();
                row["generation"] = generation;
                row["seed"] = conditions.seed;
                row["grid_type"] = conditions.kind;
                row["laps"] = raceRules.laps;
                row["required_stops"] = raceRules.requiredStops;
                row["selected"] = winner ? Json(arm == *winner) : Json(nullptr);
                row["round"] = roundNumber;
                csvRow(races,row,raceColumns);
                const auto stored = read_json(resultPath(armPath(dir,arm),conditions.seed));
                require(stored.at("sha256") == row.at("sha256"),"Research race statistics do not match the tested weights.");
                const auto race = RaceResult::from(stored);
                const auto label = "P"+std::to_string(arm)+(arm == winner ? " selected" : "");
                for (const auto& d : race.drivers) {
                    const auto& p = d.pit;
                    const auto points = pace ? Json(d.classifiedPosition ? 27-d.classifiedPosition : 0)
                                             : Json(positionScore(d.classifiedPosition));
                    const auto retained = selection.at("driver_choices").at(d.number-7).get<int>() == arm;
                    const auto entry = Json::object({{"generation",generation},{"seed",conditions.seed},{"group",label},{"car",d.number},
                        {"grid",d.slot},{"position",d.classifiedPosition?Json(d.classifiedPosition):Json(nullptr)},
                        {"track_position",d.detail.value("position",Json{})},{"points",points},
                        {"elapsed_s",d.finish?Json(*d.finish):Json(nullptr)},{"laps",d.laps.size()},
                        {"lap_times",Json::array({d.laps.begin(),d.laps.end()})},{"reason",d.detail.value("reason",Json{})},
                        {"crash",d.crash},{"contacts",d.contacts},{"walls",d.walls},{"attempts",p.attempts},{"tyres_changed",p.stops},
                        {"rejoined",p.rejoined},{"early_release",p.early},{"unsafe_release",p.unsafe},{"queued_s",round3(p.queued)},
                        {"exit_wait_s",round3(p.exitWait)},{"pit_penalty",p.detail.value("errors",Json{})},
                        {"selection_score",round3(trainingScore(d,scoring))},{"retained",retained},{"round",roundNumber}});
                    csvRow(drivers,entry,carColumns);
                }
            }
        }
    }
    write_file_atomic(output/"Generations.csv",races);
    write_file_atomic(output/"Driver statistics.csv",drivers);
}

struct PairedResult {
    Selection selection;
    Json arms;
    std::array<DriverScores,2> scores{};
};

PairedResult runPair(const TrainingOptions& options, const Evaluate& run, const Path& generation,
                     const Checkpoint& incumbent, const Checkpoint& candidate, const PairedStart& pair, TrainingScoring scoring)
{
    auto race = [&](const Checkpoint& weights, int arm) {
        return evaluate(armPath(generation,arm),pair.conditions,weights,options.simulator,run);
    };
    RaceResult first, second;
    if (scoring == TrainingScoring::pace && options.workers == 2) {
        auto pending = std::async(std::launch::async,[&] { return race(incumbent,0); });
        second = race(candidate,5);
        first = pending.get();
    } else {
        for (const auto arm : pair.order) {
            if (arm == 0) first = race(incumbent,0);
            else second = race(candidate,5);
        }
    }
    auto a = totals(first,scoring), b = totals(second,scoring);
    a["arm"] = 0;
    b["arm"] = 5;
    a["sha256"] = incumbent.hash();
    b["sha256"] = candidate.hash();
    PairedResult result{select(first,second,scoring),Json::array({a,b})};
    if (options.adaptiveRecovery) {
        for (const auto& d:first.drivers) result.scores[0].at(d.number-7)=trainingScore(d,scoring);
        for (const auto& d:second.drivers) result.scores[1].at(d.number-7)=trainingScore(d,scoring);
    }
    return result;
}

void trainGeneration(const TrainingOptions& options, const Evaluate& run, unsigned number,
                     const std::array<Checkpoint,2>& previous, TrainingScoring scoring)
{
    const bool pace = scoring == TrainingScoring::pace;
    const auto conditions = pace ? schedule(number) : shuffledPair(number,1).conditions;
    const auto base = generationPath(options.output,number);
    auto parent = previous[0].generations();
    std::array<unsigned,driversCount> child{};
    child.fill(number);
    const auto parentDir = generationPath(options.output,number-1)/"GRID";
    const bool adaptive=options.adaptiveRecovery && !pace;
    auto prepare=[&](const Checkpoint& ck) {
        if (adaptive) return withRecoveryInputs(ck.model);
        return pace ? ck.model : withTrafficInputs(ck.model);
    };
    const auto incumbentModel=prepare(previous[0]);
    auto source=previous[1].model==previous[0].model ? incumbentModel : prepare(previous[1]);
    auto inheritance=adaptive ? inheritControls(source,previous[1].lineage,number) : Inheritance{source};
    std::array<DriverScores,2> scores{};
    if (incumbentModel == previous[0].model) copyMissing(parentDir/"actor.npz",armPath(base,0)/"actor.npz");
    const auto fields = [&](int arm) { return Json::Object{{"seed",conditions.seed},{"generation",number},
                                                        {"parent",previous[0].hash()},{"arm",arm}}; };
    const auto incumbent = Checkpoint::save(armPath(base,0),incumbentModel,parent,fields(0));
    auto childFields=fields(5);
    if (adaptive) childFields["control_donors"]=inheritance.labels();
    const auto candidate = Checkpoint::save(armPath(base,5),challenger(*inheritance.model,number),child,childFields);
    auto record = Json::object({{"generation",number},{"case",conditions.json()}});
    std::optional<int> winner;
    std::array<int,driversCount> selectedArms{};
    if (pace) {
        if (options.progress) options.progress("Starting G"+std::to_string(number)+" on the "+conditions.kind+" grid.");
        auto result = runPair(options,run,base,incumbent,candidate,{conditions,arms},scoring);
        selectedArms = result.selection.drivers;
        winner = result.selection.winner;
        record["arms"] = std::move(result.arms);
        record["comparison"] = result.selection.comparison();
    } else {
        std::array<int,driversCount> challengerWins{};
        Json rounds = Json::array();
        for (int round = 1; round <= trainingRounds; ++round) {
            const auto pair = shuffledPair(number,round);
            if (options.progress)
                options.progress("Starting G"+std::to_string(number)+" round "+std::to_string(round)+
                                 " on the shuffled grid, P"+std::to_string(pair.order[0])+" then P"+std::to_string(pair.order[1])+".");
            auto result = runPair(options,run,base,incumbent,candidate,pair,scoring);
            const auto& choices = result.selection.drivers;
            for (int arm=0;arm<2;++arm)
                for (int i=0;i<driversCount;++i) scores[arm][i]+=result.scores[arm][i];
            for (int i = 0; i < driversCount; ++i) challengerWins[i] += choices[i] == 5;
            rounds.push_back(Json::object({{"round",round},{"case",pair.conditions.json()},
                {"race_order",Json::array({pair.order[0],pair.order[1]})},{"arms",std::move(result.arms)},
                {"driver_choices",Json::array({choices.begin(),choices.end()})}}));
        }
        for (int i = 0; i < driversCount; ++i) selectedArms[i] = challengerWins[i] >= requiredRoundWins ? 5 : 0;
        record["arms"] = Json::array({Json::object({{"arm",0},{"sha256",incumbent.hash()}}),
                                      Json::object({{"arm",5},{"sha256",candidate.hash()}})});
        record["comparison"] = Json::object({{"rule","best-of-three"},{"wins_required",requiredRoundWins}});
        record["rounds"] = std::move(rounds);
        record["grid_source"] = "Mixed";
        record["simulator"] = options.simulator;
    }
    std::array<int,driversCount> choices{};
    auto mixedGenerations = incumbent.generations();
    for (int i = 0; i < driversCount; ++i) {
        choices[i] = selectedArms[i] == 5;
        if (choices[i]) mixedGenerations[i] = number;
    }
    const auto ids = Json::array({selectedArms.begin(),selectedArms.end()});
    Json::Object mixedFields{{"generation",number},{"choices",ids}};
    if (adaptive) {
        Json merit=Json::array();
        for (int i=0;i<driversCount;++i) merit.push_back(scores[choices[i]][i]);
        mixedFields["control_scores"]=merit;
        if (previous[1].lineage.contains("independent_controls") &&
            previous[1].lineage.at("independent_controls").as_bool()) {
            mixedFields["independent_controls"]=true;
            record["independent_controls"]=true;
        }
        mixedFields["control_donors"]=inheritance.labels();
        record["control_donors"]=inheritance.labels();
    }
    const auto mixed = Checkpoint::save(base/"Mixed",mix(*incumbent.model,*candidate.model,choices),mixedGenerations,mixedFields);
    const Checkpoint* accepted = &mixed;
    auto acceptedDir = base/"Mixed";
    auto gridFields = mixedFields;
    if (winner) {
        accepted = *winner == 5 ? &candidate : &incumbent;
        acceptedDir = armPath(base,*winner);
        gridFields = fields(*winner);
        record["winner"] = *winner;
    }
    copyMissing(acceptedDir/"actor.npz",base/"GRID"/"actor.npz");
    const auto grid = Checkpoint::save(base/"GRID",accepted->model,accepted->generations(),std::move(gridFields));
    require(grid.hash() == accepted->hash(),"Saved incumbent differs from the selected weights.");
    record["grid"] = grid.hash();
    record["driver_choices"] = ids;
    write_json_atomic(base/"selection.json",record);
    if (options.progress) {
        const auto source = winner ? " from arm P"+std::to_string(*winner) : " as the mixed incumbent";
        options.progress("Saved G"+std::to_string(number)+source+".");
    }
}

} // namespace

std::array<Checkpoint,2> verifiedSeed(const Path& seed)
{
    return loadSeed(seed);
}

Checkpoint verifiedMixedGrid(const Path& generation, const Json& selection)
{
    require(!winningArm(selection),"Expected a mixed research grid.");
    auto pair = selected(generation,selection,selection.at("generation").get<unsigned>());
    return std::move(pair[0]);
}

Json status(const std::filesystem::path& output,const std::filesystem::path& seedDirectory)
{
    if (!std::filesystem::exists(output/"training.json")) {
        require(!std::filesystem::exists(output/"Series"),"Missing native training configuration. Choose the native series root.");
        const auto initial=seedDirectory.empty()?firstGeneration:loadSeed(seedDirectory)[0].generation();
        return Json::object({{"generation",initial},{"completed_races",0},{"configured",false},
                             {"source_generation",initial},{"scoring","distance-and-position"},{"incumbent_selection","mixed"},
                             {"rounds_per_generation",trainingRounds},{"races_per_generation",2*trainingRounds},
                             {"traffic_inputs",1}});
    }
    const auto configured = read_json(output/"training.json");
    const auto scoring = scoringFor(configured);
    if (!seedDirectory.empty()) {
        const auto weights=loadSeed(seedDirectory);
        require(config(weights[0],weights[1],configured.at("simulator").as_string(),scoring)==upgradeConfig(configured),
                "Requested checkpoint does not match the native series.");
    }
    const auto seed = configured.at("source_generation").get<unsigned>();
    const auto generations = completed(output,seed);
    const auto newest = generations.empty() ? seed : generations.back();
    Json latest;
    if (newest > seed) latest = read_json(generationPath(output,newest)/"selection.json");
    int finished = 0;
    const auto next = generationPath(output,newest+1);
    const auto format = configured.at("format").as_string();
    const bool mixed = format == mixedFormat || format == trafficFormat;
    const int rounds = mixed ? trainingRounds : 1;
    if (newest+1 < 1000000) {
        for (int round = 1; round <= rounds; ++round) {
            const auto conditions = mixed ? shuffledPair(newest+1,round).conditions : schedule(newest+1);
            for (int arm : arms) finished += std::filesystem::is_regular_file(resultPath(armPath(next,arm),conditions.seed));
        }
    }
    return Json::object({{"generation",newest},{"completed_races",finished},{"configured",true},
                         {"simulator",configured.at("simulator")},
                         {"scoring",scoring == TrainingScoring::pace ? "pace" : "distance-and-position"},
                         {"incumbent_selection",mixed ? "mixed" : "field"},
                         {"rounds_per_generation",rounds},{"races_per_generation",2*rounds},
                         {"traffic_inputs",format == trafficFormat ? 1 : 0},
                         {"laps",configured.at("laps")},{"required_stops",configured.at("required_stops")},
                         {"source_generation",seed},{"latest_selection",std::move(latest)}});
}

Json train(const TrainingOptions& options, const Evaluate& evaluateRace)
{
    require(!options.output.empty() && !options.simulator.empty() && options.through > firstGeneration &&
            options.through < 1000000 && (options.workers == 1 || options.workers == 2) && bool(evaluateRace),
            "Invalid five-lap research trainer options.");
    const auto& output = options.output;
    std::filesystem::create_directories(output);
    Lock lock(output/"training.lock");
    const auto path = output/"training.json";
    auto scoring = TrainingScoring::distanceAndPosition;
    Json configured;
    bool upgrading = false;
    if (!std::filesystem::exists(path)) {
        require(!std::filesystem::exists(output/"Series"),"Choose a new directory for native training.");
        require(!options.seed.empty(),"A new research series requires a verified seed directory.");
        const auto seed = loadSeed(options.seed);
        require(options.through >= seed[0].generation(),"The target precedes the research seed.");
        configured = config(seed[0],seed[1],options.simulator,scoring);
        write_json_atomic(path,configured);
    } else {
        configured = read_json(path);
        scoring = scoringFor(configured);
        const auto format = configured.at("format").as_string();
        upgrading = format == fieldAverageFormat || format == mixedFormat;
        if (upgrading) configured = upgradeConfig(std::move(configured));
        require(configured.at("simulator").as_string() == options.simulator,
                "The research output uses different training rules or simulation. Choose a separate output directory.");
        if (!options.seed.empty()) {
            const auto supplied=loadSeed(options.seed);
            require(config(supplied[0],supplied[1],options.simulator,scoring)==configured,
                    "The supplied seed does not match this research series.");
        }
    }
    const auto seedNumber = configured.at("source_generation").get<unsigned>();
    const auto destination = generationPath(output,seedNumber);
    if (!savedSeed(destination)) {
        require(!options.seed.empty(),"Resume seed preparation by supplying the original verified source directory.");
        const auto seed = loadSeed(options.seed);
        require(config(seed[0],seed[1],options.simulator,scoring) == configured,"The supplied seed does not match this research series.");
        for (auto branch : {"GRID","Mixed"}) for (auto filename : {"actor.npz","lineage.json"})
            copyMissing(options.seed/branch/filename,destination/branch/filename);
    }
    auto previous = loadSeed(destination);
    require(config(previous[0],previous[1],options.simulator,scoring) == configured,"Invalid native research training configuration.");
    auto generations = completed(output,seedNumber);
    const auto newest = generations.empty() ? seedNumber : generations.back();
    if (!generations.empty()) previous = selected(generationPath(output,newest),newest);
    if (upgrading) {
        // Preserve pending races and weights from the previous input layout.
        const auto next = generationPath(output,newest+1);
        if (std::filesystem::exists(next)) {
            const auto series = std::filesystem::canonical(output/"Series");
            const auto pending = series/next.filename();
            auto archived = pending;
            archived += "-before-traffic-inputs";
            require(std::filesystem::canonical(next) == pending && !std::filesystem::exists(archived),
                    "The pending generation could not be archived within the training series.");
            std::filesystem::rename(pending,archived);
        }
        write_json_atomic(path,configured);
    }
    // The selection is the commit marker. Rebuild CSVs if an interruption
    // happened after committing a generation but before exporting its rows.
    statistics(output,generations,scoring);
    for (unsigned number = newest+1; number <= options.through; ++number) {
        trainGeneration(options,evaluateRace,number,previous,scoring);
        previous = selected(generationPath(output,number),number);
        generations.push_back(number);
        statistics(output,generations,scoring);
    }
    return df::research::status(output);
}

} // namespace df::research
