#include "corner_trial.hpp"
#include "adelaide_specialists.hpp"
#include <algorithm>
#include <limits>

namespace df::adelaide {
namespace {
Json numbers(const auto& collection) {
    Json result=Json::array();
    for (const auto value:collection) result.push_back(value);
    return result;
}
}

Json CornerTrial::json() const {
    return Json::object({{"clean",clean()},{"laps",numbers(laps)},{"sections",numbers(sections)},
                         {"faults",numbers(faults)},{"kmh",kmh},{"rpm",rpm},{"station",station},
                         {"elapsed",elapsed},{"failure",failure}});
}

CornerTrial driveCornerPlan(const Course& course,const DriverModel& model,CornerModel kind,
                          const CornerPlan* plan,unsigned laps,double offset) {
    if (!course.physics || !course.physics->circuit || !originalAdelaide(*course.physics->circuit) ||
        course.physics->circuit->gates.size()<=26 || laps<2 || laps>4 || (!plan && kind!=CornerModel::v10))
        throw std::invalid_argument("A corner trial requires the original Adelaide course and two to four laps.");
    const auto& circuit=*course.physics->circuit;
    auto race=Specialists::soloTrial(course,model,kind,offset,plan?1.:1.09);
    const auto& car=race.cars.front();
    const auto* timing=race.lapTimer(0);
    std::optional<ui::driving::HotLap> pilot;
    if (plan) {
        pilot.emplace(*plan,model,course,std::nullopt,kind);
        pilot->reset(car);
    }
    CornerTrial result;
    double previous=0;
    for (unsigned tick=0;tick<120u*150u*laps;++tick) {
        const CircuitPoint start{car.x,car.y};
        const auto gate=timing->nextGate;
        const auto finished=timing->laps;
        race.step(pilot?pilot->next(race):Input{},!pilot);
        if (pilot) pilot->moved(car);
        const auto& wheels=race.vehicle(0).forces.contacts;
        const bool contact=car.wallContact || car.touching;
        const bool invalid=car.invalidLaps!=0 || timing->invalid || timing->missedCheckpoint;
        const bool recovered=race.recoveries(0) || (race.pack() && race.pack()->driver(0).recoveries);
        if (contact || invalid || recovered || car.retired ||
            std::ranges::any_of(wheels,[](const WheelContact& wheel){return wheel.surface!=DrivingSurface::road;})) {
            const auto section=result.sections.size();
            if (result.faults.empty() || result.faults.back()!=section) result.faults.push_back(section);
        }
        if (contact || invalid || recovered || car.retired) {
            result.failure=contact?"Barrier contact":invalid?timing->message:recovered?"Recovery":"Retirement";
            break;
        }
        if (timing->laps) {
            const auto& spec=race.vehicle(0).engine.spec;
            const double fraction=std::clamp((car.rpm-spec.idleRpm)/(spec.redlineRpm-spec.idleRpm),0.,1.);
            result.kmh=std::max(result.kmh,car.speed*3.6);
            result.rpm=std::max(result.rpm,std::lerp(double(spec.engine.idleRpm),double(spec.engine.redlineRpm),fraction));
        }
        if (gate==0 && timing->laps!=finished) {
            result.laps.push_back(*timing->last);
            result.sections.push_back(*timing->last-previous);
            previous=0;
            if (result.laps.size()==laps) break;
        } else if (gate && gate!=timing->nextGate && std::ranges::find(cornerGates,gate)!=cornerGates.end()) {
            const auto crossing=circuit.gates[gate].crossing(start,{car.x,car.y});
            if (!crossing || !crossing->forward) throw std::logic_error("Missing official Adelaide sector crossing.");
            const double split=timing->elapsed-(1-crossing->fraction)*tickSeconds;
            result.sections.push_back(split-previous);
            previous=split;
        }
    }
    if (result.laps.size()!=laps && result.failure.empty()) result.failure="Timed out";
    result.station=car.trackDistance;
    result.elapsed=race.elapsed;
    return result;
}

std::array<double,cornerGates.size()> cornerScores(const CornerTrial& record) {
    const auto n=cornerGates.size();
    std::array<double,n> scores;
    scores.fill(std::numeric_limits<double>::infinity());
    const auto clean=[&](std::size_t sector){return std::ranges::find(record.faults,sector)==record.faults.end();};
    for (std::size_t i=0;i<n && i+n<record.sections.size();++i)
        if (clean(i) && clean(i+n)) scores[i]=record.sections[i+n];
    return scores;
}

double slowestFlyingLap(const CornerTrial& record) {
    if (!record.clean() || record.laps.size()<2) return std::numeric_limits<double>::infinity();
    return *std::ranges::max_element(std::span(record.laps).subspan(1));
}

} // namespace df::adelaide
