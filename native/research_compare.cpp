#include "research_compare.hpp"
#include "pit_crew.hpp"

#include <cmath>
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

namespace fs = std::filesystem;
constexpr std::string_view founder = "8897c60b603c3fb79124df1839bf29409935adf7b64bc5926a1e10cedf457967";
constexpr std::string_view originalSnapshot = "8cb433cea73af7ad2208f456b0edc0f7f06d6c5997c18a043eaad03ccacb25bb";
constexpr std::string_view originalVersion = "RC3";
constexpr std::string_view cacheVersion = "df-research-comparison-1";
constexpr std::string_view originalSource = "archived-results", nativeSource = "native-simulation";
constexpr std::size_t raceFileLimit = 16u << 20;

void require(bool condition,std::string_view message)
{
    if (!condition) throw std::runtime_error(std::string(message));
}

class ComparisonLock {
public:
    explicit ComparisonLock(const fs::path& path) {
#ifdef _WIN32
        file_ = CreateFileW(path.c_str(),GENERIC_READ|GENERIC_WRITE,0,nullptr,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr);
        require(file_ != INVALID_HANDLE_VALUE,"Cannot lock the five-lap comparison directory.");
#else
        file_ = open(path.c_str(),O_CREAT|O_RDWR,0600);
        require(file_ >= 0,"Cannot open the five-lap comparison lock.");
        if (flock(file_,LOCK_EX|LOCK_NB) != 0) {
            close(file_);
            throw std::runtime_error("The five-lap comparison directory is in use.");
        }
#endif
    }
    ~ComparisonLock() {
#ifdef _WIN32
        CloseHandle(file_);
#else
        close(file_);
#endif
    }
    ComparisonLock(const ComparisonLock&) = delete;
    ComparisonLock& operator=(const ComparisonLock&) = delete;
private:
#ifdef _WIN32
    HANDLE file_;
#else
    int file_;
#endif
};

std::uint32_t checksum(const Json& document)
{
    const auto bytes = document.dump();
    return npz::crc32({reinterpret_cast<const std::uint8_t*>(bytes.data()),bytes.size()});
}

void requireNewDirectory(const fs::path& directory)
{
    if (!fs::exists(directory)) return;
    for (const auto& item : fs::directory_iterator(directory)) {
        const auto name = item.path().filename().string();
        const bool staging = item.is_regular_file() && name.starts_with("comparison-cache.json.") &&
#ifdef _WIN32
                             name.ends_with(".tmp");
#else
                             name.size() == std::string_view("comparison-cache.json.").size()+6;
#endif
        require(name == "comparison.lock" || staging,"Choose an empty directory for the native comparison.");
    }
}

bool close(double left,double right) { return std::abs(left-right) < 1e-9; }

void verifyService(const DriverResult& driver,unsigned seed)
{
    const PitCrew crew(seed,(driver.number-7)/2);
    int stop = 0;
    for (const auto& visit : driver.pit.detail.at("visits").as_array()) {
        ++stop;
        if (!visit.at("completed").as_bool()) continue;
        const auto elapsed = visit.at("end").as_number()-visit.at("start").as_number();
        if (!visit.contains("crew_finished")) {
            require(std::abs(elapsed-7.) < .00001,"Invalid original seven-second tyre change.");
            continue;
        }
        const auto plan = crew.schedule(driver.number,stop);
        require(visit.at("service_ticks").get<unsigned>() == plan.ticks && plan.complete(elapsed),
                "Research tyre change differs from its seeded crew schedule.");
        const auto jobs = plan.jobs();
        const auto& finished = visit.at("crew_finished");
        require(finished.as_object().size() == jobs.size(),"Wrong number of completed pit crew jobs.");
        for (const auto& [name,time] : jobs.as_object())
            require(close(finished.at(name).as_number(),time.as_number()),"Unexpected research pit crew job timing.");
        const auto mistakes = plan.corrections();
        const auto& corrections = visit.at("corrections");
        require(corrections.as_object().size() == mistakes.size(),"Unexpected research pit crew corrections.");
        for (const auto& [name,retry] : mistakes.as_object()) {
            const auto& observed = corrections.at(name);
            require(observed.at("action") == retry.at("action"),"Unexpected pit crew correction action.");
            for (const auto* time : {"start","end","point","reset"})
                require(close(observed.at(time).as_number(),retry.at(time).as_number()),"Unexpected pit crew correction timing.");
        }
    }
}

