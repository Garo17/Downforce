#include "adelaide_specialists.hpp"
#include "live.hpp"
#include <cmath>

namespace df::adelaide {
Specialists::Specialists(const std::filesystem::path& data,DriverModel model,unsigned seed,bool sprint)
    :seed_(seed)
{
    if (!model || !model->adelaide || !model->adelaide->circuit || !originalAdelaide(*model->adelaide->circuit))
        throw std::invalid_argument("Select the original clockwise Adelaide circuit.");
    Course course{model->adelaide->circuit->nodes(),model->adelaide};
    // The driver variation stream is keyed by the original car index.
    const auto base=std::uint64_t(seed)*(sprint?32u:1u);
    drivers_.reserve(sprint?2:1);
    drivers_.emplace_back(playableCornerPlan(data,CornerModel::attack,model),model,course,base,CornerModel::attack);
    if (sprint) drivers_.emplace_back(playableCornerPlan(data,CornerModel::classic,model),model,course,base+2,CornerModel::classic);
}

Race Specialists::start(DriverModel model)
{
    RaceSettings setup;
    setup.track=model->adelaide;setup.seed=seed_;
    setup.recoverStalled=false;
    if (sprint()) {
        auto live=std::make_shared<LiveSettings>();
        live->officials=live->damage=false;
        live->marshalRecovery=true;
        setup.live=std::move(live);
    }
    const auto& circuit=*setup.track->circuit;
    if (!originalAdelaide(circuit)) throw std::invalid_argument("The exhibition needs the Adelaide start line.");
    // The two-car default grid is #09 on pole and #07 second.
    Race race(circuit.nodes(),int(drivers_.size()),sprint()?2:0,{},std::move(setup));
    for (std::size_t k=0;k<drivers_.size();++k) {
        const auto offset=sprint()?(k?-1.6:1.6):0.;
        const auto stagger=sprint() && !k?14.:0.;
        auto& car=race.cars[k];
        if (car.number!=(k?9:7)) throw std::logic_error("Unexpected DF-89 sprint entry.");
        place(race,k,offset,stagger);
        drivers_[k].reset(car);
    }
    race.classify();
    return race;
}

void Specialists::place(Race& race,std::size_t seat,double offset,double stagger) {
    const auto& circuit=*race.settings().track->circuit;
    const auto& spawn=circuit.spawn.value();
    const auto direction=circuit.gates.front().forward;
    const auto side=stagger || race.cars.size()>1 ? direction.right() : CircuitPoint{-std::sin(spawn.heading),std::cos(spawn.heading)};
    const auto centre=spawn.center-direction*stagger+side*offset;
    const double before=(spawn.center-circuit.gates.front().center).dot(direction)-stagger;
    race.place(seat,before,offset);
    auto& car=race.cars[seat];
    car.x=centre.x;car.y=centre.y;car.heading=spawn.heading;
    car.z=circuit.drivingHeight(centre.x,centre.y,car.z);
}

VehicleSetup v10CornerCar() {
    auto car=VehicleSetup::club();
    car.spec.engine=engineGeometry(EngineFamily::v10);
    car.engine.clutch=false;
    return car;
}

Race Specialists::soloTrial(const Course& course,DriverModel model,CornerModel kind,double offset,double pace) {
    RaceSettings setup;
    setup.track=course.physics;
    setup.recoverStalled=false;
    if (kind==CornerModel::v10) {
        auto pack=std::make_shared<drivers::PackSettings>();
        pack->launch=false;
        pack->assignments.push_back({pace});
        setup.pack=std::move(pack);
        auto live=std::make_shared<LiveSettings>();
        live->officials=false;live->recovery=false;live->allowStranded=true;
        setup.live=std::move(live);
        setup.entries.push_back(v10CornerCar());
        Race race(course.nodes,1,0,model,std::move(setup));
        auto& car=race.cars.front();
        car.x-=std::sin(car.heading)*offset;
        car.y+=std::cos(car.heading)*offset;
        return race;
    }
    Race race(course.nodes,1,0,{},std::move(setup));
    place(race,0,offset,0);
    return race;
}

void Specialists::step(Race& race)
{
    if (race.cars.size()!=drivers_.size() || race.gridDrivers_ || race.pack_)
        throw std::logic_error("The DF-89 specialist grid has changed.");
    if (race.live()) race.live()->begin(race);
    for (std::size_t k=0;k<drivers_.size();++k) {
        // The faster car continues on its cool-down lap while the second
        // car is still racing. Race keeps its precise finish time locked.
        if (race.cars[k].retired) continue;
        if (race.ticks_%4==0) ++race.decisions_;
        race.inputs_[k]=drivers_[k].next(race,k,sprint()?&drivers_[1]:nullptr);
    }
    ++race.ticks_;race.elapsed+=tickSeconds;
    race.physics(true,false);
    for (std::size_t k=0;k<drivers_.size();++k) if (!race.cars[k].retired) drivers_[k].moved(race.cars[k]);
}
} // namespace df::adelaide
