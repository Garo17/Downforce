#include "grid_train.hpp"
#include "grid_driver.hpp"
#include <iostream>
#include <numeric>

namespace {
using namespace df;
using namespace df::grid_fit;
void require(bool yes,const char* message) { if (!yes) throw std::runtime_error(message); }
template<class F> void rejects(F problem) {
    bool rejected=false;
    try {problem();} catch (const std::exception&) {rejected=true;}
    require(rejected,"Bad specialist input accepted.");
}

void compare(const npz::Archive& a,const npz::Archive& b) {
    require(a.size()==b.size(),"Unexpected model keys.");
    for (const auto& [key,x]:a) {
        const auto& y=b.at(key);
        require(x.shape==y.shape && x.dtype==y.dtype && x.bytes==y.bytes,"Training changed with worker count.");
    }
}

void shared(const Options& options,const academy::Course& course,const Path& out) {
    const auto& stock=*course.specialists->controls;
    const auto road=trainRoad(options);
    const auto pairs=trainRacecraft(course);
    const auto pedals=trainPedals(2);
    npz::write(out/"grid_road.npz",road);
    npz::write(out/"grid_racecraft.npz",pairs);
    npz::write(out/"grid_pedals.npz",pedals);
    std::filesystem::copy_file(options.assets/"data"/"driver.npz",out/"driver.npz");
    drivers::Networks model;
    model.loadRoad(road);
    model.loadPairs(pairs);
    const auto reference=npz::read(options.assets/"data"/"grid_road.npz");
    for (const auto& name:{"style","gains","gate"}) {
        const auto old=reference.at(name).values<double>();
        const auto now=road.at(name).values<double>();
        double delta=0;
        require(old.size()==now.size(),"Unexpected road metadata.");
        for (std::size_t i=0;i<old.size();++i) delta=std::max(delta,std::abs(old[i]-now[i]));
        require(delta<1.e-10,"Road gains, gate or style drifted.");
        std::cout<<"Road "<<name<<" maximum difference "<<delta<<'\n';
    }
    double maxSpeed=0,maxLine=0,maxOther=0;
    for (int k=0;k<6;++k) for (std::size_t i=0;i<model.stations;++i) {
        const auto& a=model.road[k][i];
        const auto& b=stock.road[k][i];
        for (int j=0;j<3;++j) maxLine=std::max(maxLine,std::abs(a.line[j]-b.line[j]));
        maxSpeed=std::max(maxSpeed,std::abs(a.speed-b.speed));
        for (auto d:{a.queueOffset-b.queueOffset,a.queueSpeed-b.queueSpeed,a.exitPush-b.exitPush,a.bias-b.bias,
                    a.gap-b.gap,a.closing-b.closing,a.acceleration-b.acceleration,a.velocity-b.velocity,
                    a.pairedBias-b.pairedBias,a.pairedVelocity-b.pairedVelocity})
            maxOther=std::max(maxOther,std::abs(d));
    }
    std::cout<<"Original road maxima, speed "<<maxSpeed<<", line "<<maxLine<<", other "<<maxOther<<'\n';
    // The bundled road was fitted before the newer solo plans. Preserve those
    // independent checkpoints and compare all unchanged traffic coefficients.
    double traffic=0;
    for (int k=0;k<6;++k) for (std::size_t i=0;i<model.stations;++i) {
        const auto& a=model.road[k][i];
        const auto& b=stock.road[k][i];
        for (auto d:{a.bias-b.bias,a.gap-b.gap,a.closing-b.closing,a.acceleration-b.acceleration,
                     a.velocity-b.velocity,a.pairedBias-b.pairedBias,a.pairedVelocity-b.pairedVelocity})
            traffic=std::max(traffic,std::abs(d));
    }
    require(traffic<1.e-6,"Learned traffic coefficients differ from the reference.");
    for (int mode=0;mode<5;++mode) {
        const auto& a=model.contests[mode];
        const auto& b=stock.contests[mode];
        require(a.w==b.w && a.b==b.b && a.v==b.v && a.u==b.u,"Racecraft fit changed a threshold or a learned action.");
    }
    drivers::PilotWeights fitted;
    auto shifts=pedals.at("p0").values<double>();
    std::copy(shifts.begin(),shifts.end(),fitted.shifts.begin());
    for (int mode=0;mode<12;++mode) for (int j=0;j<=1000;++j) {
        const auto speed=j*.1+.000013;
        require(fitted.shift(speed,mode%6+1,mode>=6)==stock.teacher.shift(speed,mode%6+1,mode>=6),
                "Fitted shift differs from the archived teacher.");
    }
}

void personal(Options options,const academy::Course& course,const Path& out) {
    auto rows=collect(course,options);
    const auto practice=out/"practice.npz";
    for (auto& data:rows) {
        require(data.size()>512,"Incomplete three-lap practice.");
        data.resize(512);
    }
    npz::write(practice,pack(rows));
    require(readPractice({practice})==rows,"Practice storage changed examples.");
    options.practice={practice};options.epochs=2;options.workers=1;
    options.validation=practice;
    rejects([&]{fit(course,options);});
    options.validation.clear();
    auto fleet=fit(course,options);
    options.workers=3;
    compare(fleet,fit(course,options));
    npz::write(out/"grid_drivers.npz",fleet);
    auto candidate=academy::Course::load(options.assets,out);
    require(candidate.identity!=course.identity,"Specialists absent from training identity.");
    const auto& net=candidate.specialists->controls->individual[7];
    require(net.pedals.b.size()==96 && net.steer.c.size()==64,"Expected trained individual controllers.");
    const auto& teacher=course.specialists->controls->teacher;
    for (std::size_t i=0;i<teacher.steer.w.size();++i)
        require(net.steer.w[(i/40)*80+i%40]==teacher.steer.w[i],"Frozen steering neurons changed.");
    for (std::size_t i=0;i<teacher.pedals.u.size();++i)
        require(net.pedals.u[i]==teacher.pedals.u[i],"Frozen brake or throttle readout changed.");
    for (const auto& model:candidate.specialists->controls->individual)
        require(model.shifts==teacher.shifts,"Personal fitting changed the shift thresholds.");
    Race race(candidate.nodes,26,3,candidate.specialists,{});
    require(race.gridField()!=nullptr,"Specialist networks did not attach to the race.");
    for (int i=0;i<720;++i) race.step({},true);
    for (int i=0;i<26;++i) {
        const auto& pilot=race.gridField()->pilot(i);
        require(pilot.decisions && std::isfinite(pilot.request.steer) && std::isfinite(race.cars[i].speed),
                "Invalid fitted driver.");
    }
    options.teacher=out/"grid_drivers.npz";
    rejects([&]{fit(course,options);});
    fleet.erase("numbers");
    rejects([&]{drivers::Networks().loadPersonal(fleet);});
    rows[7][4][8]=std::numeric_limits<float>::infinity();
    npz::write(out/"invalid.npz",pack(rows));
    rejects([&]{readPractice({out/"invalid.npz"});});
    std::cout<<"Practice round-trip, held-out split, worker determinism, frozen paths, 26 drivers, invalid data passed.\n";
}
} // namespace

#ifdef _WIN32
int wmain(int argc,wchar_t** argv) try {
#else
int main(int argc,char** argv) try {
#endif
    if (argc!=3) throw std::runtime_error("Use grid-fit-tests ASSETS FRESH_OUTPUT");
    Options options;
    options.assets=std::filesystem::absolute(argv[1]);
    const Path out=std::filesystem::absolute(argv[2]);
    require(std::filesystem::create_directories(out),"Use a fresh test directory.");
    const auto course=academy::Course::load(options.assets);
    shared(options,course,out);
    personal(options,course,out);
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
