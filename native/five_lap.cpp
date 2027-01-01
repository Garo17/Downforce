#include "five_race.hpp"
#include "research_compare.hpp"

#include <chrono>
#include <iostream>
#include <syncstream>
#include <ctime>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

namespace {
using namespace df;
namespace fs=std::filesystem;
namespace lab=df::research;

void usage()
{
    std::cout
        <<"DOWNFORCE-FiveLap --seed <Gen380> --through <381> --out <new series> [--workers 1|2] [--three-lap]\n"
        <<"Use --three-lap for three laps with optional stops. Resuming uses the saved rules.\n"
        <<"New series run three paired rounds. Each driver's net is selected by best of three.\n"
        <<"DOWNFORCE-FiveLap --status --out <series> [--seed <Gen380>]\n"
        <<"DOWNFORCE-FiveLap --check --seed <generation with GRID and Mixed>\n"
        <<"DOWNFORCE-FiveLap --evaluate <GRID or P0 folder> [--case <generation>] --out <result.json>\n"
        <<"DOWNFORCE-FiveLap compare --baseline <archived Validation/G373> --seed <Series/Gen373>\n"
        <<"    --candidate <Series/Gen380> --out <comparison directory> [--workers 1|2]\n"
        <<"    [--original-candidate <archived Validation/G380>]\n"
        <<"DOWNFORCE-FiveLap compare --check --baseline <archived Validation/G373> --seed <Series/Gen373>\n"
        <<"DOWNFORCE-FiveLap benchmark --baseline <Validation/G373> --seed <Series/Gen373> --out <new directory>\n"
        <<"    [--start 935411] [--reference <archived full race timing JSON>]\n"
        <<"Each command accepts --assets <game directory>. Existing checkpoints are verified before use.\n";
}

unsigned numeric(const std::wstring& text,unsigned low,unsigned high)
{
    if (text.empty() || text.size()>9 || text.find_first_not_of(L"0123456789")!=text.npos)
        throw std::invalid_argument("Invalid numeric argument.");
    const auto n=std::stoul(text);
    if (n<low || n>high) throw std::invalid_argument("Argument outside supported range.");
    return unsigned(n);
}

double cpuSeconds()
{
#if defined(_WIN32)
    FILETIME created,exited,kernel,user;
    if (!GetProcessTimes(GetCurrentProcess(),&created,&exited,&kernel,&user))
        throw std::runtime_error("Could not read native process time.");
    auto time=[](FILETIME t){return double((std::uint64_t(t.dwHighDateTime)<<32)|t.dwLowDateTime)*1.e-7;};
    return time(user)+time(kernel);
#else
    return double(std::clock())/CLOCKS_PER_SEC;
#endif
}

int benchmark(int argc,wchar_t** argv)
{
    auto assets=fs::absolute(argv[0]).parent_path();
    fs::path baseline,source,reference,out;
    unsigned seed=935411;
    for (int i=2;i<argc;++i) {
        const std::wstring_view key=argv[i];
        if (key==L"--help" || key==L"-h") { usage(); return 0; }
        if (++i>=argc) throw std::invalid_argument("Missing benchmark option value.");
        if (key==L"--baseline") baseline=fs::absolute(argv[i]);
        else if (key==L"--seed") source=fs::absolute(argv[i]);
        else if (key==L"--start") seed=numeric(argv[i],lab::validationSeeds.front(),lab::validationSeeds.back());
        else if (key==L"--reference") reference=fs::absolute(argv[i]);
        else if (key==L"--assets") assets=fs::absolute(argv[i]);
        else if (key==L"--out") out=fs::absolute(argv[i]);
        else throw std::invalid_argument("Unknown benchmark option.");
    }
    if (baseline.empty() || source.empty() || out.empty())
        throw std::invalid_argument("Provide --baseline <Validation/G373>, --seed <Gen373> and --out <new folder>.");
    const auto pair=lab::verifiedSeed(source);
    if (pair[0].generation()!=373) throw std::runtime_error("Use the G373 founder for the archived timing benchmark.");
    const auto archived=lab::archivedValidation(baseline,pair[0].hash());
    const auto& original=archived.at(seed-lab::validationSeeds.front());
    const auto expected=read_json(baseline/(std::to_string(seed)+".json"),16u<<20);
    const auto& snapshot=expected.at("circuit_snapshot").as_string();
    Json prior;
    if (!reference.empty()) {
        prior=read_json(reference);
        if (prior.at("seed").get<unsigned>()!=seed || prior.at("physics_ticks").get<unsigned>()!=original.ticks ||
            prior.at("snapshot").as_string()!=snapshot || prior.at("model").as_string()!=pair[0].hash() ||
            prior.at("execution").as_string()!="full race" || !prior.at("matches_recorded_race").as_bool() ||
            prior.at("wall_seconds").as_number()<=0 || prior.at("cpu_seconds").as_number()<=0)
            throw std::runtime_error("Archived timing and race inputs do not agree.");
    }
    const auto model=drivers::loadModel(assets/"Adelaide.dfai",assets/"data");
    if (!model->adelaide) throw std::runtime_error("The Adelaide track is missing.");
    if (!fs::create_directories(out)) throw std::runtime_error("Choose a new benchmark directory.");
    const auto tag=lab::versionTag(lab::currentPhysics,model->adelaide->key);
    std::cout<<"G373, "<<original.raceCase.kind<<", seed "<<seed<<". Simulating the 26-car race."<<std::endl;

    // Exclude filesystem work, decoding and comparison from the measured interval.
    const double cpuStart=cpuSeconds();
    const auto start=std::chrono::steady_clock::now();
    const auto result=lab::evaluate(model,pair[0].model,original.raceCase);
    const double wall=std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();
    const double cpu=cpuSeconds()-cpuStart;
    if (wall<=0 || cpu<=0 || !result.ticks) throw std::runtime_error("Invalid benchmark clock or empty race.");
    const auto full=result.json(pair[0].hash(),tag);
    const auto comparable=original.json(pair[0].hash(),tag);
    Json fields=Json::array(),cars=Json::array();
    // Preserve all timing, classification, strategy and incident fields. RC3's
    // snapshot and engine identity are recorded separately from race events.
    const auto common=[](std::string_view name) {
        return name!="circuit_snapshot" && name!="elapsed" && name!="simulator" &&
               name!="version" && name!="sha256" && name!="cut";
    };
    for (const auto& [key,value]:full.as_object())
        if (common(key) && (!comparable.contains(key) || value!=comparable.at(key))) fields.push_back(key);
    for (const auto& [key,value]:comparable.as_object())
        if (common(key) && !full.contains(key)) fields.push_back(key);
    for (int i=0;i<lab::driversCount;++i) {
        const auto& old=original.drivers[i];
        const auto& now=result.drivers[i];
        if (now.number!=old.number || old.slot!=now.slot) throw std::runtime_error("Starting order changed.");
        Json changes=Json::array();
        const auto& oldRow=comparable.at("drivers").at(i);
        const auto& row=full.at("drivers").at(i);
        for (const auto& [key,value]:row.as_object())
            if (!oldRow.contains(key) || oldRow.at(key)!=value) changes.push_back(key);
        for (const auto& [key,value]:oldRow.as_object()) if (!row.contains(key)) changes.push_back(key);
        Json deltas=Json::array();
        for (size_t j=0;j<std::min(old.laps.size(),now.laps.size());++j) deltas.push_back(now.laps[j]-old.laps[j]);
        cars.push_back(Json::object({{"car",now.number},{"slot",now.slot},{"differing_fields",changes},
            {"lap_delta_s",deltas},{"archived_position",old.classifiedPosition},{"native_position",now.classifiedPosition},
            {"archived_contacts",old.contacts},{"native_contacts",now.contacts},
            {"archived_stops",old.pit.stops},{"native_stops",now.pit.stops}}));
    }
    const auto stats=Json::object({{"backend","C++20"},{"model",pair[0].hash()},{"seed",seed},{"simulator",tag},
        {"execution","full race"},{"physics_ticks",result.ticks},{"wall_seconds",wall},{"cpu_seconds",cpu},
        {"ticks_per_second",result.ticks/wall},{"realtime_factor",result.ticks*tickSeconds/wall},
        {"results",lab::totals(result)}});
    Json comparison=Json::object({{"native",stats},{"original",lab::totals(original)},{"archived_ticks",original.ticks},
        {"archived_snapshot",snapshot},{"differing_fields",fields},{"matches_recorded_fields",fields.size()==0},
        {"drivers",cars},{"grid",original.raceCase.kind}});
    if (!reference.empty()) {
        comparison["archived_timing"]=prior;
        const double ratio=double(result.ticks)/original.ticks;
        comparison["wall_ticks_per_second_ratio"]=prior.at("wall_seconds").as_number()*ratio/wall;
        comparison["cpu_ticks_per_second_ratio"]=prior.at("cpu_seconds").as_number()*ratio/cpu;
    }
    write_json_atomic(out/"Race.json",full);
    write_json_atomic(out/"Native.json",stats);
    write_json_atomic(out/"Comparison.json",comparison);
    const auto saved=lab::RaceResult::from(read_json(out/"Race.json",16u<<20));
    if (saved.ticks!=result.ticks || lab::totals(saved)!=lab::totals(result) || read_json(out/"Comparison.json")!=comparison)
        throw std::runtime_error("Benchmark results changed on disk.");
    std::cout<<stats.dump(2)<<"\n"<<fields.size()<<" different race fields, "<<out/"Comparison.json"<<'\n';
    return 0;
}

int comparison(int argc,wchar_t** argv)
{
    auto assets = fs::absolute(argv[0]).parent_path();
    lab::ComparisonOptions options;
    for (int j = 2; j < argc; ++j) {
        const std::wstring arg = argv[j];
        if (arg == L"--help" || arg == L"-h") { usage(); return 0; }
        if (arg == L"--check") { options.check = true; continue; }
        if (++j >= argc) throw std::invalid_argument("Missing comparison option value.");
        if (arg == L"--baseline") options.originalBaseline = fs::absolute(argv[j]);
        else if (arg == L"--seed") options.baselineSeed = fs::absolute(argv[j]);
        else if (arg == L"--candidate") options.candidate = fs::absolute(argv[j]);
        else if (arg == L"--original-candidate") options.originalCandidate = fs::absolute(argv[j]);
        else if (arg == L"--out") options.output = fs::absolute(argv[j]);
        else if (arg == L"--assets") assets = fs::absolute(argv[j]);
        else if (arg == L"--workers") options.workers = numeric(argv[j],1,2);
        else throw std::invalid_argument("Unknown five-lap comparison option.");
    }
    if (options.check) {
        if (!options.candidate.empty() || !options.originalCandidate.empty() || !options.output.empty())
            throw std::invalid_argument("Comparison --check verifies the original G373 baseline without writing reports.");
        std::cout << lab::comparePace(options).dump(2) << '\n';
        return 0;
    }

    if (options.originalBaseline.empty() || options.baselineSeed.empty() || options.candidate.empty() || options.output.empty())
        throw std::invalid_argument("Provide --baseline, --seed, --candidate and --out for a five-lap comparison.");
    const auto model = drivers::loadModel(assets/"Adelaide.dfai",assets/"data");
    if (!model->adelaide) throw std::runtime_error("Missing physical track files.");
    options.circuit = model->adelaide->key;
    options.simulator = lab::versionTag(lab::currentPhysics,options.circuit);
    options.progress = [](std::string_view message) { std::osyncstream(std::cout) << message << std::endl; };
    const auto run = [&](std::shared_ptr<const lab::Model> actor,const lab::Case& start) {
        return lab::evaluate(model,std::move(actor),start);
    };
    std::cout << lab::comparePace(options,run).dump(2) << '\n';
    return 0;
}
} // namespace

