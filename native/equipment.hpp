#pragma once
#include "career.hpp"
#include "race.hpp"
#include <cmath>

namespace df::equipment {

inline constexpr std::array<std::string_view,6> keys{
    "fuel_setup","oil_setup","cooling_setup","electrical_setup","hydraulic_setup","steering_setup"
};
inline constexpr std::array<std::string_view,4> chassisKeys{
    "fuel_setup","electrical_setup","hydraulic_setup","steering_setup"
};

enum class Setting {
    tank,pumpMode,oilGrade,oilCapacity,oilPump,scavenge,radiator,opening,oilCooler,
    battery,electrical,hydraulics
};

inline bool mode(Setting setting) {
    return setting==Setting::pumpMode || setting==Setting::electrical || setting==Setting::hydraulics;
}

inline void require(bool valid) {
    if (!valid) throw std::invalid_argument("Invalid garage equipment setting for this chassis.");
}

inline int selected(const Json& value,int low,int high,int step=1) {
    require(value.is_integer());
    const int choice=value.get<int>();
    require(choice>=low && choice<=high && (choice-low)%step==0);
    return choice;
}

inline double reading(const Json& value,double low=0,double high=1) {
    require(value.is_number());
    const double wear=value.as_number();
    require(std::isfinite(wear) && wear>=low && wear<=high);
    return wear;
}

inline RackSetup rack(const Json& value,int year) {
    require(value.is_array() && value.size()==5);
    RackSetup result{year,selected(value.at(0),0,2),selected(value.at(1),0,2),
        reading(value.at(2)),reading(value.at(3)),reading(value.at(4),-1,1)};
    result.validate();
    return result;
}

inline Json stock(std::string_view key,int year) {
    if (key=="fuel_setup") return Json::array({0,0,0.,0.});
    if (key=="oil_setup") return Json::object({{"grade",1},{"capacity",10},{"pump",1},{"scavenge",1}});
    if (key=="cooling_setup") return Json::object({{"radiator",1},{"opening",75},{"oil",1}});
    if (key=="electrical_setup") return Json::array({1,0,1.,0.,0.,0.,0.});
    if (key=="hydraulic_setup") return Json::array({0,1.,0.,0.,0.,0.,1.,1.,0.,0.});
    if (key=="steering_setup") return Json::array({1,int(year>=1991),0.,0.,0.});
    throw std::invalid_argument("Unknown garage equipment.");
}

inline void validateRow(std::string_view key,const Json& row,int year) {
    if (key=="oil_setup") {
        require(row.is_object() && row.size()==4);
        selected(row["grade"],0,2); selected(row["capacity"],8,12);
        selected(row["pump"],0,2); selected(row["scavenge"],0,2);
    } else if (key=="cooling_setup") {
        require(row.is_object() && row.size()==3);
        selected(row["radiator"],0,2); selected(row["opening"],40,100,5); selected(row["oil"],0,2);
    } else if (key=="steering_setup") {
        (void)rack(row,year);
    } else {
        const bool hydraulics=key=="hydraulic_setup";
        const auto size=stock(key,year).size();
        require(row.is_array() && row.size()==size);
        const std::size_t firstWear=hydraulics?1:2;
        for (std::size_t i=0;i<firstWear;++i) selected(row.at(i),0,hydraulics&&year<1986?1:2);
        for (std::size_t i=firstWear;i<size;++i) reading(row.at(i));
        if (hydraulics && year<1986) require(row.at(3).as_number()==0 && row.at(4).as_number()==0);
    }
}

inline void validatePair(std::string_view key,const Json& pair,int year) {
    require(pair.is_array() && pair.size()==2);
    for (const auto& row:pair.as_array()) validateRow(key,row,year);
}

inline void restore(career::SessionSpec& physical,const Json& original) {
    Json setup=physical.setup;
    for (const auto key:keys) if (const auto* pair=original.find(key);pair && !pair->is_null()) {
        validatePair(key,*pair,physical.rules.year);
        setup[key]=*pair;
    }
    physical.setup=std::move(setup);
}

inline void validate(const Json& setup,int year) {
    for (const auto key:keys) if (const auto* pair=setup.find(key);pair && !pair->is_null())
        validatePair(key,*pair,year);
}

inline const Json* row(const Json& setup,std::string_view key,std::size_t seat) {
    const auto* pair=setup.find(key);
    return pair && !pair->is_null()?&pair->at(seat):nullptr;
}

inline std::optional<std::size_t> worksSeat(const career::SessionSpec& physical,std::size_t entry) {
    if (entry<2) return entry;
    if (entry!=5) return {};
    if (const auto* customer=physical.setup.find("customer");customer && !customer->is_null()) return {};
    const auto* seat=physical.setup.find("works_chassis");
    if (!seat || seat->is_null()) return {};
    const int works=seat->get<int>();
    if (works<0 || works>=2) return {};
    return static_cast<std::size_t>(works);
}

inline void apply(VehicleSetup& car,const Json& setup,std::size_t seat) {
    auto& engine=car.engine;
    if (const auto* fuel=row(setup,"fuel_setup",seat)) {
        engine.tank=fuel->at(0).get<int>();
        engine.pumpMode=fuel->at(1).get<int>();
    }
    if (const auto* oil=row(setup,"oil_setup",seat))
        engine.oil={(*oil)["grade"].get<int>(),(*oil)["capacity"].get<int>(),
                    (*oil)["pump"].get<int>(),(*oil)["scavenge"].get<int>()};
    if (const auto* cooling=row(setup,"cooling_setup",seat))
        engine.cooling={(*cooling)["radiator"].get<int>(),(*cooling)["opening"].get<int>(),(*cooling)["oil"].get<int>()};
    if (const auto* electrical=row(setup,"electrical_setup",seat)) {
        engine.batterySize=electrical->at(0).get<int>();
        engine.electricalMode=electrical->at(1).get<int>();
    }
    if (const auto* hydraulic=row(setup,"hydraulic_setup",seat)) engine.hydraulicMode=hydraulic->at(0).get<int>();
    if (const auto* steering=row(setup,"steering_setup",seat)) {
        car.rack=rack(*steering,car.spec.year);
        engine.steeringAssist=car.rack.mode!=0;
    }
}

inline void install(Vehicle& car,const Json& setup,std::size_t seat) {
    auto& engine=car.engine;
    if (const auto* fuel=row(setup,"fuel_setup",seat)) {
        auto& pump=engine.state.delivery;
        pump.wear=fuel->at(2).as_number();
        pump.reserveWear=fuel->at(3).as_number();
        pump.running=(pump.backup?pump.reserveWear:pump.wear)<1;
    }
    if (const auto* electrical=row(setup,"electrical_setup",seat)) {
        auto& power=engine.state.electrical;
        power.health=electrical->at(2).as_number();
        power.wear=electrical->at(3).as_number();
        power.belt=electrical->at(4).as_number();
        power.regulator=electrical->at(5).as_number();
        power.wiring=electrical->at(6).as_number();
        power.voltage=12.8-0.8*(1-power.health);
    }
    if (const auto* hydraulic=row(setup,"hydraulic_setup",seat)) {
        HydraulicState circuit;
        circuit.fluid=hydraulic->at(1).as_number();
        circuit.leak=hydraulic->at(2).as_number();
        circuit.wear=hydraulic->at(3).as_number();
        circuit.accumulator=hydraulic->at(4).as_number();
        circuit.contamination=hydraulic->at(5).as_number();
        circuit.brakeFluid={hydraulic->at(6).as_number(),hydraulic->at(7).as_number()};
        circuit.brakeLeak={hydraulic->at(8).as_number(),hydraulic->at(9).as_number()};
        circuit.reserve=engine.spec.year>=1986?std::min(1.,circuit.fluid/.25):0.;
        engine.installHydraulics(circuit);
    }
}

inline Json captureChassis(const Race& race) {
    auto equipment=Json::object();
    for (const auto key:chassisKeys) equipment[key]=Json::array();
    for (std::size_t seat=0;seat<2;++seat) {
        const auto& car=race.vehicle(seat);
        const auto& setup=car.engine.setup();
        const auto& state=car.engine.state;
        const auto& f=state.delivery;
        const auto& e=state.electrical;
        const auto& h=state.hydraulics;
        const auto& r=car.rack;
        equipment["fuel_setup"].push_back(Json::array({setup.tank,setup.pumpMode,f.wear,f.reserveWear}));
        equipment["electrical_setup"].push_back(Json::array({setup.batterySize,setup.electricalMode,e.health,e.wear,
            e.belt,e.regulator,e.wiring}));
        equipment["hydraulic_setup"].push_back(Json::array({setup.hydraulicMode,h.fluid,h.leak,h.wear,h.accumulator,
            h.contamination,h.brakeFluid[0],h.brakeFluid[1],h.brakeLeak[0],h.brakeLeak[1]}));
        equipment["steering_setup"].push_back(Json::array({r.index,r.mode,r.wear,r.servo,r.bent}));
    }
    return equipment;
}

inline void edit(Json& setup,int year,std::size_t seat,Setting setting,int value) {
    struct Control {
        std::string_view system;
        std::string_view field;
        std::size_t index=0;
    };
    static constexpr std::array<Control,12> controls{{
        {"fuel_setup","",0},{"fuel_setup","",1},{"oil_setup","grade"},{"oil_setup","capacity"},
        {"oil_setup","pump"},{"oil_setup","scavenge"},{"cooling_setup","radiator"},
        {"cooling_setup","opening"},{"cooling_setup","oil"},{"electrical_setup","",0},
        {"electrical_setup","",1},{"hydraulic_setup","",0}
    }};
    const auto& control=controls.at(static_cast<std::size_t>(setting));
    const auto defaults=stock(control.system,year);
    auto pair=setup.value(control.system,Json::array({defaults,defaults}));
    if (pair.is_null()) pair=Json::array({defaults,defaults});
    auto& selectedRow=pair.at(seat);
    if (control.field.empty()) {
        auto& current=selectedRow.at(control.index);
        if (setting==Setting::battery && current.get<int>()!=value) selectedRow.at(2)=1.;
        current=value;
    } else selectedRow[control.field]=value;
    validatePair(control.system,pair,year);
    setup[control.system]=std::move(pair);
    setup["equipment_edited"]=true;
}

} // namespace df::equipment
