#include "grid_train.hpp"
#include <iostream>
#include <set>
#ifdef _WIN32
#define NOMINMAX
#include <windows.h>
#endif

namespace df::grid_fit {
namespace fs=std::filesystem;
namespace {
void help() {
    std::cout<<
        "DOWNFORCE-Grid  |  DF-89 specialist networks\n"
        "  racecraft NEW.npz\n"
        "  road NEW.npz [--corner-plans DIRECTORY]\n"
        "  pedals NEW.npz [--epochs 90] [--seed 198926]\n"
        "  record NEW.npz [--seed N] [--observation-ms 100]\n"
        "  fit NEW.npz [--practice NPZ ...] [--validation NPZ] [--teacher NPZ] [--epochs 24] [--workers 1..26]\n"
        "      [--strength 0.05] [--reduce CAR] [--brake-gain CAR GAIN] (repeat options for multiple files or cars)\n"
        "  assemble NEW_DIRECTORY [--drivers NPZ] [--steering NPZ] [--pedals NPZ] [--road NPZ] [--racecraft NPZ]\n"
        "  Commands accept --assets DIRECTORY (default beside the program) and --grid-models DIRECTORY.\n"
        "  All outputs must be new. To race a candidate, pass --grid-models NEW_DIRECTORY to the game.\n";
}

unsigned integer(const Path& value,unsigned low,unsigned high) {
    const auto s=value.string();
    if (s.empty() || s.size()>10 || s.find_first_not_of("0123456789")!=s.npos)
        throw std::invalid_argument("Expected an unsigned integer.");
    const auto n=std::stoull(s);
    if (n<low || n>high) throw std::invalid_argument("Integer outside supported range.");
    return unsigned(n);
}

double positive(const Path& value) {
    const auto s=value.string();
    std::size_t pos=0;
    const auto result=std::stod(s,&pos);
    if (pos!=s.size() || !std::isfinite(result) || result<=0) throw std::invalid_argument("Expected a positive, finite number.");
    return result;
}

Path root(const Path& program) {
#ifdef _WIN32
    std::wstring exe(32768,L'\0');
    const auto len=GetModuleFileNameW(nullptr,exe.data(),DWORD(exe.size()));
    if (len && len<exe.size()) return Path(exe.substr(0,len)).parent_path();
#endif
    return fs::absolute(program).parent_path();
}

struct Stage {
    Path folder;
    explicit Stage(const Path& output):folder(output) {
        if (output.empty() || output.filename().empty() || fs::exists(output))
            throw std::invalid_argument("Choose a new, unused output name.");
        if (!output.parent_path().empty()) fs::create_directories(output.parent_path());
        folder+=".writing";
        if (!fs::create_directory(folder)) throw std::runtime_error("Output is being written or a previous staging directory still exists.");
    }
    ~Stage() {
        std::error_code ignored;
        if (published) return;
        // Only this command's known temporary files inside the directory it created.
        for (auto name:drivers::networkFiles) fs::remove(folder/name,ignored);
        fs::remove(folder/"weights.npz",ignored);
        fs::remove(folder,ignored);
    }
    bool published=false;
};

void assemble(const Options& options,const std::map<std::string,Path>& selected) {
    Stage staging(options.output);
    const Path base=options.models.empty()?options.assets/"data":options.models;
    const std::array names{"steering","pedals","drivers","road","racecraft"};
    for (std::size_t i=0;i<names.size();++i) {
        const auto file=drivers::networkFiles[i];
        const Path source=selected.contains(names[i])?selected.at(names[i]):base/file;
        fs::copy_file(source,staging.folder/file);
    }
    const auto course=academy::Course::load(options.assets,staging.folder);
    const auto stock=drivers::Networks::load(options.assets/"data");
    comparePedals(stock->teacher.pedals,course.specialists->controls->teacher.pedals);
    std::cout<<"Validated all five models, 26 personal networks and "<<course.nodes.size()<<" road stations.\n"
             <<"Course and model fingerprint "<<course.identity<<'\n';
    if (fs::exists(options.output)) throw std::runtime_error("Output appeared during validation.");
    fs::rename(staging.folder,options.output);
    staging.published=true;
}
}

void saveNew(const Path& output,const npz::Archive& arrays) {
    Stage stage(output);
    const auto file=stage.folder/"weights.npz";
    npz::write(file,arrays);
    const auto comparison=npz::read(file);
    if (comparison.size()!=arrays.size()) throw std::runtime_error("Archive verification failed.");
    for (const auto& [key,original]:arrays) {
        const auto& result=comparison.at(key);
        if (result.dtype!=original.dtype || result.shape!=original.shape || result.bytes!=original.bytes)
            throw std::runtime_error("Round-trip mismatch in "+key);
    }
    if (fs::exists(output)) throw std::runtime_error("Output appeared during validation.");
    fs::rename(file,output);
}

int run(std::span<const Path> args) {
    if (args.size()<2 || args[1]=="--help") { help();return 0; }
    if (args.size()<3) throw std::invalid_argument("Specify a new output path.");
    const auto action=args[1].string();
    Options options;
    options.assets=root(args[0]);
    if (action=="pedals") options.epochs=90;
    options.output=args[2];
    if (fs::exists(options.output) || options.output.empty() || options.output.native().starts_with(Path("--").native()))
        throw std::invalid_argument("Choose a new, unused output name.");
    std::set<std::string> seen;
    std::map<std::string,Path> selected;
    for (std::size_t i=3;i<args.size();++i) {
        const auto opt=args[i].string();
        auto next=[&]() {
            if (++i>=args.size() || args[i].empty() || args[i].native().starts_with(Path("--").native()))
                throw std::invalid_argument("Missing value for "+opt);
            return args[i];
        };
        if (action=="fit" && opt=="--practice") {
            do { options.practice.push_back(next()); }
            while (i+1<args.size() && !args[i+1].native().starts_with(Path("--").native()));
            continue;
        }
        if (action=="fit" && opt=="--reduce") {
            do { options.reduce[integer(next(),7,32)-7]=true; }
            while (i+1<args.size() && !args[i+1].native().starts_with(Path("--").native()));
            continue;
        }
        if (action=="fit" && opt=="--brake-gain") {
            const auto car=integer(next(),7,32);
            options.brakeGain[car-7]=positive(next());
            continue;
        }
        if (!seen.insert(opt).second) throw std::invalid_argument("Repeated option "+opt);
        if (opt=="--assets") options.assets=next();
        else if (opt=="--grid-models") options.models=next();
        else if (action=="road" && opt=="--corner-plans") options.corners=next();
        else if (action=="fit" && opt=="--teacher") options.teacher=next();
        else if (action=="fit" && opt=="--validation") options.validation=next();
        else if ((action=="fit" || action=="pedals") && opt=="--epochs") options.epochs=integer(next(),1,10000);
        else if (action=="fit" && opt=="--workers") options.workers=integer(next(),1,26);
        else if (action=="fit" && opt=="--strength") {
            options.strength=positive(next());
            if (options.strength>1) throw std::invalid_argument("Strength must be in (0,1].");
        }
        else if ((action=="record" || action=="pedals") && opt=="--seed") options.seed=integer(next(),0,UINT32_MAX);
        else if (action=="record" && opt=="--observation-ms") { integer(next(),100,100);options.delay=12; }
        else if (action=="assemble" && (opt=="--steering" || opt=="--pedals" || opt=="--road" ||
                                      opt=="--racecraft" || opt=="--drivers")) selected[opt.substr(2)]=next();
        else throw std::invalid_argument("Unsupported "+action+" option "+opt);
    }
    if (action=="assemble") assemble(options,selected);
    else if (action=="pedals") {
        if (options.seed==198927u) throw std::invalid_argument("Seed 198927 is reserved for held-out examples.");
        saveNew(options.output,trainPedals(options.epochs,options.seed.value_or(198926)));
    }
    else if (action=="road") saveNew(options.output,trainRoad(options));
    else if (action=="racecraft") saveNew(options.output,trainRacecraft(academy::Course::load(options.assets,options.models)));
    else if (action=="fit") saveNew(options.output,fit(academy::Course::load(options.assets,options.models),options));
    else if (action=="record") saveNew(options.output,pack(collect(academy::Course::load(options.assets,options.models),options)));
    else throw std::invalid_argument("Unknown command. Use --help.");
    std::cout<<"Verified "<<options.output<<'\n';
    return 0;
}
} // namespace df::grid_fit

#ifdef _WIN32
int wmain(int argc,wchar_t** argv) {
#else
int main(int argc,char** argv) {
#endif
    try {
        const std::vector<df::grid_fit::Path> args(argv,argv+argc);
        return df::grid_fit::run(args);
    } catch (const std::exception& problem) {
        std::cerr<<"DF-89 specialists: "<<problem.what()<<'\n';
        return 1;
    }
}
