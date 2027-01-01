#include "journal.hpp"
#include "equipment.hpp"
#include "academy_internal.hpp"
#include "factory.hpp"
#include <algorithm>

namespace df::journal {
namespace {
using academy::hashBytes;
using career::SessionKind;
constexpr std::array<std::string_view,42> commands{
    "start","end","seat","order","pit","reserve","bottle","drink","radio","talk","meet",
    "accept","jam","mismatch","delegate","engine","mixture","ignition","mode","bite","shift",
    "pump","hydraulic","electrical","object","release","withdraw","crew-auto","launch","setup-pair","steering",
    "crew-mode","driver-hierarchy","private-meeting","engineer-swap","black-flag","return-to-pits","combustion-trim","fault-trial",
    "ignition-workshop","retire-team-car","equipment"
};
static_assert(int(Command::equipment)+1==commands.size());
void require(bool condition,std::string_view message="Damaged weekend checkpoint.") {
    if (!condition) throw std::runtime_error(std::string(message));
}
int limited(const Json& value,int low,int high) {
    auto result=value.get<int>();
    require(result>=low && result<=high,"Invalid driving order.");
    return result;
}
void runOrder(Weekend& w,std::size_t seat,Command what,const Json& value) {
    auto& race=w.race();
    auto& car=race.cars[seat];
    auto& engine=race.vehicle(seat).engine;
    require(!car.retired && !car.finished,"The car has stopped.");
    auto setup=engine.setup();
    switch (what) {
    case Command::engine: setup.engineMode=limited(value,0,3);break;
    case Command::mixture: setup.mixtureTrim=limited(value,-2,2);break;
    case Command::ignition: setup.ignitionTrim=limited(value,-2,2);break;
    case Command::mode: case Command::bite:
        if (!setup.gearbox) setup.gearbox=GearSetup::factory(engine.gearCount());
        if (what==Command::mode) setup.gearbox->mode=limited(value,0,2);
        else setup.gearbox->bite=limited(value,30,70);
        break;
    case Command::pump: setup.pumpMode=limited(value,0,2);break;
    case Command::hydraulic: setup.hydraulicMode=limited(value,0,2);break;
    case Command::electrical: setup.electricalMode=limited(value,0,2);break;
    default: throw std::invalid_argument("Unknown engine order.");
    }
    engine.configure(setup);
}
Json actionList(const std::vector<Action>& list) {
    auto out=Json::array();out.as_array().reserve(list.size());
    for (auto& a:list) out.push_back(Json::array({a.time,commands.at(int(a.command)),a.seat,a.value,a.accepted}));
    return out;
}
std::vector<Action> readActions(const Json& rows,std::uint64_t ticks) {
    require(rows.is_array() && rows.size()<=200000);
    std::uint64_t last=0;
    std::vector<Action> list;
    for (const auto& v:rows.as_array()) {
        require(v.is_array() && v.size()==5);
        auto when=v.at(0).as_unsigned();
        auto key=std::ranges::find(commands,v.at(1).as_string());
        require(key!=commands.end() && when>=last && when<=ticks,"Order is out of sequence.");
        auto seat=v.at(2).get<std::size_t>();require(seat<2);
        list.push_back({when,Command(key-commands.begin()),seat,v.at(3),v.at(4).as_bool()});
        last=when;
    }
    return list;
}
std::string digest(const Json& data) {
    auto fields=data;
    fields.as_object().erase("digest");
    return hashBytes(fields.dump());
}
std::optional<Recording::Draft> readDraft(const Json& data) {
    auto* box=data.find("draft");
    if (!box) return {};
    require(box->is_object() && box->size()==2,"Damaged weekend preferences.");
    return Recording::Draft{choice((*box)["selection"]),(*box)["timedRain"].as_bool()};
}
std::unique_ptr<Recording::Presets> readPresets(const Json& data) {
    const auto* rows=data.find("timed_presets");
    if (!rows) return {};
    require(rows->is_array() && rows->size()==4,"Incomplete timed run plans.");
    auto plans=std::make_unique<Recording::Presets>();
    for (std::size_t i=0;i<4;++i) {
        auto& plan=plans->at(i);
        plan=choice(rows->at(i));
        require(plan.run==(i%2?Run::qualifying:Run::practice),"Invalid timed run plan.");
    }
    return plans;
}
void verify(const career::SessionSpec& spec,const Json& data) {
    require(native(data),"This save uses the earlier session format. Import a copy with the conversion tool.");
    const auto& version=data["simulation"].as_string();
    require(data["schema"].get<int>()==schema && (version==simulation || version==legacySimulation),
            "This replay needs a different version of the simulation.");
    require(data["session"].as_string()==describe(spec),"The saved weekend does not match this entry list and setup.");
    require(data["ticks"].as_unsigned()<=tickLimit && data["digest"].as_string()==digest(data),
            "The saved driving journal is incomplete or has been edited.");
    if (auto* origin=data.find("origin")) require(origin->is_object(),"The initial race state is missing.");
    if (const auto* version=data.find("equipment_version"))
        require(version->get<int>()==1,"This replay needs a different garage equipment version.");
}
}

bool Recording::execute(Command command,std::size_t seat,const Json& value) {
    require(seat<2,"Choose one of your team's two cars.");
    auto& w=*run_;
    if (command==Command::start) {w.start(choice(value));return true;}
    if (command==Command::faultTrial) {
        require(seat==0,"Choose Fault Trial for the whole meeting.");
        w.setFaultTrial(value.as_bool());
        return true;
    }
    if (command==Command::ignitionWorkshop) {
        w.serviceIgnition(seat,factory::IgnitionWork(limited(value,0,int(factory::IgnitionWork::electrics))));
        return true;
    }
    if (command==Command::retireTeamCar) {
        require(value.is_null(),"Choose one of your team's two cars.");
        return w.retireCar(seat);
    }
    if (command==Command::combustionTrim) {
        require(value.is_array() && value.size()==2,"Choose fuel and ignition trim.");
        w.setCombustionTrims(seat,{limited(value.at(0),-2,2),limited(value.at(1),-2,2)});
        return true;
    }
    if (command==Command::setupPair) {
        require(seat==0 && value.is_array() && value.size()==2);
        w.setupPair(value.at(0).as_string(),value.at(1));
        return true;
    }
    if (command==Command::steering) {
        require(value.is_array() && value.size()==2);
        w.steering(seat,limited(value.at(0),-1,2),limited(value.at(1),0,2));
        return true;
    }
    if (command==Command::equipment) {
        require(value.is_array() && value.size()==2,"Choose one equipment setting and its value.");
        w.setEquipment(seat,equipment::Setting(limited(value.at(0),0,int(equipment::Setting::hydraulics))),
                       value.at(1).get<int>());
        return true;
    }
    if (command==Command::reserve) {
        require(value.size()==2);
        w.reserve(seat,limited(value.at(0),0,12),Run(limited(value.at(1),0,2)));
        return true;
    }
    if (command==Command::bottle) {
        require(value.size()==2);
        w.configureBottle(seat,limited(value.at(0),0,2),value.at(1).as_bool());return true;
    }
    if (command==Command::engineerSwap) {
        require(seat==0 && value.is_null(),"An engineer swap moves both assignments.");
        w.swapRaceEngineers();return true;
    }
    if (command==Command::privateMeeting || command==Command::hierarchy) {
        require(w.spec().kind==SessionKind::Championship && !w.complete(),"Team meetings require a Grand Prix weekend.");
        const bool running=w.started() && !w.done();
        if (command==Command::hierarchy) {
            require(!running,"Choose the team hierarchy before the race.");
            w.team().setLeader(limited(value,-1,1));return true;
        }
        auto meeting=office::Meeting(limited(value,1,int(office::Meeting::upgrade)));
        require(!running || w.report().run==Run::race,"Hold sporting status meetings before the grid.");
        w.team().meet(seat,meeting,w.revision(seat),!running,running?&w.race():nullptr);return true;
    }
    require(w.started() && !w.done(),"A live session is required.");
    auto& r=w.race();
    const bool main=w.report().run==Run::race;
    switch (command) {
    case Command::blackFlag: {
        const auto driver=std::size_t(limited(value,0,5));
        return main && !w.countdown() && r.live() && r.live()->director.blackFlag(r,*r.live(),driver);
    }
    case Command::acknowledgeFlag: {
        if (!main || w.choice().seat!=seat || !r.live() || r.cars[seat].finished || r.cars[seat].retired) return false;
        auto& order=r.live()->director.stewards[seat];
        if (!order.blackFlag || order.returning || order.boxRequested) return false;
        const auto& visit=w.pits().visits[seat];
        if (visit && visit->phase!=PitVisit::Phase::leave && visit->phase!=PitVisit::Phase::merge) return false;
        order.boxRequested=true;
        r.live()->event(r,seat,LiveEvent::Kind::pit,"Black flag acknowledged. Returning to the pits");
        return true;
    }
    case Command::practiceEnd:
        require(w.report().run==Run::practice,"Only a practice run may end early.");
        w.endPractice();return true;
    case Command::seat:
        w.setSeat(value.is_null()?std::optional<std::size_t>{}:std::optional<std::size_t>(limited(value,0,1)));return true;
    case Command::order:
        if (value.is_array() && value.size()==3) {
            const auto field=OrderField(limited(value.at(0),0,int(OrderField::oil)));
            const auto maximum=field==OrderField::tactic?3:field==OrderField::oil?1:2;
            return w.order(seat,field,limited(value.at(1),0,maximum),value.at(2).as_bool());
        }
        require(value.is_array() && value.size()==5);
        return w.order(seat,{limited(value.at(0),0,2),limited(value.at(1),0,2),
                    drivers::Tactic(limited(value.at(2),0,3)),value.at(3).as_bool()},value.at(4).as_bool());
    case Command::pitPlan: w.strategy(seat,stops(value));return true;
    case Command::launch:
        require(main && value.is_array() && value.size()==3);
        return w.setLaunch(seat,{limited(value.at(0),0,2),limited(value.at(1),3000,8500),limited(value.at(2),30,70)});
    case Command::drink: return w.drink(seat)>0;
    case Command::radio:
        w.team().radio(seat,office::RadioCall(limited(value,0,int(office::RadioCall::home))));return true;
    case Command::talk: w.team().talk(seat);return true;
    case Command::meet: w.team().meet(seat,office::Meeting(limited(value,1,int(office::Meeting::upgrade))),w.revision(seat));return true;
    case Command::accept: return w.acceptAdvice(seat);
    case Command::jam: require(main);return w.pits().decideJam(r,seat,value.as_bool());
    case Command::mismatch: require(main);w.pits().decideMismatch(r,w.stock(),seat,value.as_bool());return true;
    case Command::delegate:
        if (value.as_bool()) w.setSeat({});
        w.pits().delegate=value.as_bool();return true;
    case Command::crewAuto:
        require(main,"Only races have live pit strategy.");
        w.pits().delegate=value.as_bool();return true;
    case Command::crewMode:
        require(main && w.pits().staffed(),"A race and an assigned pit crew are required.");
        w.pits().crew[0].mode=limited(value,0,2);return true;
    case Command::shift: {
        const int shift=limited(value,-1,1);
        require(shift!=0 && w.choice().seat==seat,"Gear changes require the driving seat.");
        auto& engine=r.vehicle(seat).engine;
        auto& car=r.cars[seat];
        if (car.retired || car.finished) return false;
        PowertrainInput in;in.speed=car.speed;in.throttle=car.gas;in.brake=car.brake;
        in.fatigue=w.condition(seat).impairment;in.driverExperience=w.condition(seat).profile.experience;
        bool changed=engine.selectGear(engine.state.gear+shift,in);
        car.gear=engine.state.gear;
        return changed;
    }
    case Command::object: return w.raceControl(federation::RaceAction::object);
    case Command::release: return w.raceControl(federation::RaceAction::release);
    case Command::withdraw: return w.raceControl(federation::RaceAction::withdraw);
    default: runOrder(w,seat,command,value);return true;
    }
}
bool Recording::act(Command what,std::size_t seat,Json value) {
    require(commands_.size()<200000,"Too many commands for one weekend.");
    bool accepted=execute(what,seat,value);
    commands_.push_back({inputs_.size(),what,seat,std::move(value),accepted});
    return accepted;
}
void Recording::step(Input in) {
    require(run_->started() && !run_->done(),"Start a run first.");
    if (!run_->choice().seat || run_->forming() || (run_->countdown() && !run_->choice().gridSequence)) in={};
    if (const auto* control=run_->federationControl();control && control->notice().pending && !run_->pits().delegate) return;
    inputs_.push(in);
    run_->step(in);
}
void Recording::drive(std::stop_token stop) {
    require(run_->started() && !run_->choice().seat,"Hand the wheel back to the driver before delegation.");
    while (!run_->done() && !stop.stop_requested()) {
        if (const auto* c=run_->federationControl();c && c->notice().pending && !run_->pits().delegate) {
            if (!c->notice().objectors.empty() && !c->notice().extended) act(Command::object);
            require(act(Command::release),"Race control could not release the field.");
        }
        step();
    }
}
void Recording::delegate(std::stop_token stop) {
    auto& w=*run_;
    if (w.complete() || stop.stop_requested()) return;
    if (w.started() && !w.done()) {
        act(Command::delegate,0,true);drive(stop);
    }
    if (stop.stop_requested() || w.complete()) return;
    if (w.spec().qualifyingRequired && !w.qualified()) {
        SessionChoice q;q.run=Run::qualifying;q.strategy.delegate=true;start(q);drive(stop);
        if (stop.stop_requested()) return;
    }
    SessionChoice race;race.strategy.delegate=true;start(race);drive(stop);
}
void Recording::selectRun(SessionChoice& selected,bool oldRain,Run stage,bool rain) {
    auto index=[](Run run,bool wet){return (wet?2:0)+(run==Run::qualifying);};
    if (timedPresets) {
        if (selected.run!=Run::race) {
            auto& previous=timedPresets->at(index(selected.run,oldRain));
            previous.tyre=selected.tyre;previous.set=selected.set;
            previous.pressure=selected.pressure;previous.pace=selected.pace;
            previous.release=selected.release;previous.seat=selected.seat;
        }
        if (stage!=Run::race) {
            const auto& plan=timedPresets->at(index(stage,rain));
            selected.tyre=plan.tyre;selected.set=plan.set;
            selected.pressure=plan.pressure;selected.pace=plan.pace;
            selected.release=plan.release;selected.seat=plan.seat;
        }
    }
    selected.run=stage;
    if (stage==Run::qualifying) selected.seat.reset();
}
Json Recording::snapshot() const {
    require(inputs_.size()==run_->clocks(),"Session contains unrecorded simulation steps.");
    Json result=Json::object({{"kind","native-weekend"},{"schema",schema},{"simulation",run_->driverRng()==DriverRng::legacy ? legacySimulation : simulation},
        {"session",session_},{"circuit",course_},{"drivers",network_},{"view",view.save()},
        {"ticks",inputs_.size()},{"inputs",inputs_.save()},{"commands",actionList(commands_)},
        {"state",runState(*run_)}});
    if (const auto version=run_->equipmentVersion()) result["equipment_version"]=version;
    if (!origin_.is_null()) result["origin"]=origin_;
    if (timedPresets) {
        auto rows=Json::array();
        for (const auto& plan:*timedPresets) rows.push_back(choice(plan));
        result["timed_presets"]=std::move(rows);
    }
    if (draft) result["draft"]=Json::object({{"selection",choice(draft->selection)},{"timedRain",draft->timedRain}});
    result["digest"]=digest(result);
    return result;
}
void Recording::checkpoint(career::Career& c) const {
    require(!run_->complete(),"Submit the classification to the championship.");
    store(c,snapshot());
}
void Recording::replay(const Tape& input,const std::vector<Action>& actions,std::stop_token stop) {
    std::size_t cursor=0;
    std::uint64_t t=0;
    auto issue=[&]() {
        while (cursor<actions.size() && actions[cursor].time==t) {
            const auto& a=actions[cursor++];
            require(execute(a.command,a.seat,a.value)==a.accepted,"The driver replied differently to a saved order.");
        }
    };
    for (auto& f:input.frames()) for (auto n=f.length;n>0;--n) {
        if (!(t%64) && stop.stop_requested()) throw std::runtime_error("Reopening the weekend was cancelled.");
        issue();
        require(run_->started() && !run_->done(),"Saved input continues after a session ended.");
        run_->step(f.input);++t;
    }
    issue();
    require(cursor==actions.size() && t==input.size() && run_->clocks()==t,"Invalid saved input length.");
}
Recording Recording::restore(career::SessionSpec spec,Venue venue,DriverModel model,const Json& data,std::stop_token stop) {
    verify(spec,data);
    const auto* origin=data.find("origin");
    Recording restored(std::move(spec),std::move(venue),std::move(model),origin?*origin:Json{},
                       data.contains("equipment_version"),
                       data["simulation"].as_string()==legacySimulation ? DriverRng::legacy : DriverRng::lehmer);
    require(restored.course_==data["circuit"].as_string(),"Circuit or survey changed since the weekend was saved.");
    require(restored.network_==data["drivers"].as_string(),"A different driver model was used for this checkpoint.");
    auto length=data["ticks"].as_unsigned();
    auto input=Tape::load(data["inputs"],length);
    auto orders=readActions(data["commands"],length);
    restored.view=View::load(data["view"]);
    restored.draft=readDraft(data);
    restored.timedPresets=readPresets(data);
    restored.replay(input,orders,stop);
    require(runState(*restored.run_)==data["state"].as_string(),"Saved car, tyre or timing state did not match replay.");
    restored.inputs_=std::move(input);restored.commands_=std::move(orders);
    return restored;
}
Recording Recording::resume(career::SessionSpec spec,Venue venue,DriverModel model,std::stop_token stop) {
    auto data=std::move(spec.checkpoint);
    return restore(std::move(spec),std::move(venue),std::move(model),data,stop);
}
bool native(const Json& data) {
    const auto* tag=data.find("kind");
    return tag && tag->is_string() && tag->as_string()=="native-weekend";
}
void check(const career::SessionSpec& spec) {
    if (spec.checkpoint.is_null()) return;
    auto& data=spec.checkpoint;
    verify(spec,data);
    const auto ticks=data["ticks"].as_unsigned();
    (void)View::load(data["view"]);
    (void)readDraft(data);
    (void)readPresets(data);
    (void)Tape::load(data["inputs"],ticks);
    (void)readActions(data["commands"],ticks);
}
void store(career::Career& c,const Json& checkpoint) {
    auto spec=c.nextSession();
    require(spec.has_value(),"No session in progress.");
    verify(*spec,checkpoint);
    c.mutate([&](Json& data){
        if (spec->kind!=SessionKind::Championship) {
            data["campaign"]["interruption"]=checkpoint;
            if (data.contains("season")) data["season"]["checkpoint"]=nullptr;
        } else {
            if (data.contains("campaign")) data["campaign"].as_object().erase("interruption");
            if (data.contains("market")) data["season"]["checkpoint"]=checkpoint;
            else data["checkpoint"]=checkpoint;
        }
    });
}
void restart(career::Career& c) {
    require(!c.ironman(),"Ironman careers keep the current weekend.");
    auto next=c.nextSession();
    require(next && !next->checkpoint.is_null(),"No saved weekend to restart.");
    c.mutate([](Json& data){
        if (data.contains("campaign")) data["campaign"].as_object().erase("interruption");
        if (data.contains("market")) data["season"]["checkpoint"]=nullptr;
        else data["checkpoint"]=nullptr;
    });
}

bool nominationOpen(const career::SessionSpec& spec) {
    const auto& saved=spec.checkpoint;
    if (spec.kind!=SessionKind::Championship || !native(saved) ||
        !spec.entry.is_object() || spec.entry["kind"]!=Json("Guest")) return false;
    // A converted practice has a pre-run allocation, surface and engine
    // baseline. Its scoring nomination has no effect on any of those. A
    // race or delegated grid can have no start command in the native log.
    if (const auto* origin=saved.find("origin")) {
        if (!origin->is_object()) return false;
        const auto* baseline=origin->find("baseline");
        if (!baseline || !baseline->is_object()) return false;
        const auto type=origin->value("kind","");
        if (type=="legacy-desk") {
            if (baseline->contains("grid")) return false;
        } else {
            const auto* qualifying=baseline->find("qualifying");
            if (type!="legacy-timed" || !qualifying || *qualifying!=Json(false)) return false;
        }
    }
    const auto* orders=saved.find("commands");
    if (!orders || !orders->is_array()) return false;
    return std::ranges::all_of(orders->as_array(),[](const Json& action) {
        return action.is_array() && action.size()==5 &&
            (action.at(1)!=Json("start") || choice(action.at(3)).run==Run::practice);
    });
}

void amendNomination(career::Career& c,int omitted) {
    const auto before=c.nextSession();
    require(c.mode()==career::Mode::GP1 && before && nominationOpen(*before),"Nominations closed at qualifying.");
    require(omitted==0 || omitted==1 || omitted==5,"Choose one of the three factory cars to omit.");
    check(*before);
    auto draft=c;
    draft.mutate([omitted](Json& d) {
        d["campaign"]["invitation"]["omitted"]=omitted;
        auto& votes=d["season"]["register"]["filed"]["nominated"];
        for (std::size_t i=0;i<career::gridSize;++i) votes.at(i)=int(i)!=omitted;
    });
    auto revised=draft.nextSession().value();
    const auto session=describe(revised);
    revised.entry["nominated"]=before->entry["nominated"];
    for (std::size_t i=0;i<career::gridSize;++i) revised.grid[i].nominated=before->grid[i].nominated;
    require(describe(revised)==describe(*before),"The saved entry changed beyond its scoring nomination.");
    auto saved=before->checkpoint;
    saved["session"]=session;
    saved["digest"]=digest(saved);
    store(draft,saved);
    c=std::move(draft);
}
} // namespace df::journal
