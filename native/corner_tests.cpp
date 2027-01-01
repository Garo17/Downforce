#include "adelaide_specialists.hpp"
#include "corner_training.hpp"
#include "grid_networks.hpp"
#include <cmath>
#include <iostream>
#include <numeric>

namespace {
using namespace df;
using namespace df::adelaide;
namespace fs=std::filesystem;

void check(bool condition,const char* error) {
    if (!condition) throw std::runtime_error(error);
}

void reject(const auto& operation,const char* error) {
    try {operation();}
    catch (const std::exception&) {return;}
    throw std::runtime_error(error);
}

void scoreFixtures() {
    CornerTrial dirty;
    dirty.sections.assign(14,4.);
    dirty.faults={0,8};
    auto scores=cornerScores(dirty);
    check(std::isinf(scores[0]) && std::isinf(scores[1]) && scores[2]==4. && scores.back()==4.,
          "Runoff in either lap must disqualify that sector only.");
    dirty.sections.resize(10);
    scores=cornerScores(dirty);
    check(scores[2]==4. && std::isinf(scores[3]),"A trial was credited for an unreached sector.");
}

void originalStints(const Course& course,const DriverModel& model,const fs::path& data) {
    std::array<double,3> worst{};
    for (const auto kind:{CornerModel::v10,CornerModel::classic,CornerModel::attack}) {
        const auto plan=readCornerPlan(data/cornerPlanName(kind));
        for (const double offset:{0.,-.75,.75}) {
            const unsigned laps=offset==0?4:2;
            const auto record=driveCornerPlan(course,model,kind,&plan,laps,offset);
            check(record.clean() && record.laps.size()==laps && record.sections.size()==cornerGates.size()*laps,
                  "An original Adelaide plan did not finish its clean validation stint.");
            for (std::size_t lap=0;lap<record.laps.size();++lap) {
                const auto splits=std::span(record.sections).subspan(lap*cornerGates.size(),cornerGates.size());
                const double total=std::accumulate(splits.begin(),splits.end(),0.);
                check(std::abs(total-record.laps[lap])<1e-10,"Interpolated sectors do not add up to the official lap.");
            }
            if (!offset) {
                worst[std::size_t(kind)]=slowestFlyingLap(record);
                std::cout<<cornerModelName(kind)<<" original "<<worst[std::size_t(kind)]<<" s, "
                         <<record.kmh<<" km/h, "<<record.rpm<<" rpm\n";
                check(kind!=CornerModel::v10 || (record.kmh>250 && record.rpm>14500),"Wrong V10 or RPM scale.");
            }
        }
    }
    check(worst[1]<91. && worst[2]+2.<worst[1],"DF-89 classic and attack pace no longer match the original order.");
}

void training(const DriverModel& model,const fs::path& data,const fs::path& output) {
    const auto original=data/cornerPlanName(CornerModel::attack);
    const auto initial=readCornerPlan(original);
    CornerSearch options;
    options.kind=CornerModel::attack;
    options.output=output/"resumed";
    options.resume=original;
    options.generations=2;
    options.population=6;
    options.through=1;
    options.workers=1;
    const auto progress=trainCornerPlans(model,data,options);
    check(progress.at("completed").get<unsigned>()==1 && cornerSearchStatus(options).at("status").as_string()=="checkpoint available",
          "First generation did not save a resumable checkpoint.");
    reject([&]{trainCornerPlans(model,data,options);},"Training ignored a replacement source for an existing checkpoint.");
    options.resume.clear();options.through.reset();options.workers=2;
    options.seed=1989;
    reject([&]{trainCornerPlans(model,data,options);},"Training ignored a changed checkpoint seed.");
    options.seed.reset();
    const auto resumed=trainCornerPlans(model,data,options);
    check(resumed.at("completed").get<unsigned>()==2 && resumed.at("status").as_string()=="validated candidate",
          "Native resume did not produce a verified attack candidate.");
    const auto& trained=resumed.at("trained");
    check(trained.at("laps").size()==4 && trained.at("clean").as_bool() &&
          trained.at("offsets").at(0).at("clean").as_bool() && trained.at("offsets").at(1).at("clean").as_bool(),
          "The exported plan did not pass full validation.");
    const auto candidate=options.output/original.filename();
    const auto trainedPlan=readCornerPlan(candidate);
    check(initial!=trainedPlan && readCornerPlan(original)==initial,"Training replaced or saved the original plan.");

    options.output=output/"uninterrupted";options.resume=original;options.workers=1;
    const auto uninterrupted=trainCornerPlans(model,data,options);
    const auto checkpoint="adelaide_attack.checkpoint.json";
    check(resumed.at("history")==uninterrupted.at("history") &&
          read_json(output/"resumed"/checkpoint)==read_json(options.output/checkpoint) &&
          readCornerPlan(options.output/original.filename())==trainedPlan,
          "Splitting the search or changing worker count changed its result.");

    Specialists originalSprint(data,model,1989,true);
    reject([&]{setCornerCandidateDirectory(output/"missing");},"A nonexistent candidate directory was accepted.");
    fs::create_directory(output/"empty");
    reject([&]{setCornerCandidateDirectory(output/"empty");},"An empty candidate directory was accepted.");
    fs::create_directory(output/"bad");
    write_file_atomic(output/"bad"/original.filename(),"corrupt candidate");
    reject([&]{setCornerCandidateDirectory(output/"bad");},"A malformed candidate was accepted.");
    fs::copy_file(original,output/"bad"/original.filename(),fs::copy_options::overwrite_existing);
    reject([&]{setCornerCandidateDirectory(output/"bad");},"An original plan without a validation seal was accepted as a candidate.");

    const auto sources=setCornerCandidateDirectory(candidate.parent_path());
    validateCornerCandidates(model);
    check(sources=="v10 original, classic original, attack candidate" && playableCornerPlan(data,CornerModel::attack,model)==trainedPlan,
          "Playable candidate selection did not report and activate the right plans.");
    Specialists sprint(data,model,1989,true);
    auto race=sprint.start(model);
    bool changed=false;
    for (int i=0;i<int(model->adelaide->route.size());++i) {
        changed|=sprint.driver(0).offset(i)!=originalSprint.driver(0).offset(i) || sprint.driver(0).target(i)!=originalSprint.driver(0).target(i);
        check(sprint.driver(1).offset(i)==originalSprint.driver(1).offset(i) && sprint.driver(1).target(i)==originalSprint.driver(1).target(i),
              "Selecting an attack candidate changed the classic sprint driver.");
    }
    check(changed,"The sprint kept using the original attack pilot.");
    for (int tick=0;tick<600;++tick) sprint.step(race);
    check(race.cars.front().speed>10.,"The selected candidate did not drive on the playable entry point.");
    std::cout<<"Resumed and uninterrupted attack candidates matched. "<<sources<<'\n';
}

} // namespace

int wmain(int argc,wchar_t** argv) try {
    if (argc!=3) throw std::invalid_argument("Usage: corner-tests.exe ASSETS FRESH_OUTPUT");
    const auto assets=fs::absolute(argv[1]),data=assets/"data",output=fs::absolute(argv[2]);
    if (!fs::create_directories(output)) throw std::invalid_argument("Use a fresh corner test output folder.");
    const auto model=drivers::loadModel(assets/"Adelaide.dfai",data);
    const Course course{model->adelaide->circuit->nodes(),model->adelaide};
    scoreFixtures();
    originalStints(course,model,data);
    training(model,data,output);
    return 0;
} catch (const std::exception& error) {
    std::cerr<<error.what()<<'\n';
    return 1;
}
