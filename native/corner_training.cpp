#include "corner_training.hpp"
#include "random_stream.hpp"
#include <algorithm>
#include <atomic>
#include <cmath>
#include <iostream>
#include <limits>
#include <map>
#include <numbers>
#include <thread>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#else
#include <fcntl.h>
#include <sys/file.h>
#include <unistd.h>
#endif

namespace df::adelaide {
namespace {
namespace fs=std::filesystem;
constexpr std::string_view format="df-corner-search-1";
constexpr std::size_t finalists=8;
constexpr unsigned maxGenerations=10000;
constexpr unsigned maxPopulation=256;

struct SearchFiles {
    fs::path state,report,candidate,lock;
    explicit SearchFiles(const CornerSearch& options) {
        if (options.output.empty()) throw std::invalid_argument("Pass --out with a separate training directory.");
        candidate=options.output/cornerPlanName(options.kind);
        auto base=candidate;
        base.replace_extension();
        state=base;state+=".checkpoint.json";
        report=base;report+=".json";
        lock=base;lock+=".lock";
    }
};

class SearchLock {
public:
    explicit SearchLock(const fs::path& path) {
#ifdef _WIN32
        file_=CreateFileW(path.c_str(),GENERIC_WRITE,0,nullptr,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr);
        if (file_==INVALID_HANDLE_VALUE) throw std::runtime_error("Cannot acquire the Adelaide corner training lock.");
#else
        file_=open(path.c_str(),O_CREAT|O_RDWR,0600);
        if (file_<0) throw std::runtime_error("Cannot open the Adelaide corner training lock.");
        if (flock(file_,LOCK_EX|LOCK_NB)!=0) {
            close(file_);
            throw std::runtime_error("Adelaide corner training is already running in this directory.");
        }
#endif
    }
    ~SearchLock() {
#ifdef _WIN32
        CloseHandle(file_);
#else
        close(file_);
#endif
    }
    SearchLock(const SearchLock&)=delete;
    SearchLock& operator=(const SearchLock&)=delete;
private:
#ifdef _WIN32
    HANDLE file_;
#else
    int file_;
#endif
};

Json serializePlan(const CornerPlan& values) {
    Json::Array row;
    row.reserve(values.size());
    for (double value:values) row.emplace_back(value);
    return Json::array(std::move(row));
}

CornerPlan deserializePlan(const Json& array) {
    CornerPlan plan;
    if (!array.is_array() || array.size()!=plan.size()) throw std::runtime_error("Wrong Adelaide checkpoint plan dimensions.");
    for (std::size_t i=0;i<plan.size();++i) plan[i]=array.at(i).as_number();
    validateCornerPlan(plan);
    return plan;
}

std::string pathString(const fs::path& path) {
    const auto utf8=path.generic_u8string();
    return {reinterpret_cast<const char*>(utf8.data()),utf8.size()};
}

bool samePath(const fs::path& a,const fs::path& b) {
    return fs::weakly_canonical(a)==fs::weakly_canonical(b) || (fs::exists(a) && fs::exists(b) && fs::equivalent(a,b));
}

Json identity(const DriverModel& model,CornerModel kind) {
    return Json::object({{"format",format},{"simulation_version",simulationVersion},{"model",cornerModelName(kind)},
                         {"course",model->adelaide->key},{"steering",cornerSteeringKey(model)}});
}

struct SearchState {
    unsigned seed=1995,generations=16,population=16,completed=0;
    std::string origin;
    CornerPlan initial,elite,centre;
    std::map<double,CornerPlan> winners;
    Json history=Json::array();