void verifyCalls(const RaceResult& result)
{
    for (const auto& driver : result.drivers) {
        unsigned calls = 0;
        for (const auto& call : driver.pit.detail.at("call_log").as_array()) {
            require(call.as_array().size() == 4 && call.at(0).as_number() >= 0. &&
                    call.at(0).as_number() <= result.ticks*tickSeconds+.0001 &&
                    call.at(1).get<unsigned>() >= 1 && call.at(1).get<unsigned>() <= lapCount && call.at(2).is_number(),
                    "Invalid pit call in five-lap comparison.");
            calls += call.at(3).as_bool();
        }
        require(calls == unsigned(driver.pit.attempts),"Pit call log and attempt count differ.");
        const auto& reason = driver.detail.at("reason");
        require(reason.is_null() || reason.is_string(),"Invalid retirement reason in five-lap comparison.");
    }
}

void verifyIdentity(const Json& document,const Case& start,std::string_view modelHash,std::string_view circuit)
{
    require(document.at("sha256").as_string() == modelHash && document.at("case") == start.json() &&
            document.at("circuit_snapshot").as_string() == circuit &&
            document.at("standard").as_bool() == (start.kind == "standard"),
            "Race weights, circuit or starting conditions differ from the five-lap comparison.");
}

Checkpoint selectedGrid(const fs::path& directory)
{
    const auto selected = read_json(directory/"selection.json",raceFileLimit);
    if (selected.contains("grid_source")) return verifiedMixedGrid(directory,selected);
    auto weights = Checkpoint::load(directory/"GRID");
    const auto generation = selected.at("generation").get<unsigned>();
    const auto arm = selected.at("winner").get<int>();
    const auto& arms = selected.at("arms").as_array();
    require((arm == 0 || arm == 5) && arms.size() == 2 && arms[0].at("arm").as_integer() == 0 &&
            arms[1].at("arm").as_integer() == 5 && generation > firstGeneration && generation == weights.generation() &&
            weights.lineage.at("arm").get<int>() == arm && weights.lineage.at("seed").get<unsigned>() == schedule(generation).seed &&
            selected.at("case") == schedule(generation).json() && selected.at("grid").as_string() == weights.hash() &&
            arms[arm == 0 ? 0 : 1].at("sha256").as_string() == weights.hash(),
            "Candidate must be a verified selected five-lap GRID checkpoint.");
    return weights;
}

Json describeCases()
{
    Json cases = Json::array();
    for (auto seed : validationSeeds) cases.push_back(validationSchedule(seed).json());
    return cases;
}

void progress(const ComparisonOptions& options,std::string_view message)
{
    if (options.progress) options.progress(message);
}

RaceResult nativeRace(const ComparisonOptions& options,const Checkpoint& weights,const Case& start,const Evaluate& run)
{
    const auto generation = "G"+std::to_string(weights.generation());
    const auto label = generation+" seed "+std::to_string(start.seed)+" ("+start.kind+")";
    const auto file = options.output/"Native"/generation/(std::to_string(start.seed)+".json");
    if (fs::exists(file)) {
        auto stored = read_json(file,raceFileLimit);
        const auto digest = stored.at("comparison_crc32").get<std::uint32_t>();
        stored.as_object().erase("comparison_crc32");
        require(digest == checksum(stored) && stored.at("version").as_string() == "df-research-1" &&
                stored.at("simulator").as_string() == options.simulator,"Invalid or incompatible five-lap comparison cache.");
        verifyIdentity(stored,start,weights.hash(),options.circuit);
        auto race = RaceResult::from(stored);
        verifyCalls(race);
        progress(options,"Reused native "+label+".");
        return race;
    }

    progress(options,"Starting native "+label+".");
    auto race = run(weights.model,start);
    race.verify();
    verifyCalls(race);
    auto stored = race.json(weights.hash(),options.simulator);
    verifyIdentity(stored,start,weights.hash(),options.circuit);
    stored["comparison_crc32"] = checksum(stored);
    write_json_atomic(file,stored);
    progress(options,"Completed native "+label+".");
    return race;
}

std::string csvCell(const Json& value)
{
    if (value.is_null()) return {};
    if (value.is_bool()) return value.as_bool() ? "True" : "False";
    const auto text = value.is_string() ? value.as_string() : value.dump();
    if (text.find_first_of("\"\r\n,") == std::string::npos) return text;
    std::string escaped = "\"";
    for (char c : text) {
        escaped += c;
        if (c == '"') escaped += c;
    }
    return escaped+'"';
}

