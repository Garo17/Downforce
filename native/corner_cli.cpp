#include "corner_training.hpp"
#include "grid_networks.hpp"
#include <algorithm>
#include <iostream>
#include <thread>

namespace {
using namespace df;
using namespace df::adelaide;
namespace fs=std::filesystem;

unsigned integer(std::wstring_view text) {
    if (text.empty() || text.size()>10 || text.find_first_not_of(L"0123456789")!=std::wstring_view::npos)
        throw std::invalid_argument("Expected a nonnegative whole number.");
    const auto n=std::stoull(std::wstring(text));
    if (n>std::numeric_limits<unsigned>::max()) throw std::invalid_argument("Numeric argument is out of range.");
    return unsigned(n);
}

CornerModel modelKind(std::wstring_view id) {
    if (id==L"v10") return CornerModel::v10;
    if (id==L"classic") return CornerModel::classic;
    if (id==L"attack") return CornerModel::attack;
    throw std::invalid_argument("Choose corner model v10, classic or attack.");
}

void usage() {
    std::cout<<"DOWNFORCE-Corners --model v10|classic|attack [--assets DIR]\n"
        "  --out DIR [--resume PLAN.npz | --fresh] [--seed N]\n"
        "      [--generations N] [--through N] [--population N] [--workers N]\n"
        "  --status --out DIR\n"
        "  --check [--resume PLAN.npz]\n";
}
}

int wmain(int argc,wchar_t** argv) try {
    CornerSearch options;
    options.workers=std::clamp(std::thread::hardware_concurrency(),1u,8u);
    auto assets=fs::absolute(argv[0]).parent_path();
    bool check=false,status=false;
    for (int i=1;i<argc;++i) {
        const std::wstring_view flag=argv[i];
        if (flag==L"--help") {usage();return 0;}
        if (flag==L"--check") {check=true;continue;}
        if (flag==L"--status") {status=true;continue;}
        if (flag==L"--fresh") {options.fresh=true;continue;}
        if (i+1==argc) throw std::invalid_argument("Missing option argument. See --help.");
        const std::wstring_view value=argv[++i];
        if (flag==L"--model") options.kind=modelKind(value);
        else if (flag==L"--assets") assets=fs::absolute(value);
        else if (flag==L"--out") options.output=fs::absolute(value);
        else if (flag==L"--resume") options.resume=fs::absolute(value);
        else if (flag==L"--seed") options.seed=integer(value);
        else if (flag==L"--generations") options.generations=integer(value);
        else if (flag==L"--through") options.through=integer(value);
        else if (flag==L"--population") options.population=integer(value);
        else if (flag==L"--workers") options.workers=integer(value);
        else throw std::invalid_argument("Unknown option. See --help.");
    }
    if ((status && check) || (options.fresh && !options.resume.empty()))
        throw std::invalid_argument("Choose one action and one starting plan.");
    if (status) {
        std::cout<<cornerSearchStatus(options).dump(2)<<'\n';
        return 0;
    }
    const auto data=assets/"data";
    auto model=drivers::loadModel(assets/"Adelaide.dfai",data);
    if (check) {
        const auto plan=readCornerPlan(options.resume.empty()?data/cornerPlanName(options.kind):options.resume);
        const Course course{model->adelaide->circuit->nodes(),model->adelaide};
        const auto nominal=driveCornerPlan(course,model,options.kind,&plan,4);
        const auto left=driveCornerPlan(course,model,options.kind,&plan,2,-.75);
        const auto right=driveCornerPlan(course,model,options.kind,&plan,2,.75);
        const auto report=Json::object({{"model",cornerModelName(options.kind)},{"nominal",nominal.json()},
                                       {"minus_0_75_m",left.json()},{"plus_0_75_m",right.json()}});
        std::cout<<report.dump(2)<<'\n';
        return nominal.clean() && left.clean() && right.clean()?0:2;
    }
    std::cout<<trainCornerPlans(model,data,options).dump(2)<<'\n';
    return 0;
} catch (const std::exception& error) {
    std::cerr<<error.what()<<'\n';
    return 1;
}
