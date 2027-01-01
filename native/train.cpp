// Headless C++ training uses exactly the same model, circuit and 120 Hz race as the game.
// Each generation evaluates a complete grid against one challenger. The selected
// readout travels in the model file, never in sidecar game settings.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include "advice.hpp"
#include "grid_networks.hpp"
#include "route.hpp"

#include <cstdint>
#include <future>
#include <iomanip>
#include <iostream>
#include <random>
#include <sstream>

namespace {
using namespace df;
using brain::Model;
namespace fs = std::filesystem;

struct Options {
    fs::path output, weights, gridModels;
    int through = 0, laps = 3, seed = 1989, workers = 2;
    bool check = false;
};

int number(const std::wstring& raw, int minimum, int maximum)
{
    if (raw.empty() || raw.size()>9 || raw.find_first_not_of(L"0123456789")!=std::wstring::npos)
        throw std::runtime_error("Expected a positive integer.");
    const int n = std::stoi(raw);
    if (n<minimum || n>maximum) throw std::runtime_error("Value outside allowed range.");
    return n;
}

Options parse(int argc, wchar_t** argv)
{
    Options result;
    for (int i=1; i<argc; ++i) {
        std::wstring arg=argv[i];
        if (arg==L"--check") { result.check=true; continue; }
        if (++i>=argc) throw std::runtime_error("A training argument is missing its value.");
        if (arg==L"--model") result.weights=argv[i];
        else if (arg==L"--grid-models") result.gridModels=argv[i];
        else if (arg==L"--out") result.output=argv[i];
        else if (arg==L"--through") result.through=number(argv[i],1,999999);
        else if (arg==L"--laps") result.laps=number(argv[i],1,5);
        else if (arg==L"--workers") result.workers=number(argv[i],1,2);
        else if (arg==L"--seed") result.seed=number(argv[i],1,999999999);
        else throw std::runtime_error("Unknown training option. Run with --help.");
    }
    if (!result.check && (result.output.empty() || !result.through))
        throw std::runtime_error("Set both --out and --through to start or resume training.");
    if (result.check && (!result.output.empty() || result.through))
        throw std::runtime_error("Use --check separately from a training run.");
    return result;
}

struct Entry {
    int number = 0, position = 0, hits = 0;
    unsigned recoveries = 0;
    double time = 0, best = 0;
};
struct Result {
    int finished = 0, hits = 0;
    unsigned recoveries = 0;
    double seconds = 0;
    std::array<Entry,brain::nDrivers> entries{};
};

Result simulate(const std::vector<Node>& nodes, const DriverModel& model, int laps)
{
    Race race(nodes, int(brain::nDrivers), laps, model);
    Result result;
    // Run to the last finisher, irrespective of when #07 takes the flag.
    while (race.elapsed < 180.0*laps+30) {
        race.step({},true);
        bool complete=true;
        for (std::size_t i=0; i<race.cars.size(); ++i) {
            const Car& c=race.cars[i];
            if (!std::isfinite(c.speed) || !std::isfinite(c.trackDistance))
                throw std::runtime_error("Nonfinite car telemetry.");
            auto& r=result.entries[i];
            if (r.time>0) continue;
            if (c.impact>2.0) { ++result.hits; ++r.hits; }
            if (!c.finished) { complete=false; continue; }
            r.time=race.finishTime(i);
            ++result.finished;
        }
        if (complete) break;
    }
    for (std::size_t i=0; i<race.cars.size(); ++i) {
        const auto& c=race.cars[i];
        auto& r=result.entries[i];
        r.number=c.number;
        r.position=c.position;
        r.best=c.best;
        r.recoveries=race.recoveries(i);
        result.recoveries+=r.recoveries;
        result.seconds+=c.finished ? r.time : race.elapsed;
    }
    result.seconds/=race.cars.size();
    return result;
}

bool prefer(const Result& next, const Result& previous)
{
    // Avoid trading extra collisions or rescues for a quicker field.
    if (next.finished<previous.finished || next.hits>previous.hits ||
        next.recoveries>previous.recoveries) return false;
    if (next.finished>previous.finished) return true;
    return next.seconds<previous.seconds ||
        (next.seconds==previous.seconds && (next.hits<previous.hits || next.recoveries<previous.recoveries));
}

DriverModel challenger(const DriverModel& current, int seed, int generation)
{
    auto candidate=std::make_shared<Model>(*current);
    std::seed_seq key{seed,generation};
    std::mt19937 rng(key);
    auto random=[&]() { return (float(rng() >> 8) / 8388608.0f) - 1.0f; };
    // Only perturb outputs actually used by the native driver. Keep the
    // shared feature schema, individual GRUs and reference head untouched.
    for (std::size_t id=0; id<brain::nDrivers; ++id) {
        for (auto o : advice::trainable) {
            candidate->bias(id,o)+=0.014f * random();
            for (std::size_t h=0; h<brain::hidden; ++h)
                candidate->readout(id,o,h)+=0.0025f * random();
        }
    }
    return candidate;
}

void check(const std::vector<Node>& nodes, const DriverModel& model)
{
    auto next=challenger(model,1989,1);
    Race a(nodes,26,1,model), b(nodes,26,1,next);
    bool changed=false;
    for (int step=0; step<480; ++step) {
        a.step({},true);
        b.step({},true);
        for (std::size_t i=0;i<a.cars.size();++i)
            changed |= std::abs(a.cars[i].speed-b.cars[i].speed)>1e-7;
    }
    if (!changed || a.decisions()!=3120 || a.decisions()!=b.decisions())
        throw std::runtime_error("The trainable readout did not affect the race.");
    Result winner{},slow{};
    winner.seconds=100; slow.seconds=102;
    if (!prefer(winner,slow) || prefer(slow,winner)) throw std::runtime_error("Pace selection failed.");
    winner.hits=1;
    if (prefer(winner,slow)) throw std::runtime_error("Contact constraint failed.");
    std::array<wchar_t,MAX_PATH> name{};
    if (!GetTempFileNameW(fs::temp_directory_path().c_str(),L"dfa",0,name.data()))
        throw std::runtime_error("Cannot reserve test checkpoint.");
    const fs::path test(name.data());
    try {
        next->save(test);
        const auto loaded=Model::load(test);
        for (std::size_t i=0; i<brain::nDrivers; ++i) {
            brain::State x{},y{};
            if (next->step(i,{},x)!=loaded.step(i,{},y) || x!=y)
                throw std::runtime_error("Saved readout changed.");
        }
    } catch (...) { std::error_code ec; fs::remove(test,ec); throw; }
    fs::remove(test);
    std::cout<<"PASS 26 drivers, two grids, 30 Hz decisions, mutation, selection and model round trip.\n";
}

void write(const fs::path& path, const std::string& text)
{
    std::ofstream out(path,std::ios::binary);
    out.exceptions(std::ios::badbit|std::ios::failbit);
    out<<text;
    out.close();
}

std::string read(const fs::path& path)
{
    std::ifstream in(path,std::ios::binary);
    if (!in) throw std::runtime_error("Checkpoint information is missing.");
    return {std::istreambuf_iterator<char>(in),std::istreambuf_iterator<char>()};
}

// A stable run identity guards against mixing an unrelated track, model or
// trainer with an existing series. The pack's art is irrelevant to racing.
std::uint64_t fingerprint(std::span<const std::byte> bytes)
{
    std::uint64_t value=14695981039346656037ULL;
    for (auto b:bytes) value=(value^std::to_integer<unsigned>(b))*1099511628211ULL;
    return value;
}

fs::path generation(const fs::path& out, int index)
{
    std::ostringstream name;
    name<<"Gen"<<std::setfill('0')<<std::setw(6)<<index;
    return out/name.str();
}

void report(std::ostream& s, const char* name, const Result& r)
{
    s<<name<<" finished="<<r.finished<<" mean_seconds="<<std::fixed<<std::setprecision(5)
     <<r.seconds<<" impacts="<<r.hits<<" recoveries="<<r.recoveries<<'\n';
}

void train(const std::vector<Node>& nodes, DriverModel current, const Options& opt)
{
    const auto& folder=opt.output;
    fs::create_directories(folder);
    // An exclusive OS handle is released even when a run is interrupted.
    struct Lock {
        HANDLE file;
        ~Lock() { if(file!=INVALID_HANDLE_VALUE) CloseHandle(file); }
    } lock{CreateFileW((folder/L".training.lock").c_str(),GENERIC_WRITE,0,nullptr,OPEN_ALWAYS,
                      FILE_ATTRIBUTE_TEMPORARY | FILE_FLAG_DELETE_ON_CLOSE,nullptr)};
    if (lock.file==INVALID_HANDLE_VALUE)
        throw std::runtime_error("Run directory is in use or not writable.");
    const auto weights=read(opt.weights);
    std::ostringstream config;
    config<<"DOWNFORCE native readout search v2\nsimulation="<<simulationVersion
          <<"\nseed="<<opt.seed<<"\nlaps="<<opt.laps
          <<"\ntrack="<<fingerprint(std::as_bytes(std::span(nodes)))
          <<"\nsurface="<<(current->adelaide ? current->adelaide->key : "unavailable")
          <<"\nstarting_model="<<fingerprint(std::as_bytes(std::span(weights)))<<"\n";
    if (!opt.gridModels.empty()) for (auto name:drivers::networkFiles) {
        const auto data=read(opt.gridModels/name);
        config<<name<<"="<<fingerprint(std::as_bytes(std::span(data)))<<"\n";
    }
    const auto settings=folder/"Run.txt";
    if (!fs::exists(settings)) {
        if (fs::exists(generation(folder,1))) throw std::runtime_error("Run configuration is missing.");
        write(settings,config.str());
    }
    if (read(settings)!=config.str())
        throw std::runtime_error("Run settings changed. Choose another --out directory.");
    int done=0;
    while (fs::is_directory(generation(folder,done+1))) ++done;
    if (done) {
        const auto last=generation(folder,done);
        auto selected=std::make_shared<Model>(Model::load(last/"Adelaide.dfai"));
        selected->controls=current->controls;
        selected->adelaide=current->adelaide;
        current=selected;
        if (!fs::exists(last/"Drivers.csv") || !fs::exists(last/"Selection.txt"))
            throw std::runtime_error("The last checkpoint is incomplete.");
    }
    if (done>=opt.through) {
        std::cout<<"Already completed generation "<<done<<".\n";
        return;
    }
    std::cout<<"Starting at generation "<<done+1<<" with "<<opt.laps<<" lap(s).\n"<<std::flush;
    for (int g=done+1;g<=opt.through;++g) {
        const auto next=challenger(current,opt.seed,g);
        auto trial=std::async(opt.workers==2 ? std::launch::async : std::launch::deferred,
                              [&] { return simulate(nodes,next,opt.laps); });
        const Result a=simulate(nodes,current,opt.laps);
        const Result b=trial.get();
        const bool accept=prefer(b,a);
        std::ostringstream log,csv;
        report(log,"Incumbent",a); report(log,"Challenger",b);
        log<<"Generation "<<g<<" selected "<<(accept?"challenger":"incumbent")<<"\n";
        csv<<"grid,number,position,finish_s,best_lap_s,impact_pulses,recoveries\n"<<std::setprecision(12);
        for (auto result : {&a,&b})
            for (const auto& e : result->entries)
                csv<<(result==&a?"incumbent":"challenger")<<','<<e.number<<','<<e.position<<','
                   <<e.time<<','<<e.best<<','<<e.hits<<','<<e.recoveries<<'\n';
        if (accept) current=next;
        const auto final=generation(folder,g);
        const fs::path stage=folder/(L".pending-"+std::to_wstring(GetCurrentProcessId())+L"-"+
                                       std::to_wstring(GetTickCount64()));
        if (!fs::create_directory(stage)) throw std::runtime_error("Cannot stage checkpoint.");
        current->save(stage/"Adelaide.dfai");
        (void)Model::load(stage/"Adelaide.dfai");
        write(stage/"Drivers.csv",csv.str());
        write(stage/"Selection.txt",log.str());
        fs::rename(stage,final);
        std::cout<<log.str()<<"Saved "<<final.string()<<'\n'<<std::flush;
    }
}
} // namespace

