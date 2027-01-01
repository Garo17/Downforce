#include "legacy.hpp"
#include "legacy_envelope.hpp"
#include "factory_internal.hpp"
#include "equipment.hpp"
#include "office_driver.hpp"
#include <algorithm>
#include <cmath>

namespace df::legacy {
namespace {
using journal::Command;

void require(bool okay,std::string_view detail="Invalid original weekend checkpoint.") {
    if (!okay) throw std::runtime_error(std::string(detail));
}
void array(const Json& data,std::size_t size) {
    require(data.is_array() && data.size()==size);
}
int integer(const Json& data,int low,int high) {
    const int n=data.get<int>();
    require(n>=low && n<=high);
    return n;
}
double number(const Json& data,double low,double high) {
    const double n=data.as_number();
    require(n>=low && n<=high);
    return n;
}
bool hex(std::string_view digest) {
    return digest.size()==64 && digest.find_first_not_of("0123456789abcdef")==digest.npos;
}
void checkCourse(const Weekend& w,const Json& key) {
    require(hex(key.as_string()) && w.venue().course.physics->circuit->matchesLearningKey(key.as_string()),
            "The original session needs the same physical circuit and surface layers.");
}
void checkRound(const career::SessionSpec& entry,const Json& cp) {
    require(cp["round"].get<int>()==entry.round+1 &&
            cp["seed"].get<unsigned>()==entry.seed && cp["track"].as_string()==entry.track,
            "The original session belongs to a different round.");
    if (const auto* era=cp.find("era")) {
        const auto* formula=entry.setup.find("formula");
        require(formula && !formula->is_null() && era->at("year").get<int>()==entry.rules.year &&
                era->at("turbo").as_bool()==formula->at("turbo").as_bool(),
                "The original session uses a different engine regulation entry.");
    }
    for (const auto key:{"brake_setup","gear_setup","suspension","ground","suppliers"}) {
        if (const auto* saved=cp.find(key)) {
            const auto* current=entry.setup.find(key);
            require(current && *saved==*current,"The original session uses a different locked car setup.");
        }
    }
}
std::string_view unattendedKind(const Json& cp) {
    if (!cp.is_object() || !cp.contains("check")) return {};
    const auto* state=cp.find("state");
    if (!state || !state->is_object()) return {};
    const auto* type=state->find("kind");
    if (!type || !type->is_string()) return {};
    return type->as_string();
}

SupportContinuation supportAfter(const Json& value) {
    constexpr std::array<std::string_view,4> choices{"office","enter-round","one","all"};
    const auto after=std::ranges::find(choices,value.as_string());
    require(after!=end(choices),"Invalid original support heat continuation.");
    return SupportContinuation(after-begin(choices));
}

void checkHeat(const career::SessionSpec& entry,const Json& state) {
    require(entry.kind!=career::SessionKind::Championship && entry.laps==1 && !entry.qualifyingRequired &&
            state.size()==5,"This original support heat does not belong to the next career entry.");
    (void)supportAfter(state["after"]);
    const auto& raw=state["race"];
    const auto& event=raw["event"].as_array();
    auto grid=Json::array();
    for (const auto place:startingOrder(entry.seed)) grid.push_back(place);
    require(event.size()>=11 && event[0].get<int>()==1 && event[3].get<unsigned>()==entry.seed &&
            state["seed"].get<unsigned>()==entry.seed && hex(state["circuit"].as_string()) &&
            event[4].get<int>()==1 && event[5]==grid &&
            (event[1].as_string()==entry.track+".png" || event[1].as_string()==entry.track+".json") &&
            event[8].as_string()==entry.weather && event[10].as_string()==entry.reliability &&
            raw["training"]["route"]["circuit"]==state["circuit"] && raw["formation"].is_null() &&
            !raw.contains("control") && !raw.contains("strategy") && !raw.contains("engine_pool"),
            "The original support heat belongs to a different round or formula.");
    if (!entry.path.empty()) require(event[1].as_string()==entry.path.filename().string(),
                                    "The original support heat needs its original circuit file.");
    const auto elapsed=raw["race"]["elapsed"].as_number();
    const auto ticks=raw["ticks"].as_unsigned();
    require(ticks<=journal::tickLimit && elapsed>=0 && std::abs(elapsed-ticks*tickSeconds)<1e-5,
            "Original support heat clocks disagree.");
    require(!raw["race"]["active"].as_array().empty(),"The original support heat has already finished.");
    const auto countdown=integer(raw["director"]["countdown"],0,360);
    require(!countdown || !ticks,"Original support heat countdown and clocks disagree.");
    (void)integer(raw["climate"]["start"],0,23);
    (void)raw["surface"].as_object();
    detail::checkRaceIncidents(raw);
}

struct TimedCommand {
    std::string_view name;
    Command command;
    int low,high;
};
constexpr TimedCommand timedCommands[]{
    {"pace",Command::order,0,2}, {"shift",Command::shift,-1,1},
    {"mode",Command::mode,0,2}, {"bite",Command::bite,30,70},
    {"engine",Command::engine,0,3}, {"mixture",Command::mixture,-2,2},
    {"ignition",Command::ignition,-2,2},
};
struct TimedBooking {
    SessionChoice choice;
    journal::View view;
    journal::Tape input;
    std::vector<journal::Action> orders;
};

std::uint64_t timedLimit(double nominal,int laps) {
    const auto interval=std::clamp(nominal/8,2.,5.);
    const auto deadline=std::max(120.,5*nominal);
    const auto seconds=6.*(deadline*(laps+2)+1.5*nominal+interval+1.);
    return std::min(journal::tickLimit,static_cast<std::uint64_t>(std::ceil(seconds/tickSeconds)));
}
journal::Recording::Presets timedPlans(const Json& cp) {
    journal::Recording::Presets result;
    const auto laps=integer(cp["laps"],1,10);
    require(laps==1 || laps==3 || laps==5 || laps==10);
    const auto& weather=cp["weather"].as_string();
    require(weather=="dry" || weather=="rain");
    const auto& plans=cp["session_plans"];
    const auto& sets=cp["set_choices"];
    array(plans,4);array(sets,4);
    for (int j=0;j<4;++j) {
        auto& choice=result[j];
        choice.run=j%2?Run::qualifying:Run::practice;
        choice.laps=laps;
        if (choice.run==Run::practice && !cp["human"].is_null()) choice.seat=integer(cp["human"],0,1);
        array(plans.at(j),2);array(sets.at(j),2);
        for (int i=0;i<2;++i) {
            const auto& plan=plans.at(j).at(i);
            const auto& pick=sets.at(j).at(i);
            array(plan,3);
            choice.tyre[i]=integer(plan.at(0),0,3);
            choice.pressure[i]=readPressure(plan.at(1));
            choice.pace[i]=integer(plan.at(2),0,2);
            const int id=choice.set[i]=pick.is_null()?-1:setIndex(pick.as_string());
            require(pick.is_null() || (id>=0 && int(compoundOf(id))==choice.tyre[i]),
                    "Selected tyre does not match its compound.");
        }
    }
    return result;
}

TimedBooking readTimed(const Json& cp,double nominal) {
    const auto& timed=cp["timed"];
    require(timed.is_object() && timed.size()==11 && timed["version"].get<int>()==1);
    require(hex(timed["state"].as_string()) && hex(timed["circuit"].as_string()));
    const bool qualifying=timed["qualifying"].as_bool();
    const auto selection=(cp["weather"].as_string()=="rain"?2:0)+qualifying;
    TimedBooking booking;
    auto& choice=booking.choice;
    choice=timedPlans(cp).at(selection);
    choice.sky=selection>=2?Sky::rain:Sky::dry;
    choice.hour=qualifying?13:9;
    if (qualifying) choice.laps=3;
    const auto& release=timed["release"];
    array(release,2);
    for (int i=0;i<2;++i) choice.release[i]=integer(release.at(i),0,qualifying?2:0);
    booking.view={integer(timed["focus"],0,5),timed["rate"].get<int>(),0,timed["overview"].as_bool()};
    (void)booking.view.save();
    const auto length=timed["ticks"].as_unsigned();
    const auto maximum=timedLimit(nominal,choice.laps);
    require(length<=maximum,"Invalid original timed session clock.");
    const auto& rows=timed["inputs"].as_array();
    require(rows.size()<=length);
    for (const auto& row:rows) {
        array(row,4);
        Input input{number(row.at(1),0,1),number(row.at(2),0,1),number(row.at(3),-1,1)};
        input.automatic=false;
        require(choice.seat || (!input.gas && !input.brake && !input.steer));
        const auto count=row.at(0).as_unsigned();
        require(count>0 && count<=length-booking.input.size());
        if (!booking.input.frames().empty()) {
            const auto& last=booking.input.frames().back().input;
            require(input.gas!=last.gas || input.brake!=last.brake || input.steer!=last.steer);
        }
        booking.input.push(input,count);
    }
    require(booking.input.size()==length,"The original driving input stream is incomplete.");
    const auto& orders=timed["orders"].as_array();
    require(orders.size()<=199999 && orders.size()<=6*maximum+1024);
    std::uint64_t last=0;
    for (const auto& order:orders) {
        array(order,4);
        const auto tick=order.at(0).as_unsigned();
        const auto name=order.at(1).as_string();
        const auto action=std::ranges::find(timedCommands,name,&TimedCommand::name);
        require(last<=tick && tick<=length && action!=std::end(timedCommands));
        const auto seat=static_cast<std::size_t>(integer(order.at(2),0,1));
        const auto value=integer(order.at(3),action->low,action->high);
        require((name!="shift" || (choice.seat==seat && value)) && (name!="pace" || choice.seat!=seat) &&
                (name!="bite" || value%5==0));
        booking.orders.push_back({tick,action->command,seat,value,true});
        last=tick;
    }
    return booking;
}

Json engineBook(Json pool) {
    require(pool.is_object() && pool.size()>=5 && pool.size()<=7);
    const auto& units=pool["units"];
    array(units,6);
    for (const auto key:{"fitted","modes"}) array(pool[key],6);
    for (const auto key:{"minutes","funds"}) array(pool[key],3);
    std::vector<std::string> serials;
    for (int seat=0;seat<6;++seat) {
        const auto& row=units.at(seat);
        array(row,3);
        (void)integer(pool["fitted"].at(seat),0,2);
        (void)integer(pool["modes"].at(seat),0,3);
        for (const auto& unit:row.as_array()) {
            const auto serial=unit["serial"].as_string();
            require(!serial.empty() && serial.size()<=32 && std::ranges::find(serials,serial)==serials.end());
            serials.push_back(serial);
            (void)factory::detail::readUnit(unit);
        }
    }
    if (const auto* trims=pool.find("trims")) {
        array(*trims,6);
        for (const auto& row:trims->as_array()) {
            array(row,2);
            for (const auto& v:row.as_array()) (void)integer(v,-2,2);
        }
    }
    if (const auto* away=pool.find("away")) {
        require(away->as_array().size()<=12);
        for (const auto& value:away->as_array()) {
            require(std::ranges::find(serials,value.as_string())!=serials.end());
            for (int seat=0;seat<6;++seat)
                require(units.at(seat).at(pool["fitted"].at(seat).get<unsigned>())["serial"]!=value);
        }
    }
    for (int team=0;team<3;++team) {
        (void)integer(pool["funds"].at(team),0,10000000);
        (void)integer(pool["minutes"].at(team),0,100000);
    }
    return pool;
}

void advance(journal::Recording& result,const TimedBooking& data,std::stop_token stop) {
    result.view=data.view;
    result.start(data.choice);
    std::size_t next=0;
    auto issue=[&] {
        while (next<data.orders.size() && data.orders[next].time==result.inputs().size()) {
            const auto& order=data.orders[next++];
            if (order.command==Command::order) {
                auto change=result.weekend().report().orders.at(order.seat);
                change.pace=order.value.get<int>();
                require(result.act(order.command,order.seat,journal::orders(change)),
                        "The native driver did not accept a recorded pace order.");
            } else {
                const bool accepted=result.act(order.command,order.seat,order.value);
                require(accepted || order.command==Command::shift,
                        "The native car did not accept a recorded driving order.");
            }
        }
    };
    for (const auto& frame:data.input.frames()) {
        for (std::uint64_t tick=0;tick<frame.length;++tick) {
            if (!(result.inputs().size()%64) && stop.stop_requested())
                throw std::runtime_error("Reopening the original timed session was cancelled.");
            require(!result.weekend().done(),"The native timed session ended before the original saved clock.");
            issue();
            result.step(frame.input);
        }
    }
    require(!result.weekend().done(),"The native timed session ended at the original saved clock.");
    issue();
    require(next==data.orders.size() && result.inputs().size()==data.input.size());
}
} // namespace

Kind kind(const career::SessionSpec& entry) {
    const auto& cp=entry.checkpoint;
    if (cp.is_null() || journal::native(cp)) return Kind::none;
    if (!cp.is_object()) return Kind::unsupported;
    const auto unattended=unattendedKind(cp);
    if (unattended=="race" || unattended=="heat") return Kind::race;
    if (unattended=="qualifying") return Kind::qualifying;
    if (cp.contains("race")) return Kind::race;
    if (const auto* timed=cp.find("timed")) {
        const auto* qualifying=timed->find("qualifying");
        if (qualifying && qualifying->is_bool())
            return qualifying->as_bool() ? Kind::qualifying : Kind::practice;
    }
    if (!cp.contains("timed") && !cp.contains("state") && !cp.contains("check") &&
        !cp.contains("focus") && !cp.contains("overview") && !cp.contains("kind") &&
        cp.contains("session_plans") && cp.contains("allocation") &&
        cp.contains("strategy") && cp.contains("round") && cp.contains("surface")) return Kind::desk;
    return Kind::unsupported;
}

std::optional<SupportContinuation> supportContinuation(const career::SessionSpec& entry) {
    if (entry.kind==career::SessionKind::Championship) return {};
    if (journal::native(entry.checkpoint)) {
        const auto* origin=entry.checkpoint.find("origin");
        if (!origin || origin->value("kind","")!="legacy-heat") return {};
        journal::check(entry);
        require(origin->size()==3 && origin->at("version").get<int>()==1);
        const auto& source=origin->at("baseline")["heat"];
        checkHeat(entry,source);
        return supportAfter(source["after"]);
    }
    if (unattendedKind(entry.checkpoint)!="heat") return {};
    const auto& source=detail::delegated(entry.checkpoint);
    checkHeat(entry,source);
    return supportAfter(source["after"]);
}

void check(const career::SessionSpec& entry) {
    const auto& checkpoint=entry.checkpoint;
    if (checkpoint.is_null() || journal::native(checkpoint)) return;
    if (checkpoint.contains("check") || checkpoint.contains("state")) {
        const auto& state=detail::delegated(checkpoint);
        require(state["seed"].get<unsigned>()==entry.seed && hex(state["circuit"].as_string()),
                "The original unattended checkpoint belongs to a different round.");
        const auto& stage=state["kind"].as_string();
        if (stage=="heat") checkHeat(entry,state);
        else {
            require(entry.kind==career::SessionKind::Championship && (stage=="race" || stage=="qualifying"),
                    "The original unattended checkpoint belongs to a different race format.");
            if (stage=="race") detail::checkRaceIncidents(state["race"]);
        }
        return;
    }
    const auto type=kind(entry);
    if (type==Kind::desk) {
        require(entry.kind==career::SessionKind::Championship,"A weekend plan belongs to a championship round.");
        checkRound(entry,checkpoint);
        (void)timedPlans(checkpoint);
        const auto plan=detail::deskPlan(checkpoint,entry.laps);
        if (checkpoint.contains("era") && !entry.rules.refuelling) {
            for (int i=0;i<2;++i) for (const auto& stop:plan.strategy.plans[i])
                require(stop.fuel==(stop.lap==0 ? 30 : 0),"The weekend uses refuelling outside the rules.");
        }
        const int attempt=integer(checkpoint["attempt"],0,100000);
        array(checkpoint["learned"],6);
        for (const auto& laps:checkpoint["learned"].as_array()) (void)integer(laps,0,attempt*10);
        for (const auto sky:{"dry","rain"}) {
            array(checkpoint["bests"][sky],6);
            array(checkpoint["best_setups"][sky],6);
        }
        (void)engineBook(checkpoint["engine_pool"]);
        const auto stock=Allocation::load(checkpoint["allocation"]);
        require(std::ranges::all_of(stock.fitted,[](auto set){return set==-1;}));
        if (const auto* grid=checkpoint.find("grid")) (void)detail::deskGrid(*grid,entry.seed,stock);
    } else if (type==Kind::practice || type==Kind::qualifying) {
        checkRound(entry,checkpoint);
        (void)readTimed(checkpoint,3600);
    } else if (type==Kind::race) {
        checkRound(entry,checkpoint);
        const auto& event=checkpoint["race"]["event"];
        require(event.at(3).get<unsigned>()==entry.seed && event.at(4).get<int>()==entry.laps,
                "The original race checkpoint belongs to a different round.");
        detail::checkRaceIncidents(checkpoint["race"]);
    }
}

void Anchor::apply(Weekend& w,const Json& origin) {
    require(!w.started() && origin.is_object());
    require(origin.size()==3);
    const auto& cp=origin["baseline"];
    checkRound(w.spec_,cp);
    const auto& kind=origin["kind"].as_string();
    const int version=origin["version"].get<int>();
    require(version==1 || ((version==2 || version==3) && kind=="legacy-race"));
    if (kind=="legacy-delegated-qualifying") {
        checkCourse(w,cp["circuit"]);
        require(hex(cp["original_state"].as_string()));
        return;
    }
    if (kind=="legacy-race") {
        race(w,cp);
        if (version>=2) {
            w.choice_.periodTiming=true;
            w.choice_.forwardBoardCrossings=version>=3;
            if (const auto* timing=cp["race"].find("period_timing");timing && !w.teamRadio()) {
                array((*timing)["pending"],2);
                for (std::size_t i=0;i<2;++i) {
                    const auto& row=(*timing)["pending"].at(i);
                    require(row.is_object());
                    if (row.empty()) continue;
                    auto order=w.report_.orders[i];
                    bool loan=false;
                    if (const auto* pace=row.find("pace")) order.pace=integer(*pace,0,2);
                    if (const auto* mix=row.find("mix")) order.mixture=integer(*mix,0,2);
                    if (const auto* oil=row.find("revs")) order.saveOil=oil->as_bool();
                    if (const auto* tactic=row.find("tactic")) {
                        array(*tactic,2);
                        constexpr std::array choices{"race","hold","yield","defend"};
                        const auto key=std::ranges::find(choices,tactic->at(0).as_string());
                        require(key!=choices.end(),"Unknown original pit-board tactic.");
                        order.tactic=static_cast<drivers::Tactic>(key-choices.begin());
                        loan=tactic->at(1).as_bool();
                    }
                    auto fields=Weekend::BoardOrder::all;
                    if (version>=3) {
                        fields=unsigned(row.contains("pace")) | unsigned(row.contains("mix"))<<1 |
                            unsigned(row.contains("tactic"))<<2 | unsigned(row.contains("revs"))<<3;
                    }
                    if (fields) w.boardOrders_[i]=Weekend::BoardOrder{order,loan,fields};
                }
            }
        }
        return;
    }
    if (kind=="legacy-heat") {
        checkCourse(w,cp["circuit"]);
        checkHeat(w.spec_,cp["heat"]);
        race(w,cp);
        return;
    }
    const bool desk=kind=="legacy-desk";
    require(desk || kind=="legacy-timed");
    if (!desk) checkCourse(w,cp["circuit"]);
    const auto attempt=integer(cp["attempt"],0,100000);
    if (desk) w.physical_.setup["legacy_attempt"]=attempt;
    else if (!cp["qualifying"].as_bool()) w.legacyTimedSeed_=w.spec_.seed^(0x7000u+static_cast<unsigned>(attempt));
    w.stock_=Allocation::load(cp["allocation"]);
    require(std::ranges::all_of(w.stock_.fitted,[](auto set){return set==-1;}));
    w.surface_=cp["surface"];
    Environment verification(w.venue_->course.physics->circuit,Forecast(Sky::dry,w.spec_.seed,w.spec_.laps,w.venue_->nominal));
    verification.loadSurface(w.surface_);
    w.physical_.setup["factory"]["engines"]=engineBook(cp["engine_pool"]);
    array(cp["learned"],6);
    for (int i=0;i<6;++i) w.learned_[i]=integer(cp["learned"].at(i),0,10*attempt);
    if (const auto* training=cp.find("training")) {
        array(*training,6);
        for (int i=0;i<6;++i) {
            auto profile=drivers::Learning::load(training->at(i));
            if (!desk) require(profile.save()["context"].get<int>()==0 &&
                    !profile.pending(false).ticks && !profile.pending(true).ticks,
                    "Original timed session learning must be from before the run.");
            w.learning_[i]=std::move(profile);
        }
    }
    const auto& bests=cp["bests"];
    require(bests.is_object() && bests.size()==2);
    for (const auto sky:{"dry","rain"}) {
        const auto& times=bests[sky];
        array(times,6);
        RunReport report{Run::practice};
        report.finished=true;
        bool hasTime=false;
        for (int i=0;i<6;++i) {
            if (times.at(i).is_null()) continue;
            require(attempt>0 && w.learned_[i]>0);
            auto& timing=report.timing[i];
            timing.state=ClockState::done;
            timing.best=number(times.at(i),tickSeconds,86400.);
            timing.laps.push_back(timing.best);
            hasTime=true;
        }
        if (hasTime) {
            report.order=timingOrder(report.timing,w.spec_.seed);
            w.preceding_.push_back(std::move(report));
        }
    }
    if (desk) restoreDesk(w,cp);
}

void Anchor::restoreDesk(Weekend& w,const Json& cp) {
    auto& physical=w.physical_;
    auto& setup=physical.setup;
    equipment::restore(physical,cp);
    if (const auto* bodies=cp.find("fitness_setup")) {
        array(*bodies,6);
        constexpr std::array fields{"size","auto","arms","legs","neck","fatigue","core","deficit"};
        for (int i=0;i<6;++i) {
            const auto& row=bodies->at(i);
            array(row,fields.size());
            auto state=w.bodies_[i].save();
            for (std::size_t j=0;j<fields.size();++j) state[fields[j]]=row.at(j);
            w.bodies_[i]=DriverCondition::load(state,w.spec_.grid[i].name,w.spec_.rules.year);
        }
    }
    if (const auto* minds=cp.find("mind_setup")) {
        office::DriverSession verify(physical,false,false);
        verify.carryFrom(*minds);
        setup["legacy_minds"]=*minds;
    }
    if (const auto* politics=cp.find("politics"); politics && setup.contains("office") &&
        setup["office"].contains("politics")) {
        for (const auto key:{"satisfaction","target","due","reply"}) {
            const auto& pair=politics->at(key);
            array(pair,2);
            for (const auto& value:pair.as_array()) {
                if (std::string_view(key)=="satisfaction") (void)number(value,0.,100.);
                else if (std::string_view(key)=="reply") require(value.is_string() && value.as_string().size()<=128);
                else (void)integer(value,-1,100000);
            }
            setup["office"]["politics"][key]=pair;
        }
    }
    const auto& best=cp["best_setups"];
    for (const auto weather:{"dry","rain"}) {
        const auto& records=best[weather];
        array(records,6);
        for (int i=0;i<6;++i) {
            const auto& seconds=cp["bests"][weather].at(i);
            const auto& tyres=records.at(i);
            require(tyres.is_null()==seconds.is_null());
            if (seconds.is_null()) continue;
            array(tyres,2);
            (void)integer(tyres.at(0),0,3);(void)readPressure(tyres.at(1));
            if (i>=2) continue;
            auto sheet=Json::object({{"seconds",seconds},{"tyres",tyres}});
            constexpr std::array keys{"suspension","brake_setup","gear_setup"};
            constexpr std::array sources{"best_suspensions","best_brakes","best_gears"};
            for (int j=0;j<3;++j) {
                sheet[keys[j]]=nullptr;
                const auto* group=cp.find(sources[j]);
                if (!group || !group->contains(weather)) continue;
                const auto& pair=group->at(weather);
                array(pair,2);
                if (!pair.at(i).is_null()) {
                    factory::detail::validateGarage(Json::object({{keys[j],pair}}),physical.rules.year);
                    sheet[keys[j]]=pair.at(i);
                }
            }
            const bool wet=std::string_view(weather)=="rain";
            setup["practice_sheets"][wet?(i?"wet_08":"wet_07"):(i?"dry_08":"dry_07")]=std::move(sheet);
        }
    }
    if (const auto* savedGrid=cp.find("grid")) {
        auto report=detail::deskGrid(*savedGrid,w.spec_.seed,w.stock_);
        if (const auto* pool=savedGrid->find("engine_pool")) (void)engineBook(*pool);
        w.result_.qualified=true;
        w.result_.grid=report.order;
        for (int i=0;i<6;++i) w.result_.qualifying[i]=report.timing[i].best;
        w.report_=report;
        w.preceding_.push_back(std::move(report));
    }
}

journal::Recording resume(career::SessionSpec entry,Venue venue,DriverModel model,std::stop_token stop) {
    if (stop.stop_requested()) throw std::runtime_error("Reopening the original session was cancelled.");
    const auto format=kind(entry);
    require(format==Kind::practice || format==Kind::qualifying || format==Kind::race || format==Kind::desk,
            "This original checkpoint cannot yet be reopened by the native simulation.");
    require(venue && venue->course.physics && venue->course.physics->circuit);
    const auto unattended=unattendedKind(entry.checkpoint);
    if (unattended=="heat") {
        const auto& source=detail::delegated(entry.checkpoint);
        checkHeat(entry,source);
        const auto& course=source["circuit"].as_string();
        require(hex(course) && venue->course.physics->circuit->matchesLearningKey(course),
                "The unattended heat needs its original circuit.");
        auto baseline=Json::object({{"round",entry.round+1},{"seed",entry.seed},{"track",entry.track},
                                    {"circuit",course},{"heat",source}});
        const auto origin=Json::object({{"version",1},{"kind","legacy-heat"},{"baseline",std::move(baseline)}});
        journal::Recording result(std::move(entry),std::move(venue),std::move(model),origin);
        result.view.overview=true;
        return result;
    }
    require(entry.kind==career::SessionKind::Championship);
    if (format==Kind::desk) {
        check(entry);
        const auto& data=entry.checkpoint;
        auto presets=std::make_unique<journal::Recording::Presets>(timedPlans(data));
        const bool rain=data["weather"].as_string()=="rain";
        auto choice=detail::deskPlan(data,entry.laps);
        const bool grid=data.contains("grid");
        if (grid) choice.laps=entry.laps;
        else {
            auto& selected=presets->at(rain?2:0);
            selected.strategy=choice.strategy;
            selected.launch=choice.launch;
            selected.formation=choice.formation;
            selected.hour=choice.hour;
            choice=selected;
        }
        auto origin=Json::object({{"version",1},{"kind","legacy-desk"},{"baseline",data}});
        journal::Recording result(std::move(entry),std::move(venue),std::move(model),origin);
        if (!grid) result.timedPresets=std::move(presets);
        result.draft=journal::Recording::Draft{std::move(choice),rain};
        return result;
    }
    if (!unattended.empty()) {
        const auto& source=detail::delegated(entry.checkpoint);
        const auto& course=source["circuit"].as_string();
        require(source["seed"].get<unsigned>()==entry.seed && hex(course) &&
                venue->course.physics->circuit->matchesLearningKey(course),"The unattended session needs its original round and circuit.");
        const bool multiple=source["multiple"].as_bool();
        auto baseline=Json::object({{"round",entry.round+1},{"seed",entry.seed},{"track",entry.track},
                                    {"circuit",course},{"multiple",multiple}});
        if (format==Kind::race) {
            require(source.size()==6);
            const auto& grid=source["grid"];
            const auto& race=source["race"];
            require(grid.is_object() && grid.size()==6 &&
                    race["training"]["route"]["circuit"].as_string()==course);
            baseline["grid"]=grid;
            baseline["race"]=race;
            baseline["allocation"]=grid["stock"];
            baseline["surface"]=race["surface"];
            baseline["start_hour"]=race["climate"]["start"];
            baseline["learned"]=Json::array(Json::Array(6,0));
            baseline["attempt"]=0;
            baseline["focus"]=0;
            baseline["overview"]=true;
            baseline["delegated"]=true;
            entry.checkpoint=std::move(baseline);
        } else {
            require(source.size()==6 && hex(source["fingerprint"].as_string()));
            const auto count=source["ticks"].as_unsigned();
            require(count<=timedLimit(venue->nominal,3));
            baseline["original_state"]=source["fingerprint"];
            const auto origin=Json::object({{"version",1},{"kind","legacy-delegated-qualifying"},{"baseline",std::move(baseline)}});
            journal::Recording result(std::move(entry),std::move(venue),std::move(model),origin);
            TimedBooking booking;
            booking.choice.run=Run::qualifying;
            booking.choice.strategy.delegate=true;
            if (count) booking.input.push({},count);
            advance(result,booking,stop);
            return result;
        }
    }
    const auto& cp=entry.checkpoint;
    checkRound(entry,cp);
    if (format==Kind::race) {
        if (stop.stop_requested()) throw std::runtime_error("Reopening the original race was cancelled.");
        const auto origin=Json::object({{"version",3},{"kind","legacy-race"},{"baseline",cp}});
        const journal::View view{integer(cp["focus"],0,5),1,0,cp["overview"].as_bool()};
        auto result=journal::Recording(std::move(entry),std::move(venue),std::move(model),origin);
        result.view=view;
        return result;
    }
    require(!cp.contains("grid") && !cp.contains("race"));
    const auto data=readTimed(cp,venue->nominal);
    const auto& timed=cp["timed"];
    Json baseline=Json::object({{"round",cp["round"]},{"seed",cp["seed"]},{"track",cp["track"]},
        {"circuit",timed["circuit"]},{"qualifying",timed["qualifying"]},{"attempt",cp["attempt"]},
        {"allocation",cp["allocation"]},{"engine_pool",cp["engine_pool"]},{"surface",cp["surface"]},
        {"learned",cp["learned"]},{"bests",cp["bests"]},{"original_state",timed["state"]}});
    if (const auto* training=cp.find("training")) baseline["training"]=*training;
    for (const auto key:{"legacy_formula","legacy_ground","era","brake_setup","gear_setup","suspension","ground","suppliers"})
        if (const auto* value=cp.find(key)) baseline[key]=*value;
    const auto source=Json::object({{"version",1},{"kind","legacy-timed"},{"baseline",std::move(baseline)}});
    journal::Recording result(std::move(entry),std::move(venue),std::move(model),source);
    advance(result,data,stop);
    return result;
}
} // namespace df::legacy
