#include "journal.hpp"
#include "equipment.hpp"
#include "legacy.hpp"
#include "academy_internal.hpp"
#include "factory.hpp"
#include <algorithm>

namespace df::journal {
namespace {
using academy::hashBytes;
template<class Values>
Json series(const Values& values) {
    auto result=Json::array();
    for (auto& value:values) result.push_back(value);
    return result;
}
template<class Values>
Json times(const Values& values) {
    auto result=Json::array();
    for (auto& value:values) result.push_back(value ? Json(*value) : Json{});
    return result;
}
Json timing(const RunReport& run) {
    auto rows=Json::array();
    for (std::size_t i=0;i<6;++i) {
        auto& t=run.timing[i];
        rows.push_back(Json::array({int(t.state),t.lastLine,t.released,t.reason,times(t.laps),times(t.sectors),
            times(t.bestSectors),t.best ? Json(*t.best) : Json{},orders(run.orders[i])}));
    }
    return Json::array({int(run.run),run.ticks,run.finished,series(run.grid),series(run.order),
                         run.winner.value_or(-1),run.lastFlag,std::move(rows)});
}
Json telemetry(const Weekend& w,std::size_t i) {
    const auto& r=w.race();const auto& car=r.cars[i];
    const auto& pilot=r.pack()->driver(i);
    const auto& v=r.vehicle(i);const auto& engine=v.engine;const auto& tune=engine.setup();
    const auto& e=engine.state;const auto& ws=v.wheels.state;
    const auto& brakes=ws.brakes;
    const auto& mind=w.team().mind(i);
    auto wheels=Json::array();
    for (auto& b:brakes) wheels.push_back(Json::array({b.temperature,b.rim,b.discWear,b.padWear,b.crack,b.fade}));
    auto& lane=w.pits();
    auto& incident=r.live()->director.stewards[i];
    auto state=Json::object({
        {"pose",Json::array({car.x,car.y,car.z,car.heading,car.speed,car.steer,car.spin,car.rpm,car.gear,
                car.lap,car.position,car.last,car.best,car.lapTime,car.finished,car.retired,car.invalidLaps,
                car.trackDistance,car.offset,car.gas,car.brake,car.slip,car.pitch,car.roll,series(car.pickup),r.progress(i)})},
        {"engine",Json::array({e.rpm,e.gear,e.shift,e.throttle,e.fuel,e.gearWear,int(e.failure),
                e.cooling.coolant,e.cooling.oil,e.cooling.protectedMode,e.oil.warning,e.hydraulics.pedal,
                tune.fuelMap,tune.engineMode,tune.mixtureTrim,tune.ignitionTrim,tune.oilSave,tune.pumpMode,
                tune.hydraulicMode,tune.electricalMode,tune.gearbox ? tune.gearbox->mode : -1,
                tune.gearbox ? tune.gearbox->bite : -1})},
        {"running",Json::array({ws.tyreAge,ws.tyreDistance,ws.longitudinalG,ws.lateralG,ws.brakeCoast,
                                series(ws.film),std::move(wheels)})},
        {"pilot",Json::array({pilot.position,pilot.index,pilot.offset,pilot.pace,pilot.lane,pilot.risk,
                pilot.vx,pilot.vy,pilot.yaw,pilot.decisions,pilot.stalled,series(pilot.observation),
                pilot.command.gas,pilot.command.brake,pilot.command.steer,int(pilot.team.tactic),pilot.team.pace,
                pilot.team.learning ? pilot.team.learning->save() : Json{}})},
        {"body",w.condition(i).save()},
        {"mind",Json::array({mind.pressure,mind.confidence,mind.morale,mind.shock,mind.frustration,mind.commitment,
                    mind.cooldown,mind.remaining,int(mind.call),mind.paceFactor,w.team().trust(i),w.team().signal(i)})},
        {"control",Json::array({incident.strikes,incident.wrongWay,incident.blackFlag,r.waiting(i),r.visiting(i)})},
        {"stops",stops(lane.plans[i])},{"pit_count",lane.history[i].size()}});
    if (incident.boxRequested) state["black_flag_acknowledged"]=true;
    if (const auto& visit=lane.visits[i]) state["service"]=Json::array({int(visit->phase),visit->stop.save(),
        visit->arrived,visit->wait,visit->added,visit->remaining,visit->progress,visit->repairs,visit->wrongCar,
        visit->jam.pending,visit->fitted,visit->intended});
    if (const auto& work=lane.staging[i]) state["staging"]=Json::array({work->lap,work->order,work->ready(),work->delivered()});
    if (w.race().live()->entries[i].recovered) state["recovered"]=true;
    return state;
}
}
std::string describe(const career::SessionSpec& s) {
    auto drivers=Json::array();
    for (const auto& person:s.grid) drivers.push_back(Json::array({person.uid,person.carNumber,person.name,person.teamName,
        person.modelSlot,person.team,person.nation,series(person.paint),person.pace,person.scatter,person.attack,
        person.powerScale,person.nominated,person.turbo,person.tunnels,person.ride,person.design,person.learning}));
    const auto& r=s.rules;
    auto rules=Json::array({r.year,r.turboAllowed,r.turboRequired,r.refuelling,r.naturallyAspiratedLitres,
        r.fuelLitres.value_or(-1),r.manifoldBar.value_or(-1.),r.tunnelsAllowed,r.lowWingMounts,r.minimumRideMm,
        r.safety,r.testingLimit,r.powerLimit,series(r.points),r.drop});
    return hashBytes(Json::array({int(s.kind),s.year,s.round,s.laps,s.layout,s.seed,s.track,s.weather,s.reliability,
        s.qualifyingRequired,s.ironman,s.setup,s.entry,std::move(drivers),std::move(rules)}).dump());
}
std::string identity(const Weekend& w) {
    const auto& v=w.venue();
    return hashBytes(Json::array({v.course.physics->key,v.policy.save(),v.nominal,v.scale}).dump());
}
std::string runState(const Weekend& w) {
    auto prior=Json::array(),body=Json::array();
    for (const auto& report:w.history()) prior.push_back(timing(report));
    for (int i=0;i<6;++i) body.push_back(w.condition(i).save());
    auto state=Json::object({{"clock",w.clocks()},{"countdown",w.countdown()},{"history",std::move(prior)},
        {"learned",series(w.learned())},{"bodies",std::move(body)},{"started",w.started()},
        {"sets",w.stock().save(w.started() && !w.done() ? &w.race() : nullptr)}});
    if (const auto* edits=w.fitted().setup.find("garage_edits")) state["garage"]=*edits;
    if (w.fitted().setup.contains("steering_edited")) state["steering"]=w.fitted().setup["steering_setup"];
    if (w.carriesEquipment()) {
        auto equipmentState=Json::object();
        for (const auto key:equipment::keys)
            if (const auto* pair=w.fitted().setup.find(key)) equipmentState[key]=*pair;
        if (w.started()) equipmentState["on_car"]=equipment::captureChassis(w.race());
        state["equipment"]=std::move(equipmentState);
    }
    if (const auto* trims=w.fitted().setup.find("combustion_trims")) state["combustion_trims"]=*trims;
    if (w.faultTrial()) state["fault_trial"]=true;
    if (const auto* factory=w.fitted().setup.find("factory")) {
        if (const auto* pool=factory->find("engines");pool && pool->contains("ignition_pins"))
            state["ignition_workshop"]=hashBytes(pool->dump());
    }
    if (const auto* local=w.fitted().setup.find("ignition_stock")) state["ignition_workshop"]=hashBytes(local->dump());
    if (w.started()) {
        if (w.formationTick()>=0) state["warmup"]=w.formationTick();
        if (w.boardPending(0) || w.boardPending(1)) {
            auto queued=Json::array();
            for (const auto& pending:w.boardOrders()) {
                auto row=pending?orders(pending->order,pending->loan):Json{};
                if (pending && pending->fields!=pending->all) row.push_back(pending->fields);
                queued.push_back(std::move(row));
            }
            state["board_orders"]=std::move(queued);
        }
        const auto& r=w.race();const auto& live=*r.live();const auto& control=live.director;
        auto cars=Json::array(),crew=Json::array();
        for (int i=0;i<6;++i) cars.push_back(telemetry(w,i));
        if (w.pits().staffed()) for (auto& group:w.pits().crew) crew.push_back(group.save());
        state["cars"]=std::move(cars);state["crew"]=std::move(crew);
        state["timing"]=timing(w.report());state["choice"]=choice(w.choice());
        state["hardware"]=factory::captureHardware(r,static_cast<factory::SessionRole>(int(w.report().run)));
        state["conditions"]=hashBytes(r.environment()->save().dump());
        if (auto* authority=w.federationControl()) state["officials"]=authority->save();
        state["control"]=Json::array({int(control.phase),control.since,control.speed,control.release,
                control.returnAt,control.car.value_or(-1.),series(control.queue),live.passes,live.contacts,
                live.majorImpacts.size(),w.pits().delegate});
        if (!live.dispatch.casualties.empty()) {
            auto casualties=Json::array();
            for (const auto& c:live.dispatch.casualties) {
                auto path=Json::array();
                for (const auto& p:c.path) path.push_back(Json::array({p.xy.x,p.xy.y,p.z}));
                casualties.push_back(Json::array({c.key,c.outfit,c.wheel,c.exposed,c.treatment,c.struck,c.heading,
                    c.started,c.recall,c.knock.x,c.knock.y,std::move(path)}));
            }
            state["casualties"]=std::move(casualties);
        }
    }
    return hashBytes(state.dump());
}

Recording::Recording(career::SessionSpec s,Venue venue,DriverModel model,const Json& origin)
    :Recording(std::move(s),std::move(venue),std::move(model),origin,true) {}

Recording::Recording(career::SessionSpec s,Venue venue,DriverModel model,const Json& origin,bool carryEquipment,DriverRng rng):origin_(origin) {
    if (!model || !model->controls) throw std::invalid_argument("Weekend drivers are unavailable.");
    s.checkpoint={};
    session_=describe(s);
    // GP1 uses the shared steering teacher. The installed DF-89 readout can
    // change independently without invalidating a six-car career checkpoint.
    auto& layer=model->controls->teacher.steer;
    std::string weights;
    for (auto block:{&layer.w,&layer.b,&layer.v,&layer.c,&layer.u,&layer.d})
        weights.append(reinterpret_cast<const char*>(block->data()),block->size()*sizeof(float));
    network_=hashBytes(weights);
    run_=std::make_unique<Weekend>(std::move(s),std::move(venue),std::move(model),carryEquipment,rng);
    course_=identity(*run_);
    if (!origin_.is_null()) legacy::Anchor::apply(*run_,origin_);
}
} // namespace df::journal