int wmain(int argc,wchar_t** argv)
{
    try {
        if (argc==1 || (argc==2 && std::wstring_view(argv[1])==L"--help")) {
            std::cout<<"DOWNFORCE-Train --check\n"
                "DOWNFORCE-Train --through N --out DIRECTORY [--laps 1..5] [--seed N] [--workers 1|2] [--model FILE] [--grid-models DIRECTORY]\n"
                "Repeat the command to resume. Every completed generation saves a playable Adelaide.dfai.\n";
            return 0;
        }
        auto opt=parse(argc,argv);
        std::array<wchar_t,32768> path{};
        if (!GetModuleFileNameW(nullptr,path.data(),DWORD(path.size())))
            throw std::runtime_error("Cannot locate trainer.");
        const auto root=fs::path(path.data()).parent_path();
        if (opt.weights.empty()) opt.weights=root/L"Adelaide.dfai";
        const auto nodes=df::readRoute(root/L"Adelaide.dfpack");
        const auto model=drivers::loadModel(opt.weights,root/"data",opt.gridModels);
        if (opt.check) check(nodes,model);
        else train(nodes,model,opt);
        return 0;
    } catch (const std::exception& error) {
        std::cerr<<"Training failed: "<<error.what()<<'\n';
        return 1;
    }
}
