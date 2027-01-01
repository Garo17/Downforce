#include "track_probe.hpp"

#include <iostream>
#include <numeric>

namespace {
using namespace df;
using namespace df::drivers;

void check(bool ok,std::string_view message)
{
    if (!ok) throw std::runtime_error(std::string(message));
}

template<class F> void invalid(F fn)
{
    bool threw=false;
    try { fn(); } catch (const std::exception&) { threw=true; }
    check(threw,"Invalid driver save or assignment was accepted.");
}

void personal(const Networks& weights)
{
    const Vision input{.1,.6,.5,1,.3,.9};
    const auto features=drivingFeatures(weights.teacher.steer,input);
    check(std::abs(features[1]-.1218955491497)<1e-6 && std::abs(features[4]-.343970277971)<1e-6,
          "Original imitation features differ.");
    const auto cautious=adapt(input,1),attack=adapt(input,2);
    check(std::abs(cautious[2]-.4028)<1e-12 && cautious[5]==1 && attack[0]>.1 && attack[2]>.5 && attack[5]<.9,
          "Driver corrections lost their physical bounds.");
    Learning profile;
    for (int i=0;i<3230;++i) {
        const bool traffic=i%333>114;
        if (i%4==0) profile.select(traffic,(i/4)%3,features);
        profile.record(.125,i%300<18,i%400<32,i==1500,i%520==0);
        if (i%123==97) {
            const auto state=profile.save();
            profile=Learning::load(Json::parse(state.dump()));
            check(profile.save().dump()==state.dump(),"Resume changed a pending reward or fitted head.");
        }
    }
    const Learning::Visits visits{{{1,1,2},{5,2,1}}};
    const Learning::Scores scores{{{-2.8,-60.4,32.8},{6.64,-23.4,-2.}}};
    check(profile.windows()==12 && profile.visits()==visits,"Incorrect driver exploration schedule.");
    for (int c=0;c<2;++c)
        for (int arm=0;arm<arms;++arm)
            check(std::abs(profile.scores()[c][arm]-scores[c][arm])<1e-11,"Original reward differs.");
    const auto original=profile.save();
    auto damaged=original;
    damaged["heads"][0][1][0]=8.05;
    invalid([&]{ Learning::load(damaged); });
    damaged=original;
    damaged["pending"][1][1]=240;
    invalid([&]{ Learning::load(damaged); });
    damaged=original;
    damaged["extra"]=true;
    invalid([&]{ Learning::load(damaged); });
    Learning contact;
    contact.select(true,2,features);
    for (int i=0;i<120;++i) contact.record(.2,true,false,false,0);
    auto next=Learning::load(contact.save());
    next.newSession();
    check(next.pending(true).ticks==120 && !next.pending(true).touching && next.pending(true).features.has_value(),
          "Starting a new session discarded half an experience window.");
    for (int i=0;i<120;++i) next.record(.2,true,false,false,0);
    check(next.windows()==1 && !contact.windows() && std::abs(next.scores()[1][2]+16)<1e-8,
          "Independent session or contact debouncing failed.");
}

RaceSettings gridFor(const Course& course,std::size_t count)
{
    RaceSettings s;
    s.track=course.physics;
    auto pack=std::make_shared<PackSettings>();
    for (std::size_t i=0;i<count;++i)
        pack->assignments.push_back({1.-.018*i,1,Tactic::race,Learning{}});
    pack->duel=count==2;
    pack->launch=false;
    s.pack=pack;
    return s;
}

void grids(const std::filesystem::path& assets,const DriverModel& model)
{
    PracticeCache cache;
    unsigned finishers=0;
    for (auto name:circuitCalendar) {
        auto route=Course::load(resolveCircuit(assets,name),false,0);
        auto s=gridFor(route,6);
        auto pack=std::make_shared<PackSettings>(*s.pack);
        s.pack=pack;
        auto policy=cache.train(route,model);
        check(policy.has_value(),"Practice ended without returning a route policy.");
        std::stop_source stop;
        stop.request_stop();
        check(!cache.train(route,model,stop.get_token()),"Cancelled rollouts should not publish a policy.");
        check(policy->save()==cache.train(route,model)->save(),"Cached practice differs from fresh rollouts.");
        pack->practice=RoutePolicy::load(Json::parse(policy->save().dump()));
        s.grid={10,8,7,9,12,11};
        Race race(route.nodes,6,1,model,s);
        check(race.cars[0].position==3 && race.cars[3].position==1,"Qualifying grid changed driver identity.");
        while (race.elapsed<240 && std::any_of(race.cars.begin(),race.cars.end(),[](auto& c){return !c.finished;}))
            race.step({},true);
        unsigned n=0;
        for (unsigned i=0;i<6;++i) {
            const auto& car=race.cars[i];
            const auto& p=race.pack()->driver(i);
            check(p.team.learning->windows()>1 && p.decisions>120,"Pack missed a driver's competitive experience.");
            check(!pack->assignments[i].learning->windows(),"Live racing overwrote the original driver profile.");
            n+=car.finished;
        }
        finishers+=n;
        std::cout<<name<<" "<<n<<"/6, last "<<race.elapsed<<" s\n";
        check(n==6,"A calendar practice race did not finish.");
        if (name==circuitCalendar.front()) {
            auto invalidPack=std::make_shared<PackSettings>(*pack);
            invalidPack->practice->circuit="unknown";
            auto corrupted=s;
            corrupted.pack=invalidPack;
            invalid([&]{ Race wrong(route.nodes,6,1,model,corrupted); });
            auto duel=gridFor(route,2);
            duel.variationSeed=91;
            Race a(route.nodes,2,1,model,duel),b(route.nodes,2,1,model,duel);
            for (int t=0;t<500;++t) {
                a.step({.2},false);
                b.step({.2},false);
            }
            check(a.cars[0].gas==.2 && !a.pack()->driver(0).team.learning->windows()
                  && a.pack()->driver(1).team.learning->windows()>=1 && a.cars[1].x==b.cars[1].x,
                  "Duel or seeded human takeover changed.");
        }
    }
    std::cout<<finishers<<" GP1 club practice finishers after six-sector learning.\n";
}

} // namespace

int main(int argc,char** argv) try {
    if (argc!=2) throw std::invalid_argument("gp-tests <assets>");
    const std::filesystem::path assets=argv[1];
    const auto model=drivers::loadModel(assets/"Adelaide.dfai",assets/"data");
    personal(*model->controls);
    grids(assets/"circuits",model);
    std::cout<<"GP1 driver tests passed.\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
