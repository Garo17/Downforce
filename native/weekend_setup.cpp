#include "weekend.hpp"
#include "equipment.hpp"
#include "factory.hpp"
#include <stdexcept>

namespace df {
namespace {
const char* sheetKey(std::size_t seat,bool rain) {
    if (seat>=2) throw std::out_of_range("Select one of your two drivers.");
    return rain ? (seat?"wet_08":"wet_07") : (seat?"dry_08":"dry_07");
}
Json rackConfig(const RackSetup& s) {
    return Json::array({s.index,s.mode,s.wear,s.servo,s.bent});
}
}

bool Weekend::canEditSetup() const {
    return spec_.kind==career::SessionKind::Championship && (!started() || done()) && !qualified() && !complete();
}

void Weekend::setupPair(std::string_view key,const Json& pair) {
    if (!canEditSetup()) throw std::invalid_argument("Adjust the car between runs before qualifying.");
    auto staged=physical_;
    auto changes=Json::object({{std::string(key),pair}});
    if (staged.setup.is_null()) staged.setup=Json::object();
    factory::applyWeekendSetup(staged.setup,changes,staged.rules.year);
    for (std::size_t i=0;i<2;++i) factory::fit(staged,i).validate();
    // A null value is an explicit reset and must survive classification.
    staged.setup["garage_edits"][key]=pair;
    physical_=std::move(staged);
}

void Weekend::setEquipment(std::size_t seat,equipment::Setting setting,int value) {
    const bool inGarage=spec_.kind==career::SessionKind::Championship &&
        (!started() || done()) && !complete();
    if (seat>=2 || !inGarage || (!equipment::mode(setting) && !canEditSetup()))
        throw std::invalid_argument("Change hardware between runs before qualifying.");
    equipment::edit(physical_.setup,physical_.rules.year,seat,setting,value);
}

void Weekend::steering(std::size_t seat,int ratio,int assist) {
    if (seat>=2 || spec_.kind!=career::SessionKind::Championship || complete())
        throw std::invalid_argument("The steering board is closed.");
    if (ratio<-1 || (ratio>=0 && !canEditSetup()))
        throw std::invalid_argument("Choose the steering ratio before qualifying.");
    if (started() && !done()) {
        auto& r=race();
        auto& car=r.cars.at(seat);
        if (report_.run!=Run::race || car.retired || car.finished || r.visiting(seat) || r.waiting(seat))
            throw std::invalid_argument("Wait for the car to return to the track.");
        auto& v=r.vehicle(seat);
        if (v.rack.year<1991) throw std::invalid_argument("This chassis has no power steering.");
        v.rack.select(assist);
        auto setup=v.engine.setup();
        setup.steeringAssist=assist!=0;
        v.engine.configure(setup);
        v.setup.engine.steeringAssist=setup.steeringAssist;
        v.setup.rack.mode=assist;
        return;
    }
    auto pair=Json::array();
    for (std::size_t i=0;i<2;++i) {
        auto rack=factory::fit(physical_,i).rack;
        if (i==seat) {
            if (ratio>=0) rack.index=ratio;
            if (ratio<0 && rack.year<1991) throw std::invalid_argument("This chassis has no power steering.");
            rack.mode=assist;
            rack.validate();
        }
        pair.push_back(rackConfig(rack));
    }
    physical_.setup["steering_setup"]=std::move(pair);
    physical_.setup["steering_edited"]=true;
}

const Json* Weekend::bestSheet(std::size_t seat,bool rain) const {
    const auto* sheets=physical_.setup.find("practice_sheets");
    return sheets ? sheets->find(sheetKey(seat,rain)) : nullptr;
}

void Weekend::storePracticeSetups() {
    const bool rain=choice_.sky==Sky::rain;
    for (std::size_t i=0;i<2;++i) {
        const auto& best=report_.timing[i].best;
        if (!best || *best<=0) continue;
        const auto* previous=bestSheet(i,rain);
        if (previous && (*previous)["seconds"].as_number()<=*best) continue;
        auto sheet=Json::object({{"seconds",*best}});
        for (const auto key:{"suspension","brake_setup","gear_setup"}) {
            const auto* pair=physical_.setup.find(key);
            sheet[key]=pair && pair->is_array()?pair->at(i):Json{};
        }
        physical_.setup["practice_sheets"][sheetKey(i,rain)]=std::move(sheet);
    }
}
} // namespace df