class Csv {
public:
    explicit Csv(std::initializer_list<const char*> columns) : columns_(columns) {
        Json header = Json::object();
        for (const auto* column : columns_) header[column] = column;
        append(header);
    }
    void append(const Json& row) {
        for (auto key = columns_.begin(); key != columns_.end(); ++key) {
            if (key != columns_.begin()) bytes_ += ',';
            bytes_ += csvCell(row.at(*key));
        }
        bytes_ += "\r\n";
    }
    void save(const fs::path& file) const { write_file_atomic(file,bytes_); }
private:
    std::vector<const char*> columns_;
    std::string bytes_ = "\xef\xbb\xbf";
};

class Reports {
public:
    void field(std::string_view source,std::string_view simulator,const Checkpoint& weights,const ValidationRaces& races) {
        const auto generation = weights.generation();
        for (const auto& race : races) {
            auto row = paceSummary({&race,1});
            row["source"] = source;
            row["simulator"] = simulator;
            row["generation"] = generation;
            row["sha256"] = weights.hash();
            row["seed"] = race.raceCase.seed;
            row["grid"] = race.raceCase.kind;
            row["physics_ticks"] = race.ticks;
            races_.append(row);
            for (const auto& d : race.drivers) {
                const auto& p = d.pit;
                const auto round3 = [](double value) { return std::nearbyint(value*1000.)/1000.; };
                drivers_.append(Json::object({{"source",source},{"simulator",simulator},
                    {"generation",generation},{"seed",race.raceCase.seed},{"group","validation"},{"car",d.number},
                    {"grid",d.slot},{"position",d.classifiedPosition ? Json(d.classifiedPosition) : Json()},
                    {"track_position",d.detail.at("position")},{"points",d.classifiedPosition ? 27-d.classifiedPosition : 0},
                    {"elapsed_s",d.finish ? Json(*d.finish) : Json()},{"laps",d.laps.size()},
                    {"lap_times",Json::array({d.laps.begin(),d.laps.end()})},{"reason",d.detail.at("reason")},
                    {"crash",d.crash},{"contacts",d.contacts},{"walls",d.walls},{"attempts",p.attempts},
                    {"tyres_changed",p.stops},{"rejoined",p.rejoined},{"early_release",p.early},{"unsafe_release",p.unsafe},
                    {"queued_s",round3(p.queued)},{"exit_wait_s",round3(p.exitWait)},{"pit_penalty",p.detail.at("errors")},
                    {"selection_score",round3(merit(d,generation > firstGeneration))}}));
            }
        }
    }
    void matched(std::string_view source,std::string_view simulator,const MatchedPace& report) {
        for (auto lap : report.laps) {
            lap["source"] = source;
            lap["simulator"] = simulator;
            laps_.append(lap);
        }
    }
    void save(const fs::path& output) const {
        races_.save(output/"Races.csv");
        drivers_.save(output/"Drivers.csv");
        laps_.save(output/"Matched laps.csv");
    }
private:
    Csv races_{{"source","simulator","generation","sha256","seed","grid","physics_ticks","starts","classified",
        "completed_laps","crashes","stranded","crash_pct","crashes_per_100_completed_laps","contacts","median_laps_2_5_s",
        "nonpit_laps","median_nonpit_s","mean_nonpit_s","best_nonpit_s"}};
    Csv drivers_{{"source","simulator","generation","seed","group","car","grid","position","track_position","points",
        "elapsed_s","laps","lap_times","reason","crash","contacts","walls","attempts","tyres_changed","rejoined",
        "early_release","unsafe_release","queued_s","exit_wait_s","pit_penalty","selection_score"}};
    Csv laps_{{"source","simulator","seed","grid","car","lap","baseline_s","candidate_s","delta_s"}};
};

} // namespace