int wmain(int argc,wchar_t** argv) try {
    fs::path assets=fs::absolute(argv[0]).parent_path(),evaluate;
    lab::TrainingOptions options;
    unsigned generation=0;
    bool check=false,status=false,shortRace=false;
    if (argc==1) { usage(); return 0; }
    if (std::wstring_view(argv[1])==L"compare") return comparison(argc,argv);
    if (std::wstring_view(argv[1])==L"benchmark") return benchmark(argc,argv);
    for (int j=1;j<argc;++j) {
        const std::wstring arg=argv[j];
        if (arg==L"--help" || arg==L"-h") {usage();return 0;}
        if (arg==L"--check") {check=true;continue;}
        if (arg==L"--three-lap") {shortRace=true;continue;}
        if (arg==L"--status") {status=true;continue;}
        if (++j>=argc) throw std::invalid_argument("Missing option value.");
        if (arg==L"--assets") assets=fs::absolute(argv[j]);
        else if (arg==L"--seed") options.seed=fs::absolute(argv[j]);
        else if (arg==L"--out") options.output=fs::absolute(argv[j]);
        else if (arg==L"--evaluate") evaluate=fs::absolute(argv[j]);
        else if (arg==L"--through") options.through=numeric(argv[j],lab::firstGeneration,99999999);
        else if (arg==L"--case") generation=numeric(argv[j],lab::firstGeneration,99999999);
        else if (arg==L"--workers") options.workers=numeric(argv[j],1,2);
        else throw std::invalid_argument("Unknown five-lap option.");
    }
    if (int(status)+check+int(!evaluate.empty())+int(options.through!=0)!=1)
        throw std::invalid_argument("Select one of --check, --evaluate, --status or --through.");
    if (!check && options.output.empty()) throw std::invalid_argument("Provide --out.");
    if (shortRace) lab::raceRules=lab::threeLapRules;
    const auto config=options.output/"training.json";
    if ((status || options.through) && fs::is_regular_file(config)) {
        lab::raceRules=lab::savedRules(read_json(config));
        if (shortRace && lab::raceRules.requiredStops)
            throw std::invalid_argument("Start a separate three-lap series from the saved seed.");
    }
    if (status) {
        std::cout<<lab::status(options.output,options.seed).dump(2)<<'\n';
        return 0;
    }
    const auto model=drivers::loadModel(assets/"Adelaide.dfai",assets/"data");
    if (!model->adelaide) throw std::runtime_error("Missing physical track files.");
    auto physics=lab::currentPhysics;
    if (options.through && fs::exists(config)) {
        physics=lab::resolvePhysics(read_json(config).at("simulator").as_string(),model->adelaide->key);
        if (physics!=lab::currentPhysics)
            std::cout<<"Keeping the existing series on "<<lab::versionTag(physics,model->adelaide->key)<<".\n";
    }
    options.adaptiveRecovery=physics>=lab::Physics::v6;
    options.simulator=lab::versionTag(physics,model->adelaide->key);
    options.progress=[](std::string_view message) { std::osyncstream(std::cout)<<message<<std::endl; };
    if (!evaluate.empty()) {
        if (fs::exists(options.output)) throw std::runtime_error("A race result already exists at --out.");
        const auto ckpt=lab::Checkpoint::load(evaluate);
        const auto startGeneration=generation ? generation : ckpt.generation();
        const auto selection=evaluate.parent_path().parent_path()/("Gen"+std::to_string(startGeneration))/"selection.json";
        if (fs::is_regular_file(selection)) {
            lab::raceRules=lab::savedRules(read_json(selection).at("case"));
            if (shortRace && lab::raceRules.requiredStops) throw std::invalid_argument("Selected race has five laps.");
            options.simulator=lab::versionTag(physics,model->adelaide->key);
        }
        const auto scenario=fs::is_regular_file(selection) ? lab::recordedCase(read_json(selection)) : lab::schedule(startGeneration);
        std::cout<<"G"<<ckpt.generation()<<" checkpoint, G"<<scenario.generation<<" "<<scenario.kind
                 <<" scenario, seed "<<scenario.seed<<std::endl;
        const auto start=std::chrono::steady_clock::now();
        auto session=std::make_unique<lab::Simulation>(ckpt.model,scenario,model,physics);
        while (!session->done()) {
            session->step();
            if (session->race().ticks()%7200==0) {
                unsigned stops=0,finished=0,retired=0;
                for (int i=0;i<26;++i) {
                    stops+=session->pit(i).stops;
                    retired+=session->race().cars[i].retired;
                    finished+=session->race().cars[i].finished;
                }
                std::cout<<session->race().elapsed<<" s, "<<stops<<" stops, "<<finished<<" finished, "
                         <<retired<<" retired"<<std::endl;
            }
        }
        const auto result=session->result();
        auto data=result.json(ckpt.hash(),options.simulator);
        const auto duration=std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();
        data["elapsed"]=duration;
        write_json_atomic(options.output,data);
        const auto verified=lab::RaceResult::from(read_json(options.output));
        std::cout<<lab::totals(verified,lab::TrainingScoring::distanceAndPosition).dump(2)<<"\n"
                 <<result.ticks<<" ticks, "<<duration<<" compute seconds, "
                 <<result.ticks*tickSeconds/duration<<"x real time\n";
        return 0;
    }
    if (check) {
        if (options.seed.empty()) throw std::invalid_argument("Provide --seed <generation>.");
        auto pair=lab::verifiedSeed(options.seed);
        unsigned index=0;
        for (auto label:{"GRID","Mixed"}) {
            const auto& loaded=pair[index++];
            auto sim=std::make_unique<lab::Simulation>(loaded.model,lab::schedule(loaded.generation()+1),model);
            for (int j=0;j<120;++j) sim->step();
            if (sim->race().decisions()!=780) throw std::runtime_error("Wrong number of decisions.");
            std::cout<<label<<" G"<<loaded.generation()<<" verified "<<loaded.hash()<<", 120 ticks passed.\n";
        }
        return 0;
    }
    auto run=[&](std::shared_ptr<const lab::Model> actor,const lab::Case& scenario) {
        return lab::evaluate(model,std::move(actor),scenario,physics);
    };
    std::cout<<lab::train(options,run).dump(2)<<'\n';
    return 0;
} catch(const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
