#include "five_race.hpp"
#include "research_adaptive.hpp"
#include <iostream>

namespace {
using namespace df;
using namespace df::research;
namespace fs=std::filesystem;

void check(bool condition,const char* message)
{
    if (!condition) throw std::runtime_error(message);
}

void versions(std::string_view circuit)
{
    const std::string suffix="/"+std::string(circuit);
    check(resolvePhysics("DOWNFORCE native five-lap v1"+suffix,circuit)==Physics::v1,"v1 replay changed versions.");
    check(resolvePhysics("DOWNFORCE native five-lap v2"+suffix,circuit)==Physics::v2,"v2 replay changed versions.");
    check(resolvePhysics("DOWNFORCE native five-lap v3"+suffix,circuit)==Physics::v3,"v3 replay changed versions.");
    check(resolvePhysics("DOWNFORCE native five-lap v4"+suffix,circuit)==Physics::v4,"v4 replay changed versions.");
    check(resolvePhysics("DOWNFORCE native five-lap v5"+suffix,circuit)==Physics::v5,"v5 replay changed versions.");
    check(resolvePhysics("DOWNFORCE native five-lap v6"+suffix,circuit)==currentPhysics,"New races must use v6.");
    raceRules=threeLapRules;
    for (auto version:{Physics::v3,Physics::v4,Physics::v5,Physics::v6})
        check(resolvePhysics(versionTag(version,circuit),circuit)==version,"Wrong optional-stop replay version.");
    raceRules=fiveLapRules;
    try {
        (void)resolvePhysics("DOWNFORCE native five-lap v3/other-circuit",circuit);
    } catch (const std::runtime_error&) { return; }
    throw std::runtime_error("Version selection accepted a different circuit.");
}

void sameRunningRace(const DriverModel& street,const std::shared_ptr<const Model>& actor)
{
    const auto conditions=validationSchedule(935413);
    auto second=std::make_unique<Simulation>(actor,conditions,street,Physics::v2);
    auto third=std::make_unique<Simulation>(actor,conditions,street,Physics::v3);
    for (int tick=0;tick<1200;++tick) {
        const auto& prior=second->race();
        const auto& newer=third->race();
        for (int i=0;i<driversCount;++i) {
            const auto& old=prior.cars[i];
            const auto& now=newer.cars[i];
            check(!old.retired && !now.retired,"Pursuit fixture retired before the comparison ended.");
            check(old.x==now.x && old.y==now.y && old.heading==now.heading && old.speed==now.speed &&
                  old.gas==now.gas && old.brake==now.brake && old.gear==now.gear &&
                  old.steer==now.steer && prior.progress(i)==newer.progress(i),
                  "v3 changed a running race ahead of the first retirement.");
        }
        second->step();
        third->step();
    }
}

void trafficWeights(const DriverModel& street,const std::shared_ptr<const Model>& actor)
{
    const auto extended = withTrafficInputs(actor);
    auto arrays = extended->archive();
    for (const auto* key : {"wi_traffic","rc_w1_traffic"}) {
        auto& weights = arrays.at(key);
        const std::vector<float> probe(weights.count(),.05f);
        weights = npz::Array::make<float>(weights.shape,probe);
    }
    const auto conditions = validationSchedule(935410);
    auto original = std::make_unique<Simulation>(actor,conditions,street);
    auto prior = std::make_unique<Simulation>(actor,conditions,street,Physics::v3);
    bool changedNoise=false;
    auto neutral = std::make_unique<Simulation>(extended,conditions,street);
    auto probe = std::make_unique<Simulation>(std::make_shared<Model>(std::move(arrays)),conditions,street);
    probe->step();
    bool memoryResponded = false, racecraftResponded = false;
    for (int tick = 0; tick < 60; ++tick) {
        prior->step();
        original->step();
        neutral->step();
        for (int i = 0; i < driversCount; ++i) {
            const auto& incumbent = original->trace(i);
            const auto& extendedTrace = neutral->trace(i);
            changedNoise |= incumbent.memoryInputs!=prior->trace(i).memoryInputs;
            check(incumbent.memoryInputs==extendedTrace.memoryInputs,"Paired v4 drivers received different noise.");
            check(incumbent.memory == extendedTrace.memory && incumbent.racecraftOutputs == extendedTrace.racecraftOutputs,
                  "Adding zero traffic weights changed the incumbent's output.");
            if (!tick) {
                memoryResponded |= probe->trace(i).memory != extendedTrace.memory;
                racecraftResponded |= probe->trace(i).racecraftOutputs != extendedTrace.racecraftOutputs;
            }
        }
    }
    check(changedNoise,"New research races still use the v3 noise stream.");
    check(memoryResponded && racecraftResponded,"The new traffic inputs must reach both neural networks.");
}

void adaptiveControls(const std::shared_ptr<const Model>& seed)
{
    auto parent=withRecoveryInputs(seed);
    check(withRecoveryInputs(parent)==parent && !seed->archive().contains("reverse"),"Unsafe reverse migration.");
    auto child=obstacleChallenger(*parent,689);
    for (const auto* key:{"reverse","rc_w1_traffic","rc_wo"})
        check(parent->archive().at(key).bytes!=child->archive().at(key).bytes,"Missing obstacle mutation.");
    for (const auto* key:{"wh","wi","s4","p0","p1","p2","p3","p4","p5","p6","spacing","motor","offsets","tuning","wi_traffic","numbers","donors","pit_head","tyre_response"})
        check(parent->archive().at(key).bytes==child->archive().at(key).bytes,"Unexpected obstacle mutation.");
    Json scores=Json::array();
    for (int i=0;i<driversCount;++i) scores.push_back(i+1);
    auto inherited=inheritControls(child,Json::object({{"control_scores",scores}}),690);
    const auto frozen=inheritControls(child,Json::object({{"control_scores",scores},{"independent_controls",true}}),690);
    check(frozen.model==child && frozen.donors==std::array<int,driversCount>{},"Guarded driver controls were copied.");
    int transfers=0;
    for (int i=0;i<driversCount;++i) {
        const int donor=inherited.donors[i]-7;
        for (const auto* key:{"motor","offsets","tuning"}) {
            auto old=parent->floats(key,i),now=child->floats(key,i);
            for (size_t j=0;j<old.size();++j) {
                const bool enabled=key==std::string_view("tuning") ? j>=3 && j<6 : j<old.size()/2;
                if (!enabled) check(old[j]==now[j],"Unrelated tuning or steering changed.");
                if (donor>=0) check(inherited.model->floats(key,i)[j]==(enabled?child->floats(key,donor)[j]:now[j]),
                                    "Control transfer changed unrelated weights.");
            }
        }
        if (donor<0) continue;
        ++transfers;
        check(donor>i && donor>=20 && std::ranges::equal(inherited.model->floats("p5",i),child->floats("p5",donor)),
              "Wrong donor or incomplete pedal transfer.");
    }
    check(transfers>0 && transfers<driversCount,"Expected both mutation and inheritance.");
}

void retiredBody(const DriverModel& street,const std::shared_ptr<const Model>& actor,Physics version)
{
    const auto conditions=validationSchedule(935410);
    auto test=std::make_unique<Simulation>(actor,conditions,street,version);
    // Stage one retired body in the path of the second starter after the launch.
    auto& race=const_cast<Race&>(test->race());
    const int obstacle=conditions.grid[0]-7, follower=conditions.grid[1]-7;
    const auto start=race.cars[follower];
    for (int i=0;i<600;++i) test->step();
    auto& wreck=race.cars[obstacle];
    auto& runner=race.cars[follower];
    check(runner.speed>10.,"Fixture failed to launch the approaching car.");
    race.retire(obstacle);
    const auto frozen=race.progress(obstacle);
    const auto fuel=race.vehicle(obstacle).engine.state.fuel;
    const auto tyreAge=race.vehicle(obstacle).wheels.state.tyreAge;
    wreck.x=runner.x+3.9*std::cos(runner.heading);
    wreck.y=runner.y+3.9*std::sin(runner.heading);
    wreck.z=runner.z;
    wreck.heading=runner.heading;
    test->step();
    const auto pair=std::pair<std::size_t,std::size_t>(std::min(obstacle,follower),std::max(obstacle,follower));
    const bool hit=std::ranges::find(race.contactsThisTick(),pair)!=race.contactsThisTick().end();
    check(hit==(version>=Physics::v3),"Retired body contact differs from the pinned version.");
    const double x=wreck.x,y=wreck.y;
    runner.x=start.x;
    runner.y=start.y;
    runner.z=start.z;
    test->step();
    check(wreck.retired && !wreck.gas && race.progress(obstacle)==frozen,"Retirement advanced race progress or powered the car.");
    check(fuel==race.vehicle(obstacle).engine.state.fuel && tyreAge==race.vehicle(obstacle).wheels.state.tyreAge,
          "A coasting retired car consumed race fuel or accrued tyre mileage.");
    const double coast=std::hypot(wreck.x-x,wreck.y-y);
    check(version>=Physics::v3 ? coast>.001 && wreck.speed>0. : coast==0. && wreck.speed==0.,
          "Retired body did not preserve the contact impulse in v3 or later.");
}
} // namespace

int wmain(int argc,wchar_t** argv) try {
    if (argc!=3) throw std::runtime_error("Usage: research-physics-tests <native assets directory> <archived G373 GRID>");
    const auto assets=fs::path(argv[1]);
    const auto street=drivers::loadModel(assets/"Adelaide.dfai",assets/"data");
    check(bool(street->adelaide),"Research circuit assets are missing.");
    const auto seed=Checkpoint::load(fs::path(argv[2]));
    check(seed.generation()==373,"Use the archived Generation 373 seed.");
    versions(street->adelaide->key);
    sameRunningRace(street,seed.model);
    trafficWeights(street,seed.model);
    adaptiveControls(seed.model);
    for (auto version:{Physics::v1,Physics::v2,Physics::v3,Physics::v4,Physics::v5,Physics::v6}) retiredBody(street,seed.model,version);
    std::cout<<"Five-lap version tags, traffic weights and retired-body physics passed.\n";
    return 0;
} catch (const std::exception& error) {
    std::cerr<<error.what()<<'\n';
    return 1;
}