ValidationRaces archivedValidation(const fs::path& directory,std::string_view modelHash)
{
    ValidationRaces races;
    for (std::size_t i = 0; i < races.size(); ++i) {
        const auto start = validationSchedule(validationSeeds[i]);
        const auto file = directory/(std::to_string(start.seed)+".json");
        try {
            const auto document = read_json(file,raceFileLimit);
            require(document.at("version").as_string() == originalVersion && document.at("cut").is_null(),
                    "Expected a complete archived RC3 validation race.");
            verifyIdentity(document,start,modelHash,originalSnapshot);
            races[i] = RaceResult::from(document);
            verifyCalls(races[i]);
            for (const auto& driver : races[i].drivers) verifyService(driver,start.seed);
        } catch (const std::exception& error) {
            throw std::runtime_error("Archived validation seed "+std::to_string(start.seed)+": "+error.what());
        }
    }
    return races;
}

Json comparePace(const ComparisonOptions& options,const Evaluate& run)
{
    require(!options.originalBaseline.empty() && !options.baselineSeed.empty(),
            "Provide --baseline <archived G373 races> and --seed <Series/Gen373>.");
    const auto founderGrid = Checkpoint::load(options.baselineSeed/"GRID");
    require(founderGrid.generation() == firstGeneration && founderGrid.hash() == founder,
            "Baseline must use the archived G373 founder weights.");
    const auto before = archivedValidation(options.originalBaseline,founderGrid.hash());
    Json original = Json::object({{"source",originalSource},{"simulator",originalVersion},
        {"circuit_snapshot",originalSnapshot},{"baseline_sha256",founderGrid.hash()},
        {"baseline",paceSummary(before)},{"candidate",nullptr},{"paired",nullptr}});
    if (options.check) return original;

    require(!options.candidate.empty() && !options.output.empty() && !options.simulator.empty() && !options.circuit.empty() &&
            bool(run) && (options.workers == 1 || options.workers == 2),"Invalid native five-lap comparison options.");
    const auto candidate = selectedGrid(options.candidate);
    Reports reports;
    reports.field(originalSource,originalVersion,founderGrid,before);
    if (!options.originalCandidate.empty()) {
        const auto after = archivedValidation(options.originalCandidate,candidate.hash());
        const auto paired = matchedPace(before,after);
        original["candidate"] = paceSummary(after);
        original["paired"] = paired.summary;
        reports.field(originalSource,originalVersion,candidate,after);
        reports.matched(originalSource,originalVersion,paired);
    }
    progress(options,"Verified the five original G373 starts and selected G"+std::to_string(candidate.generation())+" checkpoint.");

    const auto manifest = options.output/"comparison-cache.json";
    if (!fs::exists(manifest)) requireNewDirectory(options.output);
    fs::create_directories(options.output);
    ComparisonLock lock(options.output/"comparison.lock");
    const auto config = Json::object({{"version",cacheVersion},{"simulator",options.simulator},{"circuit_snapshot",options.circuit},
        {"baseline",founderGrid.hash()},{"candidate",candidate.hash()},{"generation",candidate.generation()},
        {"cases",describeCases()}});
    if (fs::exists(manifest)) {
        require(read_json(manifest,raceFileLimit) == config,"This comparison directory uses different simulation, starts or checkpoints.");
    } else {
        requireNewDirectory(options.output);
        write_json_atomic(manifest,config);
    }

    ValidationRaces base, compared;
    for (std::size_t i = 0; i < validationSeeds.size(); ++i) {
        const auto& start = before[i].raceCase;
        if (options.workers == 2) {
            auto baseline = std::async(std::launch::async,[&] { return nativeRace(options,founderGrid,start,run); });
            compared[i] = nativeRace(options,candidate,start,run);
            base[i] = baseline.get();
        } else {
            base[i] = nativeRace(options,founderGrid,start,run);
            compared[i] = nativeRace(options,candidate,start,run);
        }
    }

    const auto paired = matchedPace(base,compared);
    reports.field(nativeSource,options.simulator,founderGrid,base);
    reports.field(nativeSource,options.simulator,candidate,compared);
    reports.matched(nativeSource,options.simulator,paired);
    auto report = Json::object({{"version",cacheVersion},{"source",nativeSource},{"simulator",options.simulator},
        {"circuit_snapshot",options.circuit},{"generation",candidate.generation()},{"selected",candidate.hash()},
        {"baseline_generation",firstGeneration},{"baseline_sha256",founderGrid.hash()},
        {"baseline",paceSummary(base)},{"candidate",paceSummary(compared)},{"paired",paired.summary},
        {"original",std::move(original)}});
    reports.save(options.output);
    write_json_atomic(options.output/"Comparison.json",report);
    return report;
}

} // namespace df::research