    Json json(const Json& key) const {
        auto saved=key;
        saved["seed"]=seed;saved["generations"]=generations;saved["population"]=population;saved["completed"]=completed;
        saved["origin"]=origin;saved["history"]=history;
        saved["initial"]=serializePlan(initial);saved["elite"]=serializePlan(elite);saved["centre"]=serializePlan(centre);
        saved["finalists"]=Json::array();
        for (const auto& [seconds,plan]:winners)
            saved["finalists"].push_back(Json::object({{"flying",seconds},{"plan",serializePlan(plan)}}));
        return saved;
    }
};

void validateSchedule(const SearchState& state) {
    if (state.generations<1 || state.generations>maxGenerations || state.population<4 ||
        state.population>maxPopulation || state.completed>state.generations)
        throw std::invalid_argument("Adelaide corner training needs 1–10000 generations and 4–256 candidates.");
}

SearchState restore(const Json& saved,const Json& key,const CornerSearch& options) {
    for (const auto& [field,value]:key.as_object())
        if (saved.at(field)!=value) throw std::runtime_error("The Adelaide checkpoint belongs to a different training simulation.");
    if (options.fresh || !options.resume.empty()) throw std::invalid_argument("An Adelaide checkpoint already exists. Omit --fresh and --resume to continue, or use a new directory.");
    SearchState state;
    state.seed=saved.at("seed").get<unsigned>();
    state.generations=saved.at("generations").get<unsigned>();
    state.population=saved.at("population").get<unsigned>();
    state.completed=saved.at("completed").get<unsigned>();
    validateSchedule(state);
    if (options.seed.value_or(state.seed)!=state.seed || options.generations.value_or(state.generations)!=state.generations ||
        options.population.value_or(state.population)!=state.population)
        throw std::invalid_argument("The seed, generations and population must match the saved Adelaide schedule.");
    state.origin=saved.at("origin").as_string();
    state.history=saved.at("history");
    if (!state.history.is_array() || state.history.size()!=state.completed)
        throw std::runtime_error("Incomplete Adelaide generation history.");
    for (unsigned i=0;i<state.completed;++i) {
        const auto& result=state.history.at(i);
        if (result.at("generation").get<unsigned>()!=i+1 || result.at("clean").get<unsigned>()>state.population ||
            (!result.at("best_flying").is_null() && result.at("best_flying").as_number()<=0))
            throw std::runtime_error("Invalid Adelaide generation history.");
    }
    state.initial=deserializePlan(saved.at("initial"));
    state.elite=deserializePlan(saved.at("elite"));
    state.centre=deserializePlan(saved.at("centre"));
    const auto& finalistsSaved=saved.at("finalists").as_array();
    if (finalistsSaved.size()>finalists) throw std::runtime_error("Too many Adelaide finalists in checkpoint.");
    for (const auto& entry:finalistsSaved) {
        const auto seconds=entry.at("flying").as_number();
        if (seconds<=0 || !state.winners.emplace(seconds,deserializePlan(entry.at("plan"))).second)
            throw std::runtime_error("Bad Adelaide finalist in checkpoint.");
    }
    return state;
}

SearchState start(const SearchFiles& files,const fs::path& data,const CornerSearch& options) {
    SearchState state;
    state.seed=options.seed.value_or(state.seed);
    state.generations=options.generations.value_or(state.generations);
    state.population=options.population.value_or(state.population);
    validateSchedule(state);
    if (fs::exists(files.candidate) || fs::exists(files.report))
        throw std::invalid_argument("The output directory already has an Adelaide candidate or report for this model.");
    auto input=options.resume;
    if (input.empty() && (!options.fresh || options.kind!=CornerModel::v10)) {
        const auto source=options.fresh?(options.kind==CornerModel::attack?CornerModel::classic:CornerModel::v10):options.kind;
        input=data/cornerPlanName(source);
    }
    if (!input.empty()) {
        if (samePath(files.candidate,input)) throw std::invalid_argument("Write Adelaide candidates to a directory separate from the starting plan.");
        state.initial=readCornerPlan(input);
        state.origin=pathString(fs::absolute(input));
    } else {
        constexpr std::array initial{11.,9.5,0.,0.,0.};
        for (std::size_t i=0;i<cornerTurns.size();++i) std::ranges::copy(initial,state.initial.begin()+5*i);
        state.origin="V10 seed plan";
    }
    if (options.fresh && options.kind==CornerModel::classic) {
        for (std::size_t i=0;i<state.initial.size();i+=5) {
            state.initial[i]*=1.25;
            state.initial[i+1]*=1.55;
        }
        state.origin+=" (classic transfer)";
    }
    state.centre=state.elite=state.initial;
    return state;
}

struct SearchRange {
    std::array<double,5> high,noise;
};

std::vector<CornerPlan> population(const SearchState& state,CornerModel kind) {
    constexpr std::array low{7.5,6.5,-3.5,-2.7,-3.5};
    constexpr std::array ranges{
        SearchRange{{18.,12.,3.5,2.7,3.5},{1.1,.7,1.2,.8,1.2}},
        SearchRange{{32.,22.,3.5,2.7,3.5},{1.76,1.33,.78,.52,.78}},
        SearchRange{{56.,27.,4.1,3.6,4.1},{2.15,1.3,.55,.38,.55}}
    };
    const auto& range=ranges[std::size_t(kind)];
    const double spread=1.-.78*double(state.completed)/state.generations;
    RandomStream rng((std::uint64_t(state.seed)<<32)|state.completed);
    std::vector<CornerPlan> candidates(state.population);
    candidates[0]=state.elite;
    candidates[1]=state.centre;
    for (std::size_t row=2;row<candidates.size();++row) {
        for (std::size_t col=0;col<state.centre.size();++col) {
            const auto dimension=col%low.size();
            const double u=std::max(rng.unit(),std::numeric_limits<double>::min());
            const double normal=std::sqrt(-2.*std::log(u))*std::cos(2.*std::numbers::pi*rng.unit());
            candidates[row][col]=std::clamp(state.centre[col]+normal*spread*range.noise[dimension],low[dimension],range.high[dimension]);
        }
    }
    return candidates;
}

std::vector<CornerTrial> evaluate(const Course& course,const DriverModel& model,CornerModel kind,
                                  const std::vector<CornerPlan>& candidates,unsigned laps,unsigned workers) {
    std::map<CornerPlan,std::size_t> unique;
    std::vector<std::size_t> jobs,duplicates;
    for (std::size_t i=0;i<candidates.size();++i) {
        const auto [entry,added]=unique.emplace(candidates[i],i);
        duplicates.push_back(entry->second);
        if (added) jobs.push_back(i);
    }
    std::vector<CornerTrial> results(candidates.size());
    std::vector<std::exception_ptr> errors(candidates.size());
    std::atomic_size_t next=0;
    std::vector<std::jthread> pool;
    for (std::size_t i=0;i<std::min<std::size_t>(workers,jobs.size());++i) pool.emplace_back([&]{
        for (auto job=next++;job<jobs.size();job=next++) {
            const auto index=jobs[job];
            try {results[index]=driveCornerPlan(course,model,kind,&candidates[index],laps);}
            catch (...) {errors[index]=std::current_exception();}
        }
    });
    pool.clear();
    for (const auto& error:errors) if (error) std::rethrow_exception(error);
    for (std::size_t i=0;i<duplicates.size();++i) if (i!=duplicates[i]) results[i]=results[duplicates[i]];
    return results;
}

void select(SearchState& state,const std::vector<CornerPlan>& candidates,const std::vector<CornerTrial>& results) {
    std::vector<decltype(cornerScores(results.front()))> scores;
    unsigned clean=0;
    for (std::size_t i=0;i<results.size();++i) {
        scores.push_back(cornerScores(results[i]));
        if (results[i].clean()) {
            ++clean;
            state.winners[results[i].laps[1]]=candidates[i];
            if (state.winners.size()>finalists) state.winners.erase(std::prev(state.winners.end()));
        }
    }
    std::size_t first=0;
    for (std::size_t sector=0;sector<cornerEnds.size();++sector) {
        const auto last=cornerEnds[sector]*5;
        std::vector<std::size_t> parents;
        for (std::size_t i=0;i<scores.size();++i) if (std::isfinite(scores[i][sector])) parents.push_back(i);
        std::ranges::stable_sort(parents,[&](auto a,auto b){return scores[a][sector]<scores[b][sector];});
        const auto count=std::min<std::size_t>(parents.size(),std::max(2u,state.population/4));
        if (count) {
            for (auto col=first;col<last;++col) {
                state.elite[col]=candidates[parents.front()][col];
                double sum=0;
                for (std::size_t parent=0;parent<count;++parent) sum+=candidates[parents[parent]][col];
                state.centre[col]=sum/double(count);
            }
        }
        first=last;
    }
    ++state.completed;
    state.history.push_back(Json::object({{"generation",state.completed},{"clean",clean},
                                         {"best_flying",state.winners.empty()?Json{}:Json(state.winners.begin()->first)}}));
    std::cout<<"Generation "<<state.completed<<"   "<<clean<<'/'<<state.population<<" clean";
    if (!state.winners.empty()) std::cout<<"   best "<<state.winners.begin()->first<<" s";
    std::cout<<std::endl;
}

Json summary(const SearchState& state,const Json& key) {
    auto report=key;
    report["origin"]=state.origin;report["seed"]=state.seed;report["population"]=state.population;
    report["generations"]=state.generations;report["completed"]=state.completed;report["history"]=state.history;
    return report;
}

Json finish(const SearchFiles& files,const SearchState& state,const Json& key,const Course& course,
            const DriverModel& model,const fs::path& data,const CornerSearch& options) {
    auto report=summary(state,key);
    const auto kind=options.kind;
    const auto reference=driveCornerPlan(course,model,kind,&state.initial,4);
    const auto stockKind=kind==CornerModel::attack?CornerModel::classic:CornerModel::v10;
    const auto stockPlan=kind==CornerModel::v10?CornerPlan{}:readCornerPlan(data/cornerPlanName(stockKind));
    const auto stock=driveCornerPlan(course,model,stockKind,kind==CornerModel::v10?nullptr:&stockPlan,4);
    report["comparison"]=kind==CornerModel::attack?"original DF-89":kind==CornerModel::classic?"trained DF-01":"stock driver at 1.09";
    report["stock"]=stock.json();
    report["initial"]=reference.json();
    report["candidate_checks"]=Json::array();

    std::vector<CornerPlan> winners;
    for (const auto& [seconds,plan]:state.winners) {
        (void)seconds;
        winners.push_back(plan);
    }
    if (winners.empty()) report["status"]="no clean training laps";
    else if (!reference.clean()) report["status"]="invalid reference stint";
    else {
        const auto attempts=evaluate(course,model,kind,winners,4,options.workers);
        std::vector<std::size_t> order;
        for (std::size_t i=0;i<attempts.size();++i) order.push_back(i);
        std::ranges::stable_sort(order,[&](auto a,auto b){return slowestFlyingLap(attempts[a])<slowestFlyingLap(attempts[b]);});
        report["status"]="no repeatable improvement";
        for (const auto i:order) {
            auto check=attempts[i].json();
            if (slowestFlyingLap(attempts[i])<slowestFlyingLap(reference)) {
                const auto left=driveCornerPlan(course,model,kind,&winners[i],2,-.75);
                const auto right=driveCornerPlan(course,model,kind,&winners[i],2,.75);
                check["offsets"]=Json::array({left.json(),right.json()});
                if (left.clean() && right.clean()) {
                    writeCornerCandidate(files.candidate,kind,model,winners[i]);
                    report["status"]="validated candidate";
                    report["candidate"]=pathString(files.candidate);
                    report["trained"]=check;
                    report["candidate_checks"].push_back(std::move(check));
                    break;
                }
            }
            report["candidate_checks"].push_back(std::move(check));
        }
    }
    write_json_atomic(files.report,report);
    return report;
}

} // namespace

Json cornerSearchStatus(const CornerSearch& options) {
    const SearchFiles files(options);
    if (!fs::exists(files.state)) return Json::object({{"status","no checkpoint"},{"model",cornerModelName(options.kind)}});
    if (fs::exists(files.report)) return read_json(files.report,4u<<20);
    const auto saved=read_json(files.state,4u<<20);
    return Json::object({{"status","checkpoint available"},{"model",saved.at("model")},{"origin",saved.at("origin")},
                         {"completed",saved.at("completed")},{"generations",saved.at("generations")},
                         {"history",saved.at("history")}});
}

Json trainCornerPlans(const DriverModel& model,const fs::path& data,const CornerSearch& options) {
    if (!model || !model->adelaide || !model->adelaide->circuit || !originalAdelaide(*model->adelaide->circuit))
        throw std::invalid_argument("Training needs the original clockwise Adelaide circuit.");
    if (!options.workers || options.workers>32) throw std::invalid_argument("Use between 1 and 32 Adelaide workers.");
    const SearchFiles files(options);
    if (samePath(files.candidate,data/cornerPlanName(options.kind)))
        throw std::invalid_argument("Use a separate output directory for Adelaide corner training.");
    fs::create_directories(options.output);
    const SearchLock lock(files.lock);
    const auto key=identity(model,options.kind);
    const bool reopening=fs::exists(files.state);
    auto state=reopening?restore(read_json(files.state,4u<<20),key,options):start(files,data,options);
    const auto through=options.through.value_or(state.generations);
    if (!through || through>state.generations || through<state.completed)
        throw std::invalid_argument("--through must fall between the saved progress and the scheduled generation count.");
    if (!reopening) write_json_atomic(files.state,state.json(key));
    const Course course{model->adelaide->circuit->nodes(),model->adelaide};
    while (state.completed<through) {
        const auto proposed=population(state,options.kind);
        select(state,proposed,evaluate(course,model,options.kind,proposed,2,options.workers));
        write_json_atomic(files.state,state.json(key));
    }
    if (state.completed==state.generations) return finish(files,state,key,course,model,data,options);
    auto report=summary(state,key);
    report["status"]="checkpoint available";
    return report;
}

} // namespace df::adelaide
