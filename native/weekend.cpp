#include "weekend.hpp"
#include "equipment.hpp"
#include "factory.hpp"
#include "office.hpp"
#include "federation.hpp"
#include <algorithm>
#include <cmath>
#include <limits>
#include <tuple>

namespace df {
namespace {
using career::Positions;
using Tactic=drivers::Tactic;
using Role=factory::SessionRole;
constexpr double infinity=std::numeric_limits<double>::infinity();
void require(bool valid,const char* message) {if (!valid) throw std::invalid_argument(message);}
Sky skyFor(std::string_view mode) {
    auto it=std::ranges::find(weatherNames,mode);
    require(it!=weatherNames.end(),"Unknown race weather.");return Sky(it-weatherNames.begin());
}
Role role(Run mode) {return mode==Run::practice ? Role::practice : mode==Run::qualifying ? Role::qualifying : Role::race;}
void prepareTrialFaults(Race& race) {
    auto& first=race.vehicle(0);
    auto& second=race.vehicle(1);
    auto& plug=first.engine.state.ignition.plugs[3];
    plug.wear=std::max(.93,plug.wear);
    plug.fouling=std::max(.62,plug.fouling);
    auto& electrics=first.engine.state.electrical;
    electrics.belt=electrics.slip=1.;
    electrics.charge=.2;
    electrics.voltage=12.12-.8*(1.-electrics.health);
    electrics.warning=ElectricalWarning::brokenBelt;
    first.rack.wear=std::max(.78,first.rack.wear);
    if (std::abs(first.rack.bent)<.24) first.rack.bent=.24;
    auto& pump=second.engine.state.delivery;
    pump.wear=std::max(.88,pump.wear);
    auto& lines=second.engine.state.hydraulics;
    lines.fluid=std::min(.64,lines.fluid);
    second.engine.hydraulicImpact(HydraulicImpact::side,std::max(0.,(.56-lines.leak)/.94));
}
}
int Timing::valid() const {return int(std::ranges::count_if(laps,[](auto t){return t.has_value();}));}
Positions startingOrder(unsigned seed) {
    auto p=career::carOrder;RandomStream(seed).shuffle(p);return p;
}
Positions timingOrder(const std::array<Timing,6>& times,unsigned seed) {
    auto rank=startingOrder(seed);
    std::array<std::vector<double>,6> valid;
    for (int i=0;i<6;++i) {
        for (auto lap:times[i].laps) if (lap) valid[i].push_back(*lap);
        std::ranges::sort(valid[i]);valid[i].push_back(infinity);
    }
    std::stable_sort(rank.begin(),rank.end(),[&](int x,int y){return valid[x]<valid[y];});
    return rank;
}
Weekend::Weekend(career::SessionSpec spec,Venue venue,DriverModel model)
    :Weekend(std::move(spec),std::move(venue),std::move(model),true) {}

Weekend::Weekend(career::SessionSpec spec,Venue venue,DriverModel model,bool carryEquipment,DriverRng rng)
    :spec_(std::move(spec)),physical_(spec_),model_(std::move(model)),venue_(std::move(venue)),rng_(spec_.seed),
     equipmentCarry_(carryEquipment && spec_.kind==career::SessionKind::Championship),driverRng_(rng) {
    require(venue_ && venue_->course.physics && venue_->plan && model_ && spec_.laps>0 && spec_.laps<=50,
            "A weekend needs a surveyed circuit, driver networks and race distance.");
    const bool personal=!spec_.entry.is_null() || spec_.kind!=career::SessionKind::Championship ||
        std::ranges::any_of(spec_.grid,[](const auto& car){return !car.learning.is_null();});
    for (int i=0;i<6;++i) {
        if (personal) learning_[i]=drivers::Learning::load(spec_.grid[i].learning);
        bodies_[i]=DriverCondition(spec_.grid[i].name,spec_.rules.year);
    }
    if (const auto* initial=spec_.setup.find("driver_lab_body");initial && !initial->is_null())
        bodies_[0]=DriverCondition::load(*initial,spec_.grid[0].name,spec_.rules.year);
    if (spec_.kind==career::SessionKind::Championship) mind_=std::make_unique<office::DriverSession>(spec_);
    result_.grid=startingOrder(spec_.seed);
    result_.completed=false;
    result_.hardware=Json::object();
}
void Weekend::setupRace(RaceSettings& settings,const Forecast& forecast) {
    auto plan=choice_.strategy;
    if (auto p=spec_.setup.find("mechanics");p && !p->is_null() && !plan.crew) plan.crew=Mechanics::load(*p);
    lane_=PitLane{};
    lane_.mandatoryStop=spec_.setup.value("mandatory_stop",false);
    fit_=lane_.grid(plan,stock_,forecast,spec_.laps,spec_.seed,settings.entries);
    const auto* trims=physical_.setup.find("combustion_trims");
    if (trims) for (std::size_t i=0;i<2;++i) {
        auto& entry=settings.entries[i];
        if (trims->at(i).is_null() || !plan.plans[i].empty() || !entry.spec.rules.refuelling) continue;
        auto& stops=lane_.plans[i];
        const double boost=entry.spec.turbo?entry.spec.turbo->boost:0.;
        const auto multiplier=fuelCalibration(entry.engine);
        for (std::size_t j=0;j<stops.size();++j) {
            const int next=j+1<stops.size()?stops[j+1].lap:spec_.laps;
            stops[j].fuel=fuelLoad(next-stops[j].lap,boost,entry.engine.fuelMap,multiplier);
        }
        entry.engine.startingFuel=stops.front().fuel;
    }
    lane_.afterRepair=[this](std::size_t i,Vehicle& v,Health& h){factory::applyService(physical_,i,v,h);};
    report_.grid=result_.grid;
    report_.order=result_.grid;
    for (auto i:report_.grid) settings.grid.push_back(7+i);
    for (int i=0;i<6;++i) {
        report_.timing[i].state=ClockState::fly;
        report_.timing[i].released=0;
        report_.orders[i].mixture=settings.entries[i].engine.fuelMap;
        report_.orders[i].saveOil=settings.entries[i].engine.oilSave;
    }
    countdown_=360;
}
void Weekend::setupTimed(RaceSettings& settings,const Forecast& forecast) {
    bool q=choice_.run==Run::qualifying;
    const bool wet=forecast.wetStart;
    auto prior=startingOrder(settings.seed);
    std::vector<int> rivals,queue;
    for (int i:prior) if (i>=2) rivals.push_back(i);
    if (q) {
        for (int window=0;window<3;++window) {
            for (int i=0;i<2;++i) if (choice_.release[i]==window) queue.push_back(i);
            if (window<2) queue.insert(queue.end(),rivals.begin()+window*2,rivals.begin()+window*2+2);
        }
    } else {
        int first=int(choice_.seat.value_or(0));
        queue={first,1-first};
        queue.insert(queue.end(),rivals.begin(),rivals.end());
    }
    require(queue.size()==6,"Choose early, normal or late departure.");
    report_.order=prior;
    std::ranges::copy(queue,report_.grid.begin());
    int fuel=int(std::ceil((choice_.laps+1)*1.25+.5));
    for (int i=0;i<6;++i) {
        auto& v=settings.entries[i];
        v.spec.rules.refuelling=true;
        int compound=wet ? 3 : q ? 2 : std::array{1,1,1,2,1,0}[i];
        if (i<2 && choice_.tyre[i]!=-1) compound=choice_.tyre[i];
        require(compound>=0 && compound<=3,"Choose a valid compound.");
        auto pressure=i<2 ? choice_.pressure[i] : !q && !wet && i==4 ? lowTyrePressure : standardTyrePressure;
        require(validPressure(pressure),"Choose valid cold tyre pressures.");
        auto& order=report_.orders[i];
        order.pace=i<2 && choice_.pace[i]!=-1 ? choice_.pace[i] : q ? 2 : 1;
        require(order.pace>=0 && order.pace<=2,"Unknown pace.");
        order.mixture=v.engine.fuelMap;
        order.saveOil=v.engine.oilSave;
        fit_[i]=timedSet(stock_,i,TyreCompound(compound),choice_.run,i<2 ? choice_.set[i] : -1,choice_.laps+1);
        v.wheels.tyres.mode=TyreMode::stint;
        v.wheels.tyres.compound=fit_[i]<0 ? TyreCompound(compound) : compoundOf(fit_[i]);
        v.wheels.tyres.coldPressure=pressure;
        v.engine.startingFuel=std::min(30.,v.spec.turbo ? std::ceil(fuel*(1+.25*v.spec.turbo->boost)) : double(fuel));
        offsets_[i].emplace(settings.seed^(0x196707+i));
    }
    for (auto i:queue) {
        settings.grid.push_back(7+i);
        if (fit_[i]>=0) queue_.push_back(i);
        else {report_.timing[i].state=ClockState::stop;report_.timing[i].reason="Tyres saved for race";}
    }
}
void Weekend::applyEquipment() {
    auto& r=*race_;
    for (std::size_t i=0;i<6;++i) {
        auto& v=r.vehicle(i);
        auto unit=factory::startingEngine(physical_,i,role(choice_.run));
        if (unit) v.engine.installEngine(*unit);
        if (const auto seat=equipment::worksSeat(physical_,i)) equipment::install(v,physical_.setup,*seat);
        if (choice_.run!=Run::race) {
            auto& w=v.wheels;
            if (fit_[i]>=0) stock_.fit(i,w,fit_[i],choice_.run,w.setup.tyres.coldPressure);
            r.drivers_[i].held=true;
            r.pack()->driver(i).active=false;
        }
    }
    if (choice_.run==Run::race) lane_.start(r,stock_,fit_);
    else release();
    for (int i=0;i<6;++i) {
        auto& v=r.vehicle(i);auto& c=r.cars[i];
        v.wheels.primeTyres(v.engine.state.fuel,r.environment()->waterAt(c.x,c.y));
    }
}
void Weekend::start(const SessionChoice& selection) {
    require(!started() || (done() && !complete()),"Finish the current session before starting another.");
    require(!qualified() || selection.run==Run::race,"Qualifying has closed. Proceed to the race.");
    require(selection.run!=Run::race || qualified() || !spec_.qualifyingRequired,"Complete qualifying before the Grand Prix.");
    require(selection.run!=Run::practice || selection.laps==1 || selection.laps==3 || selection.laps==5 || selection.laps==10,
            "Choose 1, 3, 5 or 10 practice laps.");
    require(!selection.seat || (*selection.seat<2 && selection.run!=Run::qualifying),"Only practice and races have a driving seat.");
    const bool main=selection.run==Run::race,qualifying=selection.run==Run::qualifying;
    auto sky=selection.sky.value_or(main ? skyFor(spec_.weather) : Sky::dry);
    require(main || sky==Sky::dry || sky==Sky::rain,"Timed runs use dry or steady rain.");
    require(selection.hour>=-1 && selection.hour<24,"Start hour out of range.");
    auto prevReport=report_;auto prevChoice=choice_;
    auto prevLane=std::move(lane_);
    const auto prevBoards=boardOrders_;
    auto prior=std::move(race_);
    const auto previousStock=stock_;
    try {
        choice_=selection;
        boardOrders_={};
        if (qualifying) choice_.laps=3;
        if (main) choice_.laps=spec_.laps;
        report_={};report_.run=choice_.run;
        next_=0;queue_.clear();countdown_=0;scatter_={};gate_={};completed_={};lastGate_={};
        RaceSettings s;
        const auto attempt=physical_.setup.find("legacy_attempt");
        const bool originalPractice=attempt && choice_.run==Run::practice;
        const unsigned runSeed=originalPractice ? spec_.seed^(0x7000u+attempt->get<unsigned>()) :
                               main?spec_.seed:legacyTimedSeed_.value_or(spec_.seed);
        s.seed=runSeed;s.variationSeed=runSeed;s.driverRng=driverRng_;s.track=venue_->course.physics;
        auto gp=std::make_shared<drivers::PackSettings>();
        gp->plan=venue_->plan;gp->launch=main;gp->paceIncludesTyres=true;
        if (learning_[0]) gp->practice=venue_->policy;
        auto mind=std::make_unique<office::DriverSession>(physical_,!main,qualifying);
        if (!mind_) if (const auto* initial=physical_.setup.find("legacy_minds")) mind->carryFrom(*initial);
        auto strategist=main ? std::make_unique<office::StrategistSession>(spec_) : nullptr;
        std::optional<federation::RaceControl> control;
        if (mind_) {
            if (prior) mind->carryFrom(mind_->carryForward());
            mind->carryMeetings(*mind_,main);
        }
        std::array<int,2> revisions{};
        auto weather=std::make_shared<WeatherSettings>();
        weather->sky=sky;weather->lapSeconds=venue_->nominal;weather->laps=choice_.laps+!main;
        weather->hour=choice_.hour>=0 ? choice_.hour : main ? 15 : qualifying ? 13 : 9;
        if (!surface_.is_null()) weather->surface=surface_;
        auto live=std::make_shared<LiveSettings>();
        live->allowStranded=false;live->officials=main;live->safetyCar=main && choice_.safetyCar;
        live->marshalRecovery=main && choice_.marshalRecovery;
        const bool stagedFaults=main && faultTrial();
        live->reliability=stagedFaults?Reliability::trial:spec_.reliability=="off" ? Reliability::off :
                           spec_.reliability=="trial" ? Reliability::trial : Reliability::normal;
        live->damage=main || live->reliability!=Reliability::off;
        if (const auto* safety=spec_.setup.find("safety");main && safety && !safety->is_null()) {
            control.emplace(spec_);
            int protection=safety->at("safety").get<int>(),facilities=safety->at("facilities").get<int>();
            live->medicalStop=[seed=spec_.seed,protection,facilities](std::size_t i,double when,const Strike& strike) {
                return federation::assess(i,when,strike,seed,protection,facilities)["medical"].get<int>()>0;
            };
        }
        if (auto f=spec_.setup.find("factory"); f && !f->is_null()) {
            live->batchId=f->value("batch_id",0u);live->batchRisk=f->value("batch_risk",0u);
        }
        for (int i=0;i<6;++i) {
            auto v=factory::fit(physical_,i,role(choice_.run));
            if (stagedFaults) v.engine.failures=true;
            if (i<2) {
                revisions[i]=factory::revision(physical_,i,role(choice_.run));
                if (const auto* trims=physical_.setup.find("combustion_trims");trims && !trims->at(i).is_null()) {
                    v.engine.mixtureTrim=trims->at(i).at(0).get<int>();
                    v.engine.ignitionTrim=trims->at(i).at(1).get<int>();
                }
            }
            s.entries.push_back(v);
            live->startingHealth.push_back(factory::startingHealth(physical_,i,role(choice_.run)));
            gp->assignments.push_back({spec_.grid[i].pace,1,Tactic::race,learning_[i]});
        }
        s.live=live;s.pack=gp;s.weather=weather;
        Forecast fc(sky,runSeed,weather->laps,venue_->nominal);
        if (main) setupRace(s,fc); else setupTimed(s,fc);
        race_=std::make_unique<Race>(venue_->course.nodes,6,main ? spec_.laps : 0,model_,std::move(s));
        race_->selectSeat(choice_.seat.value_or(0));
        grace_=race_->length()/6+60;
        limit_=spec_.laps*(race_->length()/6+120);
        deadline_=grace_;
        applyEquipment();
        if (stagedFaults) prepareTrialFaults(*race_);
        warmup_={};
        if (main && choice_.gridSequence) {
            prepareStarts();
            if (choice_.formation) prepareFormation(0);
        }
        revisions_=revisions;
        mind_=std::move(mind);
        strategist_=std::move(strategist);
        control_=std::move(control);
        banked_=false;
        if (prior) {
            preceding_.push_back(std::move(prevReport));
            for (auto& driver:bodies_) driver=driver.recovered();
        }
        sessionSeed_=runSeed;
        if (originalPractice) physical_.setup["legacy_attempt"]=attempt->get<unsigned>()+1u;
        legacyTimedSeed_.reset();
    } catch (...) {
        lane_=std::move(prevLane);race_=std::move(prior);stock_=previousStock;
        choice_=std::move(prevChoice);report_=std::move(prevReport);
        boardOrders_=prevBoards;
        throw;
    }
}
bool Weekend::active(std::size_t i) const {
    const auto& t=report_.timing[i];
    return t.state==ClockState::out || t.state==ClockState::fly;
}
std::array<int,2> Weekend::combustionTrims(std::size_t seat) const {
    if (started() && !done()) {
        const auto& engine=race().vehicle(seat).engine.setup();
        return {engine.mixtureTrim,engine.ignitionTrim};
    }
    const auto* trims=physical_.setup.find("combustion_trims");
    if (!trims || trims->at(seat).is_null()) return {};
    return {trims->at(seat).at(0).get<int>(),trims->at(seat).at(1).get<int>()};
}
bool Weekend::combustionTrimAvailable(std::size_t seat) const {
    if (seat>=2 || spec_.kind!=career::SessionKind::Championship || complete()) return false;
    if (!started() || done()) return true;
    const auto& car=race().cars[seat];
    return active(seat) && !car.finished && !car.retired;
}
void Weekend::setCombustionTrims(std::size_t seat,std::array<int,2> trims) {
    require(combustionTrimAvailable(seat) && std::ranges::all_of(trims,[](int n){return n>=-2 && n<=2;}),
            "Combustion trim is locked for this car.");
    const auto* stored=physical_.setup.find("combustion_trims");
    auto pair=stored?*stored:Json::array({nullptr,nullptr});
    pair.at(seat)=Json::array({trims[0],trims[1]});
    if (started() && !done()) {
        auto& engine=race().vehicle(seat).engine;
        auto settings=engine.setup();
        settings.mixtureTrim=trims[0];
        settings.ignitionTrim=trims[1];
        engine.configure(settings);
    }
    physical_.setup["combustion_trims"]=std::move(pair);
}
bool Weekend::faultTrial() const {return physical_.setup.value("diagnostic_trial",false);}
void Weekend::setFaultTrial(bool active) {
    require(spec_.kind==career::SessionKind::Championship && (!started() || done()) && !complete(),
            "Choose Fault Trial before the race.");
    physical_.setup["diagnostic_trial"]=active;
}
void Weekend::serviceIgnition(std::size_t seat,factory::IgnitionWork work) {
    require(spec_.kind==career::SessionKind::Championship && (!started() || done()) && !complete(),
            "Ignition workshop service is available between runs.");
    factory::serviceIgnitionWorkshop(physical_,seat,work,started()?&race():nullptr);
}
bool Weekend::canRetireCar(std::size_t seat) const {
    return spec_.kind==career::SessionKind::Championship && seat<2 && started() && !done() && report_.run==Run::race &&
           race().elapsed>0. && !lane_.visits[seat] && !race().cars[seat].finished && !race().cars[seat].retired;
}
bool Weekend::retireCar(std::size_t seat) {
    if (!canRetireCar(seat)) return false;
    if (choice_.seat==seat) setSeat({});
    constexpr auto reason="Team withdrawal";
    race().live()->retire(race(),seat,reason);
    report_.timing[seat].state=ClockState::stop;
    report_.timing[seat].reason=reason;
    return true;
}
void Weekend::reserve(std::size_t i,int id,Run run) {
    require((!started() || done()) && !complete() && i<2,"The tyre store is closed.");
    stock_.reserve(i,id,run);
}
bool Weekend::order(std::size_t i,const DriverOrder& change,bool loan) {
    require(i<2 && started() && !done() && change.pace>=0 && change.pace<3 && change.mixture>=0 && change.mixture<3
            && unsigned(change.tactic)<4,"Invalid driving order.");
    if (!teamRadio() && !countdown_ && !forming()) {
        if (!canPostBoard(i) ||
            (choice_.seat==i && (loan || change.tactic!=report_.orders[i].tactic ||
                                 change.pace!=report_.orders[i].pace))) return false;
        if (!loan && change==report_.orders[i]) boardOrders_[i].reset();
        else boardOrders_[i]=BoardOrder{change,loan};
        return true;
    }
    return applyOrder(i,change,loan);
}
bool Weekend::canPostBoard(std::size_t i) const {
    return active(i) && !race_->cars[i].retired && !race_->cars[i].finished;
}
DriverOrder Weekend::BoardOrder::appliedTo(DriverOrder current) const {
    if (fields & (1u<<unsigned(OrderField::pace))) current.pace=order.pace;
    if (fields & (1u<<unsigned(OrderField::mixture))) current.mixture=order.mixture;
    if (fields & (1u<<unsigned(OrderField::tactic))) current.tactic=order.tactic;
    if (fields & (1u<<unsigned(OrderField::oil))) current.saveOil=order.saveOil;
    return current;
}
bool Weekend::order(std::size_t i,OrderField field,int value,bool loan) {
    const int limit=field==OrderField::tactic?3:field==OrderField::oil?1:2;
    require(i<2 && started() && !done() && unsigned(field)<=unsigned(OrderField::oil) && value>=0 && value<=limit &&
            (!loan || (field==OrderField::tactic && value==int(Tactic::yield))),"Invalid driving order.");
    const auto current=report_.orders[i];
    auto change=requestedOrder(i);
    switch (field) {
    case OrderField::pace: change.pace=value;break;
    case OrderField::mixture: change.mixture=value;break;
    case OrderField::tactic: change.tactic=Tactic(value);break;
    case OrderField::oil: change.saveOil=value!=0;break;
    }
    if (teamRadio() || countdown_ || forming()) return applyOrder(i,change,loan);
    if (!canPostBoard(i) || (choice_.seat==i && (field==OrderField::tactic || field==OrderField::pace))) return false;

    // A new single-field order can opt a resumed session into the corrected
    // line rule. Its recorded action makes the switch at the same tick on replay.
    choice_.forwardBoardCrossings=true;
    auto& queued=boardOrders_[i];
    if (!queued) queued=BoardOrder{current,false,0};
    const auto bit=1u<<unsigned(field);
    auto revision=BoardOrder{change,loan,bit};
    const auto differs=loan || revision.appliedTo(current)!=current;
    queued->fields=differs?queued->fields|bit:queued->fields&~bit;
    queued->order=revision.appliedTo(queued->order);
    if (field==OrderField::tactic) queued->loan=loan;
    if (!queued->fields) queued.reset();
    return true;
}
bool Weekend::applyOrder(std::size_t i,const DriverOrder& change,bool loan) {
    if (loan || change.tactic!=report_.orders[i].tactic) {
        require(report_.run==Run::race,"Tactical orders require a race.");
        if (choice_.seat==i) return false;
        if (mind_->enabled() && !mind_->order(*race_,i,change.tactic,loan)) return false;
        if (change.tactic==Tactic::yield || change.tactic==Tactic::hold)
            report_.orders[1-i].tactic=race_->pack()->driver(1-i).team.tactic;
    }
    auto& v=race_->vehicle(i);
    auto setup=v.engine.setup();
    setup.fuelMap=change.mixture;setup.oilSave=change.saveOil;
    v.engine.configure(setup);
    report_.orders[i]=change;
    return true;
}
void Weekend::setSeat(std::optional<std::size_t> seat) {
    require(started() && !done() && (!seat || (*seat<2 && report_.run!=Run::qualifying)),"Invalid player seat.");
    choice_.seat=seat;race_->selectSeat(seat.value_or(0));
}
void Weekend::strategy(std::size_t i,Strategy plan) {
    require(started() && !done() && report_.run==Run::race,"Pit changes require a live race.");
    lane_.schedule(*race_,stock_,i,std::move(plan));
}
void Weekend::swapRaceEngineers() {
    require(!started() && spec_.setup.value("driver_lab","")=="engineers","Swap engineers before the laboratory weekend starts.");
    auto& engineers=physical_.setup["office"]["engineers"];
    auto first=engineers.at(1),second=engineers.at(0);
    const bool original=first["uid"].get<int>()==0;
    office::pairRaceEngineer(first,original?.91:.46);
    office::pairRaceEngineer(second,original?.32:.57);
    engineers=Json::array({std::move(first),std::move(second)});
}
void Weekend::lean(std::size_t i) {
    auto& command=report_.orders.at(i);
    command.pace=command.mixture=0;
    auto& engine=race_->vehicle(i).engine;
    auto setup=engine.setup();setup.fuelMap=0;
    engine.configure(setup);
}
std::optional<office::StrategyAdvice> Weekend::advice(std::size_t i) const {
    if (done() || !strategist_) return {};
    return strategist_->advice(*race_,lane_,stock_,i);
}
bool Weekend::acceptAdvice(std::size_t i) {
    return !done() && strategist_ && strategist_->accept(*race_,lane_,stock_,i,[this](std::size_t seat){lean(seat);});
}
bool Weekend::raceControl(federation::RaceAction action) {
    return control_ && !done() && !countdown_ && control_->act(*race_,action);
}
const career::Classification& Weekend::result() const {
    if (!complete()) throw std::logic_error("Race in progress.");
    return result_;
}
} // namespace df
