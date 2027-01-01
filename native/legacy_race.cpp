#include "legacy.hpp"
#include "legacy_envelope.hpp"
#include "factory_internal.hpp"
#include <algorithm>
#include <cmath>

namespace df::legacy {
namespace {
void require(bool okay,std::string_view message="Invalid original race checkpoint.") {
    if (!okay) throw std::runtime_error(std::string(message));
}
const Json::Array& array(const Json& data,std::size_t size) {
    const auto& rows=data.as_array();
    require(rows.size()==size);
    return rows;
}
int integer(const Json& data,int low,int high) {
    auto value=data.get<int>();
    require(value>=low && value<=high,"An integer in the original race is outside its accepted range.");
    return value;
}
double number(const Json& data,double low,double high) {
    auto value=data.as_number();
    require(value>=low && value<=high,"A reading in the original race is outside its accepted range.");
    return value;
}
std::optional<double> time(const Json& data,double high) {
    if (data.is_null()) return {};
    return number(data,0,high);
}
template<class State>
using Gauge=std::pair<std::string_view,double State::*>;

template<class State,std::size_t N>
void gauges(State& state,const Json& record,const Gauge<State> (&fields)[N],double low,double high) {
    for (const auto& [key,member]:fields) state.*member=number(record[key],low,high);
}
template<std::size_t N>
void numbers(std::array<double,N>& out,const Json& rows,double low,double high) {
    array(rows,N);
    for (std::size_t i=0;i<N;++i) out[i]=number(rows.at(i),low,high);
}
career::Positions permutation(const Json& data) {
    career::Positions places{};
    unsigned seen=0;
    array(data,places.size());
    for (std::size_t i=0;i<places.size();++i) {
        const auto n=integer(data.at(i),0,5);
        require(!(seen&(1u<<n)));
        seen|=1u<<n;
        places[i]=n;
    }
    return places;
}
std::bitset<6> driversAt(const Json& list) {
    std::bitset<6> crews;
    for (const auto& driver:list.as_array()) {
        auto id=integer(driver,0,5);
        require(!crews.test(id));
        crews.set(id);
    }
    return crews;
}
std::vector<int> driverList(const Json& list) {
    (void)driversAt(list);
    std::vector<int> result;
    for (const auto& driver:list.as_array()) result.push_back(driver.get<int>());
    return result;
}
int set(const Json& value) {
    if (value.is_null()) return -1;
    auto id=setIndex(value.as_string());
    require(id>=0);
    return id;
}
int corner(const Json& value) {
    constexpr std::array<std::string_view,4> corners{"FL","FR","RL","RR"};
    const auto name=std::ranges::find(corners,value.as_string());
    require(name!=end(corners));
    return int(name-begin(corners));
}
Repairs repairs(const Json& data) {
    Repairs jobs;
    for (const auto& item:data.as_array()) {
        auto work=std::ranges::find(workNames,item.as_string());
        require(work!=end(workNames) && !jobs[work-begin(workNames)]);
        jobs.set(work-begin(workNames));
    }
    return jobs;
}
PitStop pitStop(const Json& data,int laps) {
    PitStop stop;
    stop.lap=integer(data["lap"],0,laps-1);
    if (!data["compound"].is_null()) stop.compound=TyreCompound(integer(data["compound"],0,3));
    stop.fuel=integer(data["fuel"],0,30);
    stop.pressure=readPressure(data["setup"]);
    stop.repairs=repairs(data["repairs"]);
    stop.set=set(data["set_id"]);
    require(stop.set<0 || (stop.compound && compoundOf(stop.set)==stop.compound));
    return stop;
}

int orderedSet(const Json& data) {
    if (data.is_null()) return -1;
    array(data,2);
    const auto id=set(data.at(1));
    require(id>=0 && int(compoundOf(id))==integer(data.at(0),0,3));
    return id;
}
Jam jam(const Json& data) {
    if (data.is_null()) return {};
    Jam result;
    result.corner=corner(data["corner"]);
    result.needsBackup=data["needs_backup"].as_bool();
    result.pending=data["pending"].as_bool();
    const auto& choice=data["decision"].as_string();
    require(choice.empty() || choice=="keep" || choice=="release");
    result.decision=choice.empty() ? Jam::Decision::retry : choice=="keep" ? Jam::Decision::backup : Jam::Decision::release;
    require(!result.pending || (result.needsBackup && result.decision==Jam::Decision::retry));
    const auto skipped=number(data["skipped"],0,20);
    require((skipped>0)==(result.decision==Jam::Decision::release));
    return result;
}
Preparation preparation(const Json& data,int laps) {
    Preparation result;
    result.lap=integer(data["lap"],1,laps-1);
    result.order=set(data["set_id"]);
    if (result.order>=0) require(int(compoundOf(result.order))==integer(data["compound"],0,3));
    else require(data["compound"].is_null());
    result.wrongCar=data["wrong_car"].as_bool();
    result.reported=data["reported"].as_bool();
    const auto& moves=data["moves"].as_array();
    require(!moves.empty() && moves.size()<=64);
    for (const auto& move:moves) {
        const auto id=set(move["set_id"]);
        const auto& phase=move["phase"].as_string();
        const auto& wrong=move["wrong"].as_string();
        const auto from=number(move["start"],0,86400),until=number(move["end"],from+1e-9,86400);
        require(id>=0 && int(compoundOf(id))==integer(move["compound"],0,3) &&
                (phase=="fetch" || phase=="return") && (wrong.empty() || wrong=="Wrong tyres"));
        result.moves.push_back({id,phase=="return",!wrong.empty(),from,until,number(move["progress"],0,1)});
    }
    return result;
}
PitVisit pitVisit(const Json& data,int laps,double elapsed) {
    PitVisit visit;
    const auto black=data["black_flag"].as_bool();
    visit.stop=pitStop(data["stop"],laps+black);
    require(visit.stop.lap>0);
    visit.arrived=number(data["arrived"],0,elapsed);
    visit.wait=number(data["wait"],0,300);
    visit.service=number(data["service"],0,300);
    visit.added=number(data["added"],0,30);
    visit.wear=number(data["wear"],0,1);
    visit.oldFuel=number(data["old_fuel"],0,30);
    visit.repairs=number(data["repair_seconds"],0,300);
    visit.tyreWait=number(data["tyre_wait"],0,22);
    visit.fitted=data["fitted"].as_bool();
    visit.wrongCar=data["wrong_car"].as_bool();
    visit.intended=orderedSet(data["intended_tyres"]);
    visit.jam=jam(data["jam"]);
    const auto& phase=data["phase"].as_string();
    constexpr std::array<std::string_view,5> phases{"in","queue","service","out","merge"};
    const auto value=std::ranges::find(phases,phase);
    require(value!=end(phases));
    visit.phase=PitVisit::Phase(value-begin(phases));
    visit.progress=number(data["progress"],0,1);
    visit.remaining=number(data["remaining"],0,300);
    require((!visit.jam.pending || visit.phase==PitVisit::Phase::service) &&
            (!visit.wrongCar || (!visit.stop.compound && !visit.added)));
    if (black)
        require(!visit.service && !visit.added && !visit.fitted && !visit.repairs && !visit.stop.compound &&
                !visit.stop.fuel && visit.stop.repairs.none() && visit.stop.set<0 &&
                (visit.phase==PitVisit::Phase::approach || visit.phase==PitVisit::Phase::queue));
    else require(visit.service>0);
    return visit;
}
PitReceipt pitReceipt(const Json& data,int laps) {
    PitStop stop;
    stop.lap=integer(data["lap"],1,laps-1);
    stop.set=set(data["set_id"]);
    if (!data["compound"].is_null()) stop.compound=TyreCompound(integer(data["compound"],0,3));
    require((stop.set<0 && !stop.compound) ||
            (stop.set>=0 && stop.compound && compoundOf(stop.set)==stop.compound));
    stop.repairs=repairs(data["repairs"]);
    const auto fault=jam(data["jam"]);
    require(!fault.pending);
    return {stop,number(data["added"],0,30),number(data["wait"],0,300),number(data["loss"],0,1000),
        number(data["fuel"],0,30),number(data["wear"],0,1),number(data["repair_seconds"],0,300),
        number(data["tyre_wait"],0,22),data["wrong_car"].as_bool(),orderedSet(data["intended_tyres"]),fault};
}

RunReport gridReport(const Json& raw,unsigned seed) {
    RunReport report{Run::qualifying};
    report.finished=true;
    for (const auto key:{"times","status","reasons"}) array(raw[key],6);
    for (int i=0;i<6;++i) {
        auto& timing=report.timing[i];
        const auto& status=raw["status"].at(i).as_string();
        require(status=="DONE" || status=="STOP");
        timing.state=status=="DONE" ? ClockState::done : ClockState::stop;
        timing.reason=raw["reasons"].at(i).as_string();
        require(timing.reason.size()<=256);
        const auto& laps=raw["times"].at(i).as_array();
        require(laps.size()<=3);
        for (const auto& lap:laps) {
            auto reading=time(lap,86400);
            require(!reading || *reading>0);
            timing.laps.push_back(reading);
            if (reading && (!timing.best || *reading<*timing.best)) timing.best=reading;
        }
    }
    report.order=timingOrder(report.timing,seed);
    report.grid=report.order;
    return report;
}

void restoreHealth(Health& health,const Json& raw,int laps) {
    for (std::size_t id=0;id<Health::components;++id) {
        const auto key=workNames[id];
        health.damage[id]=number(raw["damage"][key],0,1);
        health.warning[id]=integer(raw["warned"][key],0,3);
        health.latent[id]=number(raw["latent"].value(key,Json(0)),0,1);
        health.cause[id]=raw["cause"].value(key,"");
        require(health.cause[id].size()<=128);
    }
    health.puncture=-1;
    const auto& puncture=raw["puncture"];
    if (!puncture.is_null()) health.puncture=corner(puncture);
    health.lastGear=integer(raw["last_shift"],-1,6);
    health.flatDistance=number(raw["flat_distance"],0,1e6);
    health.lastImpact=number(raw["last_impact"],-100,86400);
    health.lastOil=number(raw["last_spill"],-100,86400);
    health.pace=number(raw["pace_factor"],0,2);
    health.repairs.clear();
    for (const auto& row:raw["repairs"].as_array()) {
        array(row,2);
        health.repairs.emplace_back(integer(row.at(0),0,laps),repairs(row.at(1)));
    }
    if (const auto& fault=raw["fault"];!fault.is_null()) {
        const auto component=std::ranges::find(workNames,fault["part"].as_string());
        constexpr std::array<std::string_view,3> sources{"Batch","Design","Part"};
        const auto origin=std::ranges::find(sources,fault["origin"].as_string());
        require(component!=end(workNames) && origin!=end(sources));
        health.fault=ComponentFault{Work(component-begin(workNames)),ComponentFault::Origin(origin-begin(sources)),
            number(fault["threshold"],0,1e6),number(fault["stress"],0,1e6),fault["diagnosed"].as_bool()};
    } else health.fault.reset();
    for (const auto& lap:raw["legacy_wing_laps"].as_array()) {
        Repairs wings;
        wings.set(unsigned(Work::frontWing));
        wings.set(unsigned(Work::rearWing));
        health.repairs.emplace_back(integer(lap,1,laps),wings);
    }
}

PowertrainFault powerFault(std::string_view name) {
    if (name.empty()) return PowertrainFault::none;
    for (int i=1;i<=int(PowertrainFault::brakePressure);++i)
        if (faultName(PowertrainFault(i))==name) return PowertrainFault(i);
    throw std::runtime_error("The original powertrain failure is unavailable.");
}
LaunchPlan launchPlan(const Json& raw) {
    require(raw.is_object() && raw.size()==3);
    const LaunchPlan plan{integer(raw["style"],0,2),integer(raw["rpm"],3000,8500),integer(raw["bite"],30,70)};
    require(plan.rpm%250==0 && plan.bite%5==0,"The original race has invalid launch settings.");
    return plan;
}

void restorePower(Vehicle& vehicle,const Json& race,std::size_t i) {
    auto& engine=vehicle.engine;
    auto& state=engine.state;
    auto tune=engine.setup();
    const auto& cl=race["clutches"].at(i);
    const auto& oil=race["lubrication"].at(i);
    const auto& therm=race["thermal"].at(i);
    const auto& stint=race["stints"].at(i);
    const auto& body=race["cars"].at(i);
    const auto* pool=race.find("engine_pool");
    EngineUnitState engineUnit;
    if (pool) {
        const auto& units=pool->at("units").at(i);
        array(units,3);
        engineUnit=factory::detail::readUnit(units.at(integer(pool->at("fitted").at(i),0,2)));
    } else {
        // Historical and junior heats run an unnumbered engine, with wear and
        // ignition recorded on the car instead of in the GP1 engine register.
        auto unit=factory::detail::engineTelemetry(engine.captureEngine());
        unit["internals"]=race["internals"].at(i)["state"];
        unit["bearings"]=oil["bearing_wear"];
        unit["pump"]=oil["pump_wear"];
        if (const auto* ignition=race.find("ignition")) unit["ignition"]=ignition->at(i);
        engineUnit=factory::detail::readUnit(unit);
    }
    require(!engineUnit.cylinders || engineUnit.cylinders==engine.spec.engine.cylinders,
            "The saved engine and its installed ignition are incompatible.");
    engine.installEngine(engineUnit,false);
    tune=engine.setup();
    if (pool) tune.engineMode=integer(pool->at("modes").at(i),0,3);
    if (const auto* trims=pool ? pool->find("trims") : nullptr) {
        const auto& pair=trims->at(i);
        array(pair,2);
        tune.mixtureTrim=integer(pair.at(0),-2,2);
        tune.ignitionTrim=integer(pair.at(1),-2,2);
    }
    tune.fuelMap=integer(stint["mixture"],0,2);
    tune.oilSave=oil["save"].as_bool();
    if (!tune.gearbox) tune.gearbox=GearSetup::factory(engine.gearCount());
    tune.gearbox->mode=integer(cl["mode"],0,2);
    tune.gearbox->bite=integer(cl["bite"],30,70);
    tune.cooling={integer(therm["setup"]["radiator"],0,2),integer(therm["setup"]["opening"],60,100),
                  integer(therm["setup"]["oil"],0,2)};
    tune.oil={integer(oil["setup"]["grade"],0,2),integer(oil["setup"]["capacity"],5,30),
              integer(oil["setup"]["pump"],0,2),integer(oil["setup"]["scavenge"],0,2)};
    if (const auto* delivery=race.find("delivery")) {
        const auto& p=delivery->at(i);
        tune.pumpMode=integer(p["mode"],0,2);
        tune.tank=integer(p["tank"],0,2);
    }
    if (const auto* electrical=race.find("electrical")) {
        const auto& p=electrical->at(i);
        tune.electricalMode=integer(p["mode"],0,2);
        tune.batterySize=integer(p["size"],0,2);
    }
    if (const auto* hydraulic=race.find("hydraulics")) tune.hydraulicMode=integer(hydraulic->at(i)["mode"],0,2);
    engine.configure(tune);
    state.gear=integer(body["gear"],-1,engine.gearCount());
    state.rpm=number(body["rpm"],0,30000);
    state.shift=number(body["_shift_time"],0,60);
    state.fuel=number(stint["fuel"],0,30);
    state.fuelDuty=number(stint["_duty"],0,20);
    state.diffScrub=number(race["diff_scrub"].at(i),0,60);
    if (const auto* gears=race.find("gear_wear")) state.gearWear=number(gears->at(i),0,1);
    state.throttle=number(cl["throttle"],0,1);
    auto& clutch=state.clutch;
    constexpr Gauge<ClutchState> clutchFractions[]{{"wear",&ClutchState::wear},{"shaft",&ClutchState::shaft},
        {"differential",&ClutchState::differential},{"slip",&ClutchState::slip},{"engagement",&ClutchState::engagement},
        {"throttle",&ClutchState::throttle}};
    constexpr Gauge<ClutchState> clutchTimers[]{{"event_time",&ClutchState::eventTime},{"restart",&ClutchState::restart},
        {"bog",&ClutchState::bog},{"grind",&ClutchState::grind},{"sync",&ClutchState::sync}};
    gauges(clutch,cl,clutchFractions,0,1);
    gauges(clutch,cl,clutchTimers,0,86400);
    clutch.seed=cl["seed"].get<unsigned>();
    clutch.misses=cl["misses"].get<unsigned>();
    clutch.lost=integer(cl["lost"],0,engine.gearCount());
    clutch.retry=integer(cl["retry"],-1,engine.gearCount());
    clutch.ambient=number(cl["ambient"],-30,80);
    clutch.temperature=number(cl["temperature"],0,1500);
    clutch.active=cl["active"].as_bool();
    clutch.stalled=cl["stalled"].as_bool();
    const auto event=cl["event"].as_string();
    constexpr std::array<std::string_view,6> clutchEvents{"","STALLED","RESTARTED","FALSE NEUTRAL","GRINDING","CLUTCH HOT"};
    const auto found=std::ranges::find(clutchEvents,event);
    clutch.failure=powerFault(cl["failure"].as_string());
    if (found!=end(clutchEvents)) clutch.event=ClutchEvent(found-begin(clutchEvents));
    else if (clutch.failure!=PowertrainFault::none) clutch.event=ClutchEvent::failure;
    else if (clutch.lost && event=="GEAR "+std::to_string(clutch.lost)+" LOST") clutch.event=ClutchEvent::lostGear;
    else throw std::runtime_error("This original race uses an unsupported clutch event.");
    constexpr Gauge<CoolingState> cooling[]{{"coolant",&CoolingState::coolant},{"oil",&CoolingState::oil},
        {"airflow",&CoolingState::airflow},{"wake",&CoolingState::wake},{"damage",&CoolingState::damage},
        {"blockage",&CoolingState::blockage},{"level",&CoolingState::level},{"exposure",&CoolingState::exposure}};
    gauges(state.cooling,therm,cooling,0,1500);
    state.cooling.warning=therm["warning"].as_bool();
    state.cooling.protectedMode=therm["protected"].as_bool();
    state.cooling.failure=powerFault(therm["failure"].as_string());
    constexpr Gauge<OilState> oilFields[]{{"litres",&OilState::litres},{"pressure",&OilState::pressure},
        {"required",&OilState::required},{"cold",&OilState::cold},{"starvation",&OilState::starvation},
        {"bearing_wear",&OilState::bearingWear},{"pump_wear",&OilState::pumpWear},{"surge",&OilState::surge},
        {"leak",&OilState::leak}};
    require(oil["year"].get<int>()==engine.spec.year);
    gauges(state.oil,oil,oilFields,0,60);
    state.oil.warning=oil["warning"].as_bool();
    state.oil.protectedMode=oil["protected"].as_bool();
    state.oil.failure=powerFault(oil["failure"].as_string());
    for (auto failure:{clutch.failure,state.cooling.failure,state.oil.failure})
        if (state.failure==PowertrainFault::none) state.failure=failure;
    const auto& launch=race["launch"]["rows"].at(i);
    state.launch.armed=race["launch"]["armed"].as_bool();
    state.launch.plan=launchPlan(launch["plan"]);
    state.launch.reaction=number(launch["reaction"],-.125,.6);
    state.launch.grip=number(launch["grip"],0,3);
    state.launch.nerves=number(launch["nerves"],0,1);
    state.launch.spin=number(launch["spin"],0,3);
    state.launch.time100=time(launch["time100"],60).value_or(0.);
    state.launch.jump=launch["jump"].as_bool();
    require(state.launch.reaction>=0 || state.launch.plan.style==2);
    require(!state.launch.jump || state.launch.reaction<0);
    state.launch.stalled=launch["stalled"].as_bool();
    state.launch.bogged=launch["bogged"].as_bool();
    state.thermalTime=integer(race["drivers"].at(i)["ticks"],0,86400*120)%12*tickSeconds;
}

void restoreMovingEquipment(Vehicle& vehicle,const Json& race,std::size_t i) {
    auto& state=vehicle.engine.state;
    if (const auto* records=race.find("delivery")) {
        const auto& row=records->at(i);
        auto& pump=state.delivery;
        constexpr Gauge<DeliveryState> fractions[]{{"wear",&DeliveryState::wear},{"reserve_wear",&DeliveryState::reserveWear},
            {"pickup",&DeliveryState::pickup},{"collector",&DeliveryState::collector},{"cavitation",&DeliveryState::cavitation},
            {"starvation",&DeliveryState::starvation},{"peak",&DeliveryState::peak}};
        constexpr Gauge<DeliveryState> readings[]{{"side",&DeliveryState::side},{"fore",&DeliveryState::fore},
            {"lateral_speed",&DeliveryState::lateralSpeed},{"fore_speed",&DeliveryState::foreSpeed}};
        gauges(pump,row,fractions,0,1);
        gauges(pump,row,readings,-20,20);
        pump.pressure=number(row["pressure"],0,20);
        pump.target=number(row["target"],0,20);
        pump.temperature=number(row["temperature"],-40,200);
        pump.delay=number(row["delay"],0,60);
        pump.quiet=number(row["quiet"],0,3600);
        pump.tick=row["tick"].get<unsigned>();
        pump.cutMask=row["cut_mask"].get<unsigned>();
        require(pump.cutMask<(1u<<vehicle.engine.spec.engine.cylinders));
        pump.warning=integer(row["warning"],0,10);
        pump.backup=row["backup"].as_bool();
        pump.running=row["running"].as_bool();
    }
    if (const auto* records=race.find("electrical")) {
        const auto& row=records->at(i);
        auto& charge=state.electrical;
        constexpr Gauge<ElectricalState> fractions[]{{"health",&ElectricalState::health},{"wear",&ElectricalState::wear},
            {"belt",&ElectricalState::belt},{"regulator",&ElectricalState::regulator},{"wiring",&ElectricalState::wiring},
            {"charge",&ElectricalState::charge},{"slip",&ElectricalState::slip}};
        gauges(charge,row,fractions,0,1);
        charge.temperature=number(row["temperature"],-50,200);
        charge.alternatorTemp=number(row["alternator_temp"],-50,500);
        charge.voltage=number(row["voltage"],0,32);
        charge.output=number(row["output"],0,500);
        charge.load=number(row["load"],0,500);
        charge.rpm=number(row["rpm"],0,30000);
        charge.blackout=number(row["blackout"],0,3600);
        charge.quiet=number(row["quiet"],0,3600);
        charge.cranking=row["cranking"].as_bool();
        charge.tick=row["tick"].get<unsigned>();
        // The old warning caption is preserved in the source record. These
        // derived warnings are sampled again with the imported voltage.
    }
    if (const auto* records=race.find("hydraulics")) {
        const auto& row=records->at(i);
        auto& hydraulics=state.hydraulics;
        constexpr Gauge<HydraulicState> fractions[]{{"fluid",&HydraulicState::fluid},{"leak",&HydraulicState::leak},
            {"wear",&HydraulicState::wear},{"accumulator",&HydraulicState::accumulator},
            {"contamination",&HydraulicState::contamination},{"reserve",&HydraulicState::reserve},
            {"clutch_factor",&HydraulicState::clutchFactor}};
        constexpr Gauge<HydraulicState> readings[]{{"pressure",&HydraulicState::pressure},{"flow",&HydraulicState::flow},
            {"relief",&HydraulicState::relief},{"actuation",&HydraulicState::actuation},{"rpm",&HydraulicState::rpm},
            {"rate",&HydraulicState::rate},{"pedal",&HydraulicState::pedal},{"lost",&HydraulicState::lost},
            {"quiet",&HydraulicState::quiet}};
        gauges(hydraulics,row,fractions,0,1);
        gauges(hydraulics,row,readings,-1e6,1e6);
        hydraulics.temperature=number(row["temperature"],-100,1000);
        hydraulics.tick=row["tick"].get<unsigned>();
        numbers(hydraulics.brakeFluid,row["brake_fluid"],0,1);
        numbers(hydraulics.brakeLeak,row["brake_leak"],0,1);
        numbers(hydraulics.brakePressure,row["brake_pressure"],0,1000);
        numbers(hydraulics.brakeRate,row["brake_rate"],-1000,1000);
        numbers(hydraulics.brakeFactor,row["brake_factor"],0,1);
        const auto& warning=row["warning"].as_string();
        constexpr std::array<std::string_view,15> names{"","Front brake leak","Rear brake leak","Front pressure",
            "Rear pressure","Low fluid","Hot fluid","Pump failure","Low pressure","Hydraulic failure","Supply leak",
            "Clutch leak","Pump wear","Accumulator wear","Dirty fluid"};
        const auto found=std::ranges::find(names,warning);
        if (found!=end(names)) hydraulics.warning=HydraulicWarning(found-begin(names));
        else require(warning=="Brake circuit failure");
    }
    if (const auto* records=race.find("racks")) {
        const auto& row=records->at(i);
        auto& rack=vehicle.rack;
        const RackSetup setup{row["year"].get<int>(),row["index"].get<int>(),row["mode"].get<int>(),
            number(row["wear"],0,1),number(row["servo"],0,1),number(row["bent"],-1,1)};
        setup.validate();
        static_cast<RackSetup&>(rack)=setup;
        constexpr Gauge<Steering> gaugesNow[]{{"wheel",&Steering::rim},{"left",&Steering::left},{"right",&Steering::right},
            {"travel",&Steering::travel},{"velocity",&Steering::velocity},{"effort",&Steering::effort},
            {"assist",&Steering::assist},{"pressure",&Steering::pressure},{"flow",&Steering::flow},{"volume",&Steering::volume},
            {"fatigue",&Steering::fatigue},{"kick",&Steering::kick}};
        gauges(rack,row,gaugesNow,-1e4,1e4);
        rack.demand=number(race["cars"].at(i)["_steer_input"],-1,1);
        rack.ticks=row["tick"].get<unsigned>();
    }
}

void restoreWheels(Vehicle& vehicle,const Json& race,std::size_t i,const StoredSet& set) {
    const auto& stint=race["stints"].at(i);
    const auto& brake=race["brakes"].at(i);
    const auto& body=race["cars"].at(i);
    auto tyres=vehicle.wheels.setup.tyres;
    auto& wheels=vehicle.wheels.state;
    tyres.coldPressure=set.pressure;
    tyres.compound=TyreCompound(integer(stint["compound"],0,3));
    tyres.mode=TyreMode::stint;
    vehicle.wheels.fitTyres(tyres);
    wheels.tyres=set.tyres;
    wheels.tyreAge=set.age;
    wheels.tyreDistance=set.km*1000;
    wheels.heatCycles=set.cycles;
    wheels.heated=set.heated;
    wheels.wheelSpin=number(body["wheel_spin"],-1e6,1e6);
    wheels.spin=number(body["_spin"],-50,50);
    wheels.slip=number(body["slip"],-50,50);
    wheels.pitch=number(body["pitch"],-1,1);
    wheels.roll=number(body["roll"],-1,1);
    wheels.longitudinalG=number(body["_long_g"],-50,50);
    wheels.lateralG=number(body["_lat_g"],-50,50);
    wheels.tyreStress=number(stint["_stress"],0,100);
    wheels.tyrePace=integer(stint["_pace"],0,2);
    wheels.tyreTicks=stint["_ticks"].get<unsigned>();
    wheels.aquaplaning=stint["aquaplaning"].as_bool();
    wheels.needsWaterSample=false;
    numbers(wheels.film,stint["film"],0,1);
    numbers(wheels.roughness,stint["roughness"],0,10);
    for (const auto key:{"temperature","rim","disc_wear","pad_wear","crack"}) array(brake[key],4);
    array(stint["lift"],4);
    for (int k=0;k<4;++k) {
        auto& b=wheels.brakes[k];
        b.temperature=number(brake["temperature"].at(k),0,3000);
        b.rim=number(brake["rim"].at(k),0,1000);
        b.discWear=number(brake["disc_wear"].at(k),0,1);
        b.padWear=number(brake["pad_wear"].at(k),0,1);
        b.crack=number(brake["crack"].at(k),0,1);
        wheels.tyres[k].lift=number(stint["lift"].at(k),0,.16);
    }
    const Json* platform=nullptr;
    if (const auto* savedFlex=race.find("flex");savedFlex && !savedFlex->at(i).is_null()) {
        require(vehicle.flex.has_value(),"Original chassis motion does not match the fitted native monocoque.");
        auto& flex=*vehicle.flex;
        const auto& raw=savedFlex->at(i);
        const auto& motion=raw["state"];
        flex.angle=number(motion["angle"],-.087266463,.087266463);
        flex.velocity=number(motion["velocity"],-9,9);
        flex.fore=number(motion["fore"],-12,12);
        flex.side=number(motion["side"],-12,12);
        flex.torque=number(motion["torque"],-16000,16000);
        flex.peak=number(motion["peak"],std::abs(flex.twist())-1e-9,5.000000001);
        flex.fatigue=number(motion["fatigue"],0,1000);
        flex.shock=number(motion["shock"],0,1000);
        flex.maxima={number(motion["front"],0,10),number(motion["centre"],0,10),number(motion["rear"],0,10)};
        if (!raw["platform"].is_null()) platform=&raw["platform"];
    }
    if (const auto* running=race.find("suspension");running && !running->at(i).is_null()) {
        require(!platform);
        platform=&running->at(i);
    }
    if (platform) {
        const auto& m=array((*platform)["motion"],6);
        auto& suspension=wheels.suspension;
        suspension.front=number(m[0],-1,1);
        suspension.rear=number(m[1],-1,1);
        suspension.roll=number(m[2],-1,1);
        suspension.frontSpeed=number(m[3],-30,30);
        suspension.rearSpeed=number(m[4],-30,30);
        suspension.rollSpeed=number(m[5],-30,30);
        suspension.settle=number((*platform)["settle"],0,1);
        numbers(suspension.bump,(*platform)["bumps"],-1,1);
    }
}

drivers::Tactic tactic(std::string_view name) {
    constexpr std::array<std::string_view,4> names{"race","hold","yield","defend"};
    const auto pos=std::ranges::find(names,name);
    require(pos!=end(names));
    return drivers::Tactic(pos-begin(names));
}

CircuitPoint point(const Json& row,std::string_view x="x",std::string_view y="y") {
    return {number(row[x],-1e6,1e6),number(row[y],-1e6,1e6)};
}
std::vector<rescue::Casualty> casualties(const Json& incident,double elapsed) {
    const auto* entries=incident.find("npc_hits");
    if (!entries) return {};
    const auto& rows=entries->as_array();
    require(rows.size()<=96,"Too many original marshal or crew injuries.");
    std::vector<rescue::Casualty> result;
    for (const auto& row:rows) {
        for (const auto& [field,_]:row.as_object())
            require(field=="key" || field=="outfit" || field=="cause" || field=="elapsed" ||
                    field=="heading" || field=="knock" || field=="path" || field=="exposed" ||
                    field=="treatment" || field=="medical_started" || field=="medical_recall");
        rescue::Casualty c;
        c.key=row["key"].as_string();
        require(!c.key.empty() && c.key.size()<160 && std::ranges::find(result,c.key,&rescue::Casualty::key)==result.end(),
                "Invalid or duplicate original marshal or crew injury.");
        c.outfit=integer(row["outfit"],0,1);
        const auto& cause=row["cause"].as_string();
        require(cause=="car" || cause=="wheel");
        c.wheel=cause=="wheel";
        c.exposed=row["exposed"].as_bool();
        c.treatment=row.value("treatment",false);
        c.struck=number(row["elapsed"],0,elapsed);
        c.heading=number(row["heading"],-1e6,1e6);
        const auto& knock=array(row["knock"],2);
        c.knock={number(knock[0],-1,1),number(knock[1],-1,1)};
        c.started=time(row.value("medical_started",Json{}),elapsed).value_or(-1);
        c.recall=time(row.value("medical_recall",Json{}),elapsed).value_or(-1);
        const auto& route=row["path"].as_array();
        require(!route.empty() && route.size()<=130);
        for (const auto& coordinate:route) {
            const auto& p=array(coordinate,3);
            c.path.push_back({{number(p[0],-1e6,1e6),number(p[1],-1e6,1e6)},number(p[2],-1e4,1e4)});
        }
        c.measure();
        require(c.retreatDistance<500 && elapsed<c.end() && (c.started<0 || (c.treatment && c.started>=c.struck)) &&
                (c.recall<0 || (c.started>=0 && c.recall>=c.started && c.recall<c.lift())),
                "Inconsistent original marshal or crew treatment clock.");
        result.push_back(std::move(c));
    }
    return result;
}
WheelLoss wheelLoss(const Json& data,double elapsed) {
    WheelLoss result;
    result.corner=corner(data["corner"]);
    result.elapsed=number(data["elapsed"],0,elapsed);
    result.origin=point(data);
    result.velocity=point(data,"vx","vy");
    result.z=number(data["z"],-10000,10000);
    result.lift=number(data["lift"],0,6);
    result.heading=number(data["heading"],-16,16);
    result.spin=number(data["spin"],-1000,1000);
    result.wet=data["wet"].as_bool();
    if (const auto* redirect=data.find("redirected");redirect && !redirect->is_null())
        result.redirected=number(*redirect,result.elapsed,elapsed);
    result.rise=number(data.value("rise",Json(0)),0,result.redirected>=0 ? 3.3 : 0);
    result.awaiting=data.value("awaiting_pickup",false);
    if (const auto* collected=data.find("collected");collected && !collected->is_null()) {
        require(!result.awaiting);
        result.collected=number(*collected,std::max(result.elapsed,result.redirected),elapsed);
    }
    return result;
}
rescue::Call rescueCall(const Json& row,const std::bitset<6>& retired,double elapsed,int stations) {
    rescue::Call call;
    call.driver=integer(row["driver"],0,5);
    call.post=integer(row["post"],0,stations-1);
    call.station=integer(row["station"],0,stations-1);
    const auto index=std::ranges::find_if(rescue::firePosts,[&](int post){return std::abs(post)==call.post;});
    require(index!=end(rescue::firePosts),"Original rescue post does not match the circuit.");
    call.side=*index<0 ? -1 : 1;
    call.point=point(row);
    call.started=number(row["started"],0,elapsed);
    call.retired=row["retired"].as_bool();
    call.fire=row["fire"].as_bool();
    call.recall=time(row["recall"],elapsed).value_or(-1);
    require((!call.retired || (retired[call.driver] && call.recall<0)) && (!call.fire || call.retired) &&
            (call.recall<0 || call.recall>=call.started));
    return call;
}
void recoveryJobs(rescue::Dispatch& dispatch,const Json& source,const Circuit& circuit,
                  const std::bitset<6>& retired,double elapsed) {
    require(circuit.adelaide,"Original rescue crews require Adelaide's mapped access routes.");
    const int stations=int(circuit.baseRoute().size());
    for (const auto& row:source["calls"].as_array()) {
        const auto call=rescueCall(row,retired,elapsed,stations);
        require(dispatch.calls.emplace(call.post,call).second);
    }
    std::bitset<6> assigned;
    for (const auto& row:source["medical"].as_array()) {
        const auto call=rescueCall(row["call"],retired,elapsed,stations);
        const auto site=integer(row["site"],0,stations-1);
        require(call.retired && !assigned[call.driver] &&
                std::ranges::find(rescue::medicalPosts,site*call.side)!=end(rescue::medicalPosts));
        const auto start=number(row["started"],call.started,elapsed+2048);
        rescue::Medical job{call,site,start};
        require(job.end()>elapsed);
        assigned.set(call.driver);
        dispatch.medical.push_back(job);
    }
    for (const auto& row:source["recoveries"].as_array()) {
        const auto driver=integer(row["driver"],0,5);
        const auto station=integer(row["station"],0,stations-1);
        const auto crane=integer(row["crane"],0,stations-1);
        const auto side=integer(row["side"],-1,1);
        require(retired[driver] && !assigned[driver] && side &&
                std::ranges::any_of(rescue::cranes,[&](auto c){return c.station==crane && c.side==side;}));
        const auto started=number(row["started"],0,elapsed);
        const auto depart=number(row["depart"],started,elapsed+2048);
        const rescue::Call call{static_cast<std::size_t>(driver),station,station,side,point(row),started,true,false};
        const rescue::Recovery job{call,crane,started,depart,row.value("medical",false),row.value("direct",false),
            row.value("push",false)};
        require(job.end()>elapsed && (!job.push || (job.route()!=0 && std::abs(job.route())<=32)));
        assigned.set(driver);
        dispatch.recoveries.push_back(job);
    }
}
void restoreHazards(Live& live,const Json& raw,double elapsed) {
    const auto& hazards=raw["hazards"].as_array();
    const auto& incident=raw["incident_state"];
    require(hazards.size()<=32);
    const auto& details=array(incident["hazard_details"],hazards.size());
    const auto* flights=incident.find("hazard_flights");
    if (flights) array(*flights,hazards.size());
    for (std::size_t i=0;i<hazards.size();++i) {
        const auto& row=hazards[i];
        const auto& kind=row["kind"].as_string();
        const auto& detail=details[i].as_string();
        require(kind=="oil" || kind=="debris");
        auto part=kind=="oil" ? Part::oil : Part::shard;
        if (!detail.empty()) {
            const auto match=std::ranges::find(partNames,detail);
            require(match!=end(partNames));
            part=Part(match-begin(partNames));
        }
        const auto location=point(row);
        const auto dropped=number(row["dropped"],0,elapsed);
        const auto expires=number(row["expires"],dropped,elapsed+360);
        const auto driver=static_cast<std::size_t>(integer(row["source"],0,5));
        Hazard hazard{part,location,number(row["radius"],0,10),expires,driver,dropped};
        require((kind=="oil")==hazard.liquid());
        if (flights && !flights->at(i).is_null()) {
            const auto& source=flights->at(i);
            require(!hazard.liquid());
            Flight flight{point(source),point(source,"vx","vy"),number(source["z"],-10000,10000),
                number(source["rise"],0,1),number(source["lift"],0,5),number(source["heading"],-16,16),
                number(source["spin"],-12,12),number(source["skid"],1e-9,2),number(source["travel"],0,20)};
            require(flight.velocity.length()<=21.001 && (flight.position(flight.landing()+flight.skid)-location).length()<=1e-6);
            hazard.flight=flight;
        }
        live.hazards.add(std::move(hazard));
    }
}
void clearances(Live& live,const Json& rows,const Circuit& circuit,double elapsed) {
    require(rows.as_array().size()<=32);
    for (const auto& row:rows.as_array()) {
        rescue::Clearance job;
        job.source=integer(row["source"],0,5);
        job.started=number(row["started"],0,elapsed);
        job.recall=time(row["recall"],elapsed).value_or(-1);
        require(job.recall<0 || job.recall>=job.started);
        const auto dropped=number(row["dropped"],0,job.started);
        const auto start=point(row);
        const auto& kind=row["kind"].as_string();
        require(kind=="oil" || kind=="debris");
        job.originalKey="cleanup:"+kind+":"+std::to_string(job.source)+":"+detail::floatText(dropped)+":"+
            detail::floatText(start.x)+":"+detail::floatText(start.y)+":"+detail::floatText(job.started);
        const auto& staging=row["staging"].as_array();
        if (staging.empty()) {
            require(circuit.adelaide);
            const auto station=rescue::station(circuit,start);
            const auto side=(start-circuit.baseRoute()[station]).dot(rescue::normal(circuit,station))<0 ? -1 : 1;
            const auto verge=rescue::verge(circuit,side,station);
            job.staging={verge,circuit.heightAt(verge.x,verge.y)};
        } else {
            require(staging.size()==3 && !circuit.adelaide);
            job.staging={{number(staging[0],-1e6,1e6),number(staging[1],-1e6,1e6)},number(staging[2],-1e4,1e4)};
            require((job.staging.xy-start).length()<=16.000001);
        }
        const double arrival=job.started+(staging.empty() ? 2.5 : std::max(2.5,(job.staging.xy-start).length()/3.25));
        auto add=[&](CircuitPoint point,double reach,double pickup) {
            auto hazard=std::ranges::find_if(live.hazards.objects,[&](const Hazard& candidate) {
                return candidate.source==job.source && candidate.dropped==dropped &&
                       candidate.liquid()==(kind=="oil") && (candidate.target-point).length()<1e-6;
            });
            const auto id=hazard==live.hazards.objects.end() ? 0u : hazard->id;
            require(id || pickup<=elapsed || job.recall>=0);
            job.stops.push_back({id,point,reach,pickup});
        };
        add(start,arrival,arrival+(kind=="oil" ? 4.5 : 3.0));
        const auto& targets=row["targets"].as_array();
        require(targets.size()<=4 && (kind=="debris" || targets.empty()));
        double withdraw=(start-job.staging.xy).length()/3.25;
        double extra=0;
        for (const auto& xy:targets) {
            array(xy,2);
            const CircuitPoint target{number(xy.at(0),-1e6,1e6),number(xy.at(1),-1e6,1e6)};
            require((target-start).length()<=6.000001);
            const auto& prior=job.stops.back();
            const double reach=prior.picked+(target-prior.point).length()/2.65;
            add(target,reach,reach+1.25);
            withdraw=std::max(withdraw,(target-job.staging.xy).length()/3.25);
            extra=std::max(extra,(target-start).length());
        }
        job.withdraw=staging.empty() ? 2.5+extra/3.25 : std::max(2.5,withdraw);
        require(job.end()+.11>elapsed);
        live.dispatch.clearances.push_back(std::move(job));
    }
}
} // namespace

void detail::checkRaceIncidents(const Json& raw) {
    if (const auto* incident=raw.find("incident_state");incident && incident->contains("npc_hits"))
        (void)casualties(*incident,number(raw["race"]["elapsed"],0,86400));
}

SessionChoice detail::deskPlan(const Json& cp,int laps) {
    SessionChoice result;
    result.hour=cp.contains("start_hour")?integer(cp["start_hour"],0,23):15;
    require(result.hour==9 || result.hour==13 || result.hour==15 || result.hour==17,
            "The original weekend contains an unsupported starting time.");
    result.formation=cp.value("formation",false);
    result.strategy.delegate=false;
    if (const auto* crew=cp.find("crew")) result.strategy.crew=Mechanics::load(*crew);
    if (const auto* launches=cp.find("launch_plans")) {
        array(*launches,2);
        for (int i=0;i<2;++i) result.launch[i]=launchPlan(launches->at(i));
    }
    array(cp["strategy"],2);array(cp["mixes"],2);
    for (int i=0;i<2;++i) {
        result.strategy.mixtures[i]=integer(cp["mixes"].at(i),0,2);
        const auto& plan=cp["strategy"].at(i).as_array();
        require(!plan.empty() && plan.size()<=5,"Invalid starting strategy.");
        auto& stops=result.strategy.plans[i];
        for (const auto& row:plan) {
            const auto stop=pitStop(row,laps);
            require(stop.repairs.none() && (stops.empty() ?
                    stop.lap==0 && stop.compound && stop.fuel>0 : stops.back().lap<stop.lap),
                    "The original weekend has inconsistent stop laps, tyres or fuel.");
            stops.push_back(stop);
        }
    }
    return result;
}

RunReport detail::deskGrid(const Json& data,unsigned seed,const Allocation& stock) {
    auto report=gridReport(data,seed);
    const auto& ids=array(data["set_ids"],6);
    for (int i=0;i<6;++i) {
        const int id=set(ids[i]);
        if (id<0) continue;
        const auto& history=stock.sets[i][id].history;
        require(!history.empty() && history.back()==Run::qualifying,
                "The qualifying tyre set does not match the original weekend allocation.");
    }
    return report;
}

void Anchor::race(Weekend& w,const Json& cp) {
    const auto* heat=cp.find("heat");
    require(heat ? !cp.contains("grid") : !cp.contains("timed") && cp.contains("grid"));
    const auto& raw=(heat ? *heat : cp)["race"];
    const auto& event=raw["event"].as_array();
    const auto& spec=w.spec_;
    const auto& circuit=*w.venue_->course.physics->circuit;
    require(event.size()>=11 && event[0].get<int>()==1 &&
            event[1].as_string()==spec.path.filename().string() && event[3].get<unsigned>()==spec.seed &&
            event[4].get<int>()==spec.laps && event[10].as_string()==spec.reliability &&
            std::abs(event[2].as_number()-circuit.length)<.002,"The original race belongs to a different round or circuit.");
    const auto& route=raw["training"]["route"];
    auto policy=drivers::RoutePolicy::load(route);
    require(circuit.matchesLearningKey(policy.circuit),"The original race needs the same physical circuit.");
    for (std::size_t n=11;n<event.size();++n) {
        if (const auto* course=event[n].find("course"))
            require(circuit.matchesLearningKey(course->as_string()),"The original race requires its surveyed layout.");
        if (const auto* campaign=event[n].find("campaign")) {
            require((*campaign)["season"].get<int>()==spec.year && (*campaign)["refuelling"].as_bool()==spec.rules.refuelling,
                    "The original race uses a different sporting entry.");
            const auto& people=array((*campaign)["people"],6);
            const auto& teams=array((*campaign)["team_names"],6);
            for (int i=0;i<6;++i)
                require(people[i].get<int>()==spec.grid[i].uid && teams[i].as_string()==spec.grid[i].teamName,
                        "The original race uses a different driver lineup.");
        }
    }
    const auto formation=raw["formation"].is_null() ? -1 : integer(raw["formation"],0,86400*120);
    const auto elapsed=number(raw["race"]["elapsed"],0,86400);
    const auto ticks=raw["ticks"].get<unsigned>();
    require(ticks<=journal::tickLimit && std::abs(elapsed-ticks*tickSeconds)<1e-5,
            "Original race clocks disagree.");
    const auto countdown=integer(raw["director"]["countdown"],0,360);
    require(!countdown || !ticks);
    const auto startingGrid=permutation(event[5]);
    auto runVenue=std::make_shared<PreparedTrack>(*w.venue_);
    runVenue->policy=std::move(policy);
    runVenue->nominal=number(event[9],1,3600);
    runVenue->scale=number(event[7],.1,1.5);
    w.venue_=std::move(runVenue);
    w.result_.grid=startingGrid;
    if (!heat) {
        auto grid=gridReport(cp["grid"],spec.seed);
        require(grid.order==startingGrid,"The original starting grid disagrees with qualifying.");
        w.preceding_.push_back(grid);
        w.result_.qualified=true;
        w.stock_=Allocation::load(cp["allocation"]);
        require(std::ranges::all_of(w.stock_.fitted,[](auto set){return set==-1;}));
        w.surface_=cp["surface"];
        w.physical_.setup["factory"]["engines"]=raw["engine_pool"];
        array(cp["learned"],6);
        const int attempt=integer(cp["attempt"],0,100000);
        for (int i=0;i<6;++i) w.learned_[i]=integer(cp["learned"].at(i),0,attempt*10);
    }
    const auto sky=std::ranges::find(weatherNames,event[8].as_string());
    require(sky!=end(weatherNames));
    SessionChoice choice;
    choice.periodTiming=false;
    choice.marshalRecovery=false;
    choice.sky=Sky(sky-begin(weatherNames));
    choice.hour=integer(heat ? raw["climate"]["start"] : cp["start_hour"],0,23);
    choice.formation=formation>=0;
    if (const auto* launch=cp.find("launch_plans")) {
        array(*launch,2);
        for (int i=0;i<2;++i) choice.launch[i]=launchPlan(launch->at(i));
    }
    if (!heat && !cp.value("delegated",false)) {
        array(cp["strategy"],2);
        array(cp["mixes"],2);
        for (int i=0;i<2;++i) {
            const auto& plan=cp["strategy"].at(i).as_array();
            require(!plan.empty() && plan.size()<=5);
            for (const auto& rawStop:plan) choice.strategy.plans[i].push_back(pitStop(rawStop,spec.laps));
            choice.strategy.mixtures[i]=integer(cp["mixes"].at(i),0,2);
        }
    }
    choice.strategy.delegate=heat || raw["strategy"]["delegate"].as_bool();
    w.start(choice);
    if (choice.formation) w.prepareFormation(formation);
    auto& r=*w.race_;
    w.countdown_=countdown;
    r.ticks_=ticks;
    r.elapsed=elapsed;
    w.report_.ticks=ticks;
    if (const auto* notes=raw.find("log")) for (const auto& note:notes->as_array()) {
        const auto& item=array(note,3);
        const auto at=unsigned(std::llround(number(item[0],0,elapsed+tickSeconds)/tickSeconds));
        const auto driver=std::size_t(integer(item[1],0,5));
        const auto& text=item[2].as_string();
        require(text.size()<=4096);
        r.live_->mechanicalEvents_.push_back({std::min(at,ticks),driver,LiveEvent::Kind::warning,text});
    }
    const auto& timing=raw["race"];
    w.deadline_=number(timing["_deadline"],elapsed,86400);
    w.limit_=std::max(w.limit_,w.deadline_);
    const auto order=permutation(timing["order"]);
    w.report_.order=order;
    r.order_.assign(order.begin(),order.end());
    const auto alive=driversAt(timing["active"]);
    const auto dead=driversAt(timing["retired"]);
    require(alive.any() && (alive&dead).none());
    w.stock_=Allocation::load(raw["allocation"]);
    const auto& pits=raw["pits"];
    for (const auto key:{"visits","preparations","tyre_mismatches","history","plans"}) array(pits[key],6);
    numbers(w.lane_.free_,pits["free"],0,86400);
    r.live_->contacts=raw["director"]["contacts"].get<unsigned>();
    if (auto& authority=w.control_) {
        const auto& control=raw["control"];
        authority->notice_.minutes=integer(control["minutes"],0,1440);
        authority->notice_.cautions=integer(control["cautions"],0,1000);
        authority->notice_.stoppages=integer(control["stoppages"],0,1000);
        authority->notice_.disputes=integer(control["disputes"],0,1000);
        authority->notice_.conceded=integer(control["conceded"],0,authority->notice_.disputes);
        authority->notice_.risk=integer(control["risk"],0,100);
        authority->notice_.pending=control["pending"].as_bool();
        authority->notice_.extended=control["extended"].as_bool();
        authority->notice_.delay=integer(control["delay"],0,540);
        require(!authority->notice_.pending || (!countdown && authority->notice_.delay>0));
        authority->notice_.message=control["message"].as_string();
        authority->notice_.ballot=control["ballot"].as_string();
        require(authority->notice_.message.size()<=120 && authority->notice_.ballot.size()<=180);
        authority->notice_.objectors=driverList(control["objectors"]);
        authority->boycotts_=driverList(control["boycotts"]);
        authority->withdrawn_=driverList(control["withdrawn"]);
        for (auto i:authority->notice_.objectors) require(alive[i]);
        for (auto i:authority->boycotts_)
            require(dead[i] && raw["director"]["reasons"].at(i).as_string()=="Boycott");
        for (auto i:authority->withdrawn_)
            require(dead[i] && raw["director"]["reasons"].at(i).as_string()=="Withdrawn");
        authority->interventions_=control["interventions"];
        for (const auto& row:authority->interventions_.as_array()) require(row.as_string().size()<=200);
        authority->reports_=control["reports"];
        double previous=-1;
        for (const auto& report:authority->reports_.as_array()) {
            require(report.is_object() && report.size()==7);
            previous=number(report["when"],std::max(0.,previous),elapsed);
            const auto car=integer(report["car"],0,5);
            const auto medical=integer(report["medical"],0,5);
            require(!medical || dead[car]);
            require(!report["site"].as_string().empty() && report["site"].as_string().size()<=32);
            (void)number(report["speed"],15,250);
            (void)number(report["severity"],0,1.35);
            (void)integer(report["recovery"],0,360);
        }
        authority->incidentAt_=number(control["incident_at"],-1,elapsed);
        authority->reviewAt_=number(control["review_at"],-1,elapsed);
        authority->yellowUntil_=number(control["yellow_until"],0,elapsed+180);
        authority->regulate(r);
    }
    auto forecast=r.environment_->forecast();
    require(raw["climate"]["start"].get<int>()==choice.hour);
    r.environment_=std::make_unique<Environment>(Environment::load(w.venue_->course.physics->circuit,forecast,raw,choice.hour));
    require(r.environment_->elapsed<=elapsed+tickSeconds && raw["climate"]["elapsed"].as_number()<=elapsed+tickSeconds);
    w.mind_->before(r,w.revisions_);
    if (const auto* saved=raw.find("crews")) {
        const auto& crews=array(saved->at("state"),3);
        for (int i=0;i<3;++i) w.lane_.crew[i]=Mechanics::load(crews[i],i,true);
    } else require(heat,"The original Grand Prix has no crew register.");
    restoreHazards(*r.live_,raw,elapsed);
    if (const auto* source=raw.find("rescue")) {
        auto& dispatch=r.live_->dispatch;
        recoveryJobs(dispatch,*source,circuit,dead,elapsed);
        for (const auto key:{"moving","hits"}) {
            std::bitset<6> seen;
            for (const auto& row:(*source)[key].as_array()) {
                array(row,2);
                auto i=integer(row.at(0),0,5);
                require(!seen[i]);
                seen.set(i);
                auto& records=std::string_view(key)=="moving" ? dispatch.moved_ : dispatch.hit_;
                records[i]=number(row.at(1),0,elapsed);
            }
        }
        for (int i=0;i<6;++i) if (dead[i]) dispatch.dispatched_[i]=true;
        clearances(*r.live_,(*source)["clearances"],circuit,elapsed);
    }
    if (const auto* surface=raw.find("clearances")) clearances(*r.live_,*surface,circuit,elapsed);
    const auto& incident=raw["incident_state"];
    const auto& profiles=array(incident["cars"],6);
    r.live_->dispatch.casualties=casualties(incident,elapsed);
    if (const auto* losses=incident.find("wheels")) array(*losses,6);
    double previousCrash=-1;
    for (const auto& crash:incident["crashes"].as_array()) {
        const auto i=static_cast<std::size_t>(integer(crash["driver"],0,5));
        const auto when=number(crash["elapsed"],std::max(0.,previousCrash),elapsed);
        const auto& end=crash["end"].as_string();
        const auto& side=crash["side"].as_string();
        const auto& kind=crash["kind"].as_string();
        require((end=="front" || end=="rear" || end=="side") && (side=="left" || side=="centre" || side=="right") &&
                (kind=="car" || kind=="wall" || kind=="impact"));
        const Strike strike{number(crash["normal_speed"],15,250),number(crash["slide_speed"],0,250),
            end=="front" ? HitEnd::front : end=="rear" ? HitEnd::rear : HitEnd::side,
            side=="left" ? -1 : side=="right" ? 1 : 0,end=="rear",kind=="wall"};
        r.live_->majorImpacts.push_back({i,when,strike});
        ++r.live_->entries[i].crashes;
        r.live_->entries[i].crash=true;
        previousCrash=when;
    }
    if (w.control_) w.control_->processed_=r.live_->majorImpacts.size();
    std::size_t turboSlot=0;
    for (int i=0;i<6;++i) {
        auto& car=r.cars[i];
        auto& drive=r.drivers_[i];
        auto& pilot=r.pack()->driver(i);
        auto& vehicle=r.vehicle(i);
        auto& report=w.report_.timing[i];
        auto& health=r.live_->entries[i].health;
        auto& steward=r.live_->director.stewards[i];
        const auto& body=raw["cars"].at(i);
        const auto& commands=raw["drivers"].at(i);
        const auto& timer=raw["timers"].at(i);
        auto& line=r.timers_[i];
        const auto& stint=raw["stints"].at(i);
        car.position=int(std::ranges::find(order,i)-begin(order))+1;
        car.x=number(body["x"],-1e6,1e6);
        car.y=number(body["y"],-1e6,1e6);
        car.z=number(raw["road_heights"].at(i),-1e4,1e4);
        car.heading=number(body["heading"],-16,16);
        car.rpm=number(body["rpm"],0,30000);
        car.steer=number(body["steering"],-2,2);
        car.spin=number(body["_spin"],-50,50);
        car.slip=number(body["slip"],-50,50);
        car.pitch=number(body["pitch"],-1,1);
        car.roll=number(body["roll"],-1,1);
        car.gas=number(commands["gas"],0,1);
        car.brake=number(commands["brake"],0,1);
        car.touching=body["contact"].as_bool();
        numbers(car.pickup,raw["pickup"].at(i),0,1);
        drive.oldX=car.x;drive.oldY=car.y;
        drive.vx=number(body["vx"],-250,250);
        drive.vy=number(body["vy"],-250,250);
        drive.yaw=number(body["yaw_rate"],-100,100);
        car.speed=std::hypot(drive.vx,drive.vy);
        drive.steering=number(body["_steer_input"],-1,1);
        drive.shift=number(body["_shift_time"],0,60);
        drive.progress=number(timing["distance"].at(i),-r.length(),r.length()*(spec.laps+1));
        const auto road=r.project(car,0);
        drive.segment=road.segment;
        car.trackDistance=r.wrapDistance(road.distance);
        car.offset=(car.y-road.y)*road.dx-(car.x-road.x)*road.dy;
        line.elapsed=number(timer["elapsed"],0,elapsed+tickSeconds);
        line.active=timer["active"].as_bool();
        line.invalid=timer["invalid"].as_bool();
        line.last=time(timer["last"],elapsed);
        line.best=time(timer["best"],elapsed);
        line.laps=integer(timer["laps"],0,spec.laps);
        line.nextGate=integer(timer["next_gate"],0,int(circuit.gates.size())-1);
        line.message=timer["message"].as_string();
        drive.timed=line.active;
        drive.lapValid=!line.invalid;
        car.lapTime=line.elapsed;
        car.last=line.last.value_or(0);
        car.best=line.best.value_or(0);
        const auto finish=time(timing["finish"].at(i),elapsed);
        require(unsigned(alive[i])+unsigned(dead[i])+unsigned(bool(finish))==1);
        car.finished=finish.has_value();
        car.retired=dead[i];
        car.lap=int(line.laps)+!car.finished;
        drive.finishTime=finish.value_or(0);
        w.completed_[i]=line.laps;
        w.gate_[i]=line.nextGate;
        w.lane_.completed_[i]=int(line.laps);
        w.lane_.before_[i]=drive.progress;
        w.lastGate_[i]=number(raw["director"]["last_progress"].at(i),0,elapsed+tickSeconds);
        report.state=car.finished ? ClockState::done : car.retired ? ClockState::stop : ClockState::fly;
        report.reason=raw["director"]["reasons"].at(i).as_string();
        r.live_->entries[i].reason=report.reason;
        if (const auto* officials=raw.find("officiating")) {
            const auto& offence=array(officials->at(i),3);
            steward.strikes=integer(offence[0],0,3);
            steward.wrongWay=number(offence[1],0,45);
            steward.reported=offence[2].as_bool();
            require(steward.reported==(steward.wrongWay>=15) && (!steward.reported || steward.strikes>0));
        }
        report.released=0;
        report.lastLine=std::max(0.,elapsed-line.elapsed);
        report.best=line.best;
        const auto& sectors=array(timing["sectors"].at(i),3);
        const auto& latest=array(timing["_last_sectors"].at(i),3);
        for (int k=0;k<3;++k) {
            report.sectors[k]=time(sectors[k],elapsed);
            report.bestSectors[k]=time(latest[k],elapsed);
        }
        double previous=-1;
        const auto& stamps=timing["_stamps"].at(i).as_array();
        std::vector<std::optional<double>> crossings(line.laps+1);
        std::size_t last=0;
        for (const auto& pair:stamps) {
            array(pair,2);
            const auto gate=pair.at(0).get<std::size_t>();
            const auto stamp=number(pair.at(1),0,elapsed);
            require(gate>=last && stamp>=previous && gate<(line.laps+1)*circuit.gates.size());
            last=gate+1;
            previous=stamp;
            if (!(gate%circuit.gates.size())) crossings[gate/circuit.gates.size()]=stamp;
        }
        for (unsigned lap=1;lap<=line.laps;++lap) {
            auto a=crossings[lap-1],b=crossings[lap];
            report.laps.push_back(a && b ? std::optional<double>(*b-*a) : std::nullopt);
        }
        line.validLaps_.resize(line.laps+1,-1);
        if (const auto* paper=raw.find("period_timing")) {
            const auto& recorded=array((*paper)["crossings"],6).at(i).as_array();
            std::size_t lastLap=0;
            double lastStamp=-1;
            for (const auto& pair:recorded) {
                array(pair,2);
                const auto lap=pair.at(0).get<std::size_t>();
                const auto at=number(pair.at(1),0,elapsed);
                require(lap>lastLap && lap<=line.laps && at>lastStamp,"Invalid original lap chart.");
                line.validLaps_[lap]=at;
                lastLap=lap;
                lastStamp=at;
            }
        } else for (std::size_t lap=1;lap<=line.laps;++lap) {
            line.validLaps_[lap]=crossings[lap].value_or(-1);
        }
        if (finish) require(line.laps>0);
        const auto fitted=w.stock_.fitted[i];
        require(fitted>=0 && fitted==set(stint["set_id"]) && int(compoundOf(fitted))==stint["compound"].get<int>());
        const auto& picked=w.stock_.sets[i][fitted];
        require(!picked.history.empty() && picked.history.back()==Run::race &&
                picked.age==stint["age"].as_number() && picked.pressure==readPressure(stint["setup"]));
        restorePower(vehicle,raw,i);
        restoreMovingEquipment(vehicle,raw,i);
        if (vehicle.engine.spec.turbo) {
            const auto& turbo=raw["turbos"].at(turboSlot++);
            auto& state=vehicle.engine.state.turbo;
            state.speed=number(turbo["speed"],0,1);
            state.pressure=number(turbo["pressure"],0,1);
            state.gate=number(turbo["gate"],0,1);
            state.flutter=number(turbo["surge"],0,1);
            state.throttle=number(turbo["pedal"],0,1);
            state.stress=number(turbo["stress"],0,1e6);
        }
        restoreWheels(vehicle,raw,i,picked);
        restoreHealth(health,raw["health"].at(i),spec.laps);
        health.defectShare=number(raw["internals"].at(i)["defect_share"],0,1);
        for (const auto& bodyPart:profiles[i]["detached"].as_array()) {
            auto part=std::ranges::find(workNames,bodyPart.as_string());
            require(part!=end(workNames) && static_cast<std::size_t>(part-begin(workNames))<Health::components);
            health.detached.set(part-begin(workNames));
        }
        for (const auto& [position,life]:profiles[i]["slow_punctures"].as_object())
            health.slow[corner(position)]=number(life,0,1);
        health.lastCoolant=number(profiles[i]["last_coolant_spill"],-10,elapsed);
        if (const auto* wheels=incident.find("wheels")) {
            const auto& row=array(wheels->at(i),2);
            require(row[0].is_null() || row[1].is_null());
            if (!row[0].is_null()) w.lane_.loose_[i]=corner(row[0]);
            if (!row[1].is_null()) health.lost=wheelLoss(row[1],elapsed);
        }
        car.gear=vehicle.engine.state.gear;
        if (const auto* grime=raw.find("grime")) {
            const auto& row=array(array(*grime,6)[i],4);
            car.driverMotion.grime={number(row[0],0,1),number(row[1],0,1),number(row[2],0,1),number(row[3],0,1)};
        }
        if (const auto* visors=raw.find("visors")) {
            const auto& row=array(array(*visors,6)[i],6);
            car.driverMotion.visor={number(row[0],0,1),number(row[1],0,1),number(row[2],0,1),
                                    integer(row[3],0,1'000'000),number(row[4],0,1),number(row[5],0,1)};
        }
        auto& setup=w.report_.orders[i];
        setup.pace=integer(raw["director"]["pace"].at(i),0,2);
        setup.mixture=vehicle.engine.setup().fuelMap;
        setup.saveOil=vehicle.engine.setup().oilSave;
        setup.tactic=tactic(raw["director"]["tactics"].at(i).as_string());
        pilot.team.tactic=setup.tactic;
        pilot.runPace=setup.pace;
        r.pack()->capture(i,car,drive.vx,drive.vy,drive.yaw,drive.progress,alive[i]);
        pilot.index=integer(commands["index"],0,int(r.pack()->plan().limits.size())-1);
        pilot.side=integer(commands["side"],-1,1);
        pilot.pace=number(commands["pace"],0,2);
        pilot.position=number(commands["position"],-circuit.length-20,circuit.length+20);
        pilot.along=number(commands["speed_along"],-250,250);
        pilot.lane=number(commands["lane"],-100,100);
        pilot.offset=number(commands["offset"],-100,100);
        pilot.target=number(commands["target"],-100,100);
        pilot.risk=number(commands["risk"],0,100);
        pilot.cooldown=integer(commands["cooldown"],0,100000);
        pilot.ticks=commands["ticks"].get<unsigned>();
        pilot.stalled=commands["stalled"].get<unsigned>();
        pilot.reversing=commands["reversing"].get<unsigned>();
        pilot.recoveries=commands["recoveries"].get<unsigned>();
        if (auto ceiling=time(commands["ceiling"],250)) pilot.ceiling=*ceiling;
        const auto& input=array(commands["command"],3);
        pilot.command={number(input[0],0,1),number(input[1],0,1),number(input[2],-1,1)};
        pilot.control={car.gas,car.brake,drive.steering};
        auto learning=drivers::Learning::load(raw["training"]["people"].at(i));
        require(!w.learning_[i] || learning.windows()>=w.learning_[i]->windows());
        pilot.team.learning=std::move(learning);
        w.bodies_[i]=DriverCondition::load(raw["physiology"].at(i),spec.grid[i].name,spec.rules.year);
        const auto& source=raw["psychology"].at(i);
        require(source["name"].as_string()==spec.grid[i].name);
        auto& mind=w.mind_->minds_[i];
        constexpr Gauge<office::DriverMind> gaugesNow[]{{"confidence",&office::DriverMind::confidence},
            {"morale",&office::DriverMind::morale},{"pressure",&office::DriverMind::pressure},
            {"frustration",&office::DriverMind::frustration},{"shock",&office::DriverMind::shock},
            {"stakes",&office::DriverMind::stakes}};
        gauges(mind,source,gaugesNow,0,1);
        mind.remaining=number(source["remaining"],0,86400);
        mind.cooldown=number(source["cooldown"],0,86400);
        mind.incidentWait=number(source["incident_wait"],0,86400);
        mind.assess();
        w.mind_->lastLap_[i]=car.lap;
        w.mind_->best_[i]=car.best;
        if (const auto* strategy=raw.find("strategy")) {
            w.strategist_->acted_[i]=integer(strategy->at("acted").at(i),0,spec.laps);
            if (i<2) w.strategist_->calls_[i]=strategy->at("calls").at(i).as_string();
        }
        w.lane_.plans[i].clear();
        for (const auto& row:pits["plans"].at(i).as_array()) {
            auto stop=pitStop(row,spec.laps);
            require(stop.lap>0 && (w.lane_.plans[i].empty() || w.lane_.plans[i].back().lap<stop.lap));
            w.lane_.plans[i].push_back(stop);
        }
        if (const auto& pending=pits["preparations"].at(i);!pending.is_null())
            w.lane_.staging[i]=preparation(pending,spec.laps);
        if (const auto& mismatch=pits["tyre_mismatches"].at(i);!mismatch.is_null()) {
            const auto target=set(mismatch["intended_set_id"]);
            const auto actual=set(mismatch["actual_set_id"]);
            require(actual==fitted && target>=0 && target!=actual &&
                    int(compoundOf(target))==integer(mismatch["intended_compound"],0,3) &&
                    int(compoundOf(actual))==integer(mismatch["actual_compound"],0,3));
            w.lane_.mismatch[i]=target;
        }
        int previousStop=0;
        for (const auto& row:pits["history"].at(i).as_array()) {
            auto receipt=pitReceipt(row,spec.laps);
            require(receipt.stop.lap>=previousStop && receipt.stop.lap<=car.lap);
            previousStop=receipt.stop.lap;
            w.lane_.history[i].push_back(std::move(receipt));
        }
        if (const auto& savedVisit=pits["visits"].at(i);!savedVisit.is_null()) {
            require(alive[i]);
            auto visit=pitVisit(savedVisit,spec.laps,elapsed);
            if (w.lane_.mapped()) visit.entry=w.lane_.entryDuration(i);
            require(!visit.stop.compound || visit.stop.set>=0);
            require(visit.stop.lap>=previousStop && visit.stop.lap<=car.lap);
            require(visit.fitted || visit.stop.set!=fitted);
            if (savedVisit["black_flag"].as_bool()) steward.returning=true;
            else {
                const auto* crew=w.lane_.crew[i/2].latest(i);
                require(crew && crew->lap==visit.stop.lap && crew->service==visit.service &&
                        (!visit.jam.pending || !crew->done),"Original pit visit disagrees with the crew booking.");
            }
            visit.previous=fitted;
            visit.vx=drive.vx;visit.vy=drive.vy;visit.yaw=drive.yaw;
            drive.inLane=drive.guided=true;
            drive.guideX=car.x;drive.guideY=car.y;drive.guideHeading=car.heading;drive.guideSpeed=0;
            pilot.active=false;
            w.lane_.visits[i]=visit;
        }
    }
    if (const auto* turbos=raw.find("turbos")) array(*turbos,turboSlot);
    if (!timing["winner"].is_null()) {
        auto winner=integer(timing["winner"],0,5);
        require(r.cars[winner].finished);
        w.report_.winner=winner;
        w.report_.lastFlag=r.finishTime(winner);
    } else require(std::ranges::none_of(r.cars,&Car::finished));
    if (const auto* flags=raw.find("black_flags")) {
        const auto returned=driversAt((*flags)["returned"]);
        require((returned&dead)==returned);
        std::bitset<6> flagged;
        for (const auto& row:(*flags)["pending"].as_array()) {
            array(row,3);
            const auto seat=integer(row.at(0),0,5);
            auto& steward=r.live_->director.stewards[seat];
            require(!flagged[seat] && alive[seat] && !countdown);
            (void)row.at(2).as_bool();
            flagged.set(seat);
            steward.blackFlag=3-integer(row.at(1),0,2);
        }
    }
    for (int i=0;i<6;++i) {
        const auto& steward=r.live_->director.stewards[i];
        require(!steward.returning || steward.blackFlag,"Original pit return is missing its black flag.");
    }
    if (const auto* pickups=incident.find("wheel_pickups")) {
        require(pickups->as_array().size()<=6);
        std::bitset<6> queued;
        for (const auto& rawJob:pickups->as_array()) {
            rescue::Pickup job;
            job.source=integer(rawJob["source"],0,5);
            require(!queued[job.source]);
            queued.set(job.source);
            job.number=integer(rawJob["number"],7,12);
            require(job.number==r.cars[job.source].number);
            job.wheel=wheelLoss(rawJob["wheel"],elapsed);
            job.target={point(rawJob),number(rawJob["z"],-1e4,1e4)};
            job.started=number(rawJob["started"],std::max(job.wheel.elapsed,job.wheel.redirected),elapsed);
            job.distance=number(rawJob["distance"],1e-9,500);
            job.recall=time(rawJob["recall"],elapsed).value_or(-1);
            const auto& points=rawJob["path"].as_array();
            require(points.size()>=2 && points.size()<=130 && job.end()>elapsed &&
                    (job.recall>=job.started || job.recall<0));
            for (const auto& coordinate:points) {
                const auto& p=array(coordinate,3);
                job.path.push_back({{number(p[0],-1e6,1e6),number(p[1],-1e6,1e6)},number(p[2],-1e4,1e4)});
            }
            r.live_->dispatch.pickups.push_back(std::move(job));
        }
    }
    if (!r.live_->dispatch.casualties.empty()) r.live_->director.report(r,*r.live_);
    if (w.control_) w.control_->regulate(r);
}
} // namespace df::legacy
