#include "factory.hpp"
#include "track_probe.hpp"
#include <iostream>

namespace {
using namespace df;
using namespace df::career;

void check(bool condition,std::string_view message) {
    if (!condition) throw std::runtime_error(std::string(message));
}

void close(double actual,double expected,double tolerance,std::string_view message) {
    if (std::abs(actual-expected)>tolerance)
        throw std::runtime_error(std::string(message)+" ("+std::to_string(actual)+" vs "+std::to_string(expected)+")");
}

void reject(Career& book,const auto& command,std::string_view message) {
    const auto before=book.document();
    bool refused=false;
    try {command();} catch (const std::exception&) {refused=true;}
    check(refused,message);
    check(book.document()==before,"An invalid engineering operation modified the career.");
}

Career quick() {
    auto options=defaultsFor(Mode::Quick);
    options.seed=331;
    options.laps=1;
    options.weather="dry";
    options.reliability="off";
    return Career::create(options);
}

void registerTeam(Career& book) {
    for (int seat=0;seat<2;++seat) {
        const auto roster=book.roster();
        if (std::ranges::any_of(roster,[&](const Driver& driver) {return driver.seat==seat;})) continue;
        const auto next=std::ranges::min_element(roster,{},[](const Driver& driver) {return driver.seat?1000:driver.asking;});
        check(next!=roster.end() && !next->seat,"No free driver for a factory fixture.");
        const auto offer=book.quote(seat,next->id,next->asking,0,1);
        check(book.sign(seat,next->id,offer.counter,0,1).accepted,"Factory fixture driver could not sign.");
    }
    book.registerSeason();
}

// Deterministic ledger fixtures reach winter transitions. The live regression
// below also submits real race and component telemetry through Career.
void finish(Career& book) {
    const auto spec=book.nextSession();
    check(spec.has_value(),"Missing registered Grand Prix.");
    Classification result;
    result.qualified=spec->qualifyingRequired;
    result.clocks=6600;
    result.laps.fill(spec->laps);
    for (std::size_t i=0;i<gridSize;++i) {
        result.finish[i]=53.+double(i);
        if (spec->qualifyingRequired) result.qualifying[i]=51.+double(i);
    }
    if (spec->kind==SessionKind::Championship) result.fastest=std::pair(0,52.);
    book.submit(*spec,result);
}

void workforce() {
    auto book=quick();
    const auto available=book.available();
    const auto hire=factory::workforcePlan(book,factory::Workforce::hire,2,2);
    check(hire.cost==10 && hire.annual==18 && hire.issue.empty(),"Incorrect hiring quote.");
    factory::manage(book,factory::Workforce::hire,2,2);
    factory::manage(book,factory::Workforce::upgrade,0);
    check(book.available()==available-46 && book.funds()==303,"Factory payroll was not reserved correctly.");
    registerTeam(book);
    const auto initial=factory::fit(*book.nextSession(),0).spec.powerWatts;
    factory::develop(book,"engine");
    check(factory::readyRound(book,"engine")==2,"A senior engineer did not speed up delivery.");
    check(factory::fit(*book.nextSession(),0).spec.powerWatts==initial,"A queued upgrade changed the opening car.");
    reject(book,[&]{factory::develop(book,"engine","fast");},"Concurrent work occupied one department twice.");
    reject(book,[&]{factory::manage(book,factory::Workforce::dismiss,2,2);},"Dismissed an engineer during the season.");
    const auto snapshot=book.document();
    check(Career::load(Json::parse(snapshot.dump())).document()==snapshot,"Signed order changed on reload.");
    finish(book);
    close(factory::fit(*book.nextSession(),0).spec.powerWatts,448*745.7,1e-9,"Delivered design did not fit");
    check(book.document()["factory"]["teams"].at(2)["knowledge"].get<int>()==5,"Completion did not train the department.");
    for (int i=1;i<12;++i) finish(book);
    const auto balance=book.funds()-book.due();
    book.advance();
    check(book.document()["history"].at(0)["balance"].get<int>()==balance,"Winter payroll did not settle once.");
    check(book.document()["factory"]["teams"].at(2)["fatigue"].get<int>()==0,"Winter did not rest the factory.");
    factory::commissionWings(book,true);
    check(book.document()["aero"]["wings"].at(0)["stage"].get<int>()==1 &&
          book.document()["parts"]["rows"].at(3).size()==3,"The 1968 wing assemblies were not released.");
    check(factory::recordTunnel(book,0,"Goldstone",0,2,0,3)==0 && factory::tunnelSlots(book)==0,"Tunnel quota differs.");
    reject(book,[&]{factory::recordTunnel(book,0,"Goldstone",0,2,0,3);},"Duplicate tunnel test charged twice.");
    check(book.document()["aero"]["wings"].at(0)["rear"].get<int>()==2,"The tunnel changed the race wing trim.");
}

void hardware() {
    auto book=quick();
    const auto rush=factory::productionOrder(book,0,2),standard=factory::productionOrder(book,0,0);
    check(rush.work()<standard.work() && rush.rejectRate()>standard.rejectRate(),"Machining risk and speed reversed.");
    factory::manufacture(book,rush);
    const auto& made=book.document()["parts"]["rows"].at(0).at(3);
    check(!made["inspected"].as_bool() && made["deviation"].get<int>()==44,"Machining result differs from legacy.");
    factory::storePart(book,0,4,"Inspect");
    reject(book,[&]{factory::storePart(book,0,4,"08");},"A rejected part was fitted.");
    factory::manufacture(book,factory::productionOrder(book,0,3,4));
    factory::storePart(book,0,4,"08");
    factory::storePart(book,0,3,"Box 08");
    check(book.document()["parts"]["rows"].at(0).at(3)["rebuilds"].get<int>()==1,"Rework lost part identity.");
    factory::testSample(book,1,0);
    factory::buildTub(book,0,1,0);
    factory::fundResearch(book,factory::researchPlan(book,2,1));
    factory::fitResearch(book,1,2);
    reject(book,[&]{factory::fitResearch(book,0,2);},"Unproven prototype fitted to both cars.");
    const auto axle=Json::object({{"spring",80},{"bump",2400},{"rebound",3600},{"bar",15},{"height",56}});
    factory::setSuspension(book,Json::array({Json::object({{"front",axle},{"rear",axle}}),nullptr}));
    const auto brakes=Json::object({{"bias",65},{"pressure",105},{"front",3},{"rear",1}});
    factory::setBrakes(book,Json::array({brakes,brakes}));
    const auto gears=Json::object({{"ratios",Json::array({379,247,176,134})},{"final",335},
        {"power",40},{"coast",20},{"preload",50},{"paddles",false}});
    factory::setGearbox(book,Json::array({gears,gears}));
    auto future=gears;
    future["paddles"]=true;
    reject(book,[&]{factory::setGearbox(book,Json::array({gears,future}));},"A 1967 car received paddle shift.");
    registerTeam(book);
    const auto spec=*book.nextSession();
    const auto a=factory::fit(spec,0),b=factory::fit(spec,1);
    check(a.shell && !b.shell && a.spec.massKg<600 && b.spec.powerWatts>a.spec.powerWatts &&
          a.wheels.suspension.front.spring==80 && a.wheels.brakes.bias==65 && a.engine.gearbox->count==4,
          "The physical vehicle lost a factory part or garage setting.");
    const auto score=factory::partIndex(book.document()["parts"]["rows"].at(0).at(3));
    close(b.buildDrive,1+(score-80)*.00065,1e-12,"The fitted gearbox did not change shaft drive");
    Vehicle serviced(b);
    auto condition=factory::startingHealth(spec,1);
    Repairs repairs;
    repairs.set(static_cast<unsigned>(Work::gearbox));
    condition.service(serviced,repairs,false,1);
    factory::applyService(spec,1,serviced,condition);
    close(serviced.setup.buildDrive,1.,1e-12,"Pit service did not fit the packed spare");
    check(factory::startingHealth(spec,0).transfer>1,"The light tub did not change impact transmission.");
    finish(book);
    factory::fitResearch(book,0,2);
    check(book.document()["research"]["studies"].at(2)["proven"].get<int>()==1,"The finish did not prove the prototype.");
}

void inheritance() {
    auto book=quick();
    registerTeam(book);
    auto spec=*book.nextSession();
    spec.year=1977;
    spec.rules=periodRules(1977);
    spec.grid[5].team=3;
    spec.grid[5].turbo=false;
    spec.setup["customer"]=Json::array({450,583,1015,87});
    spec.setup["customer_engine"]=Json::object({{"year",1969},{"source",2},{"turbo",false},
        {"supplier","westbrook"},{"name","Westbrook H16"},{"wear",1.32}});
    spec.setup["customer_wing"]=Json::object({{"stage",3},{"front",0},{"rear",2},{"quality",110}});
    spec.setup["customer_floor"]=Json::object({{"year",1977},{"active",false},{"ride",1}});
    auto& inherited=spec.setup["factory"]["cars"].at(5);
    inherited["condition"]=72;
    const auto car=factory::fit(spec,5);
    check(car.spec.engine.family==EngineFamily::h16 && car.spec.year==1977 && car.spec.massKg==583 &&
          car.wing.stage==3 && car.wing.quality==110,"The customer car lost its inherited physical specification.");
    close(car.spec.powerWatts,450*745.7,1e-9,"Inherited engine rating");
    close(car.spec.supplierWear,1.32,1e-12,"Inherited supplier wear");
    close(car.wearFactor,.87*1.056,1e-12,"Inherited condition wear");
    close(car.grip,1.015*(1-28*.0002),1e-12,"Inherited condition grip");
}

void innovation() {
    auto options=defaultsFor(Mode::GP1);
    options.seed=331;
    options.laps=1;
    auto book=Career::create(options);
    for (int heat=0;heat<40;++heat) finish(book);
    check(book.founded(),"Historical ledger fixtures did not establish the GP1 constructor.");
    factory::innovationBrief(book,0,2);
    const auto proposal=book.campaign()["innovation"]["labs"].at(0)["drafts"].at(0).as_string();
    const auto quote=factory::innovationQuote(book,proposal);
    check(quote["cost"].get<int>()==28 && quote["started"].get<int>()==0,"The invention quote differs from its signed funding level.");
    const auto funds=book.funds();
    factory::startInnovation(book,proposal);
    check(book.funds()==funds-28,"The invention did not use the authorised research purse.");
    for (int test=0;test<4 && !book.campaign()["innovation"]["labs"].at(0)["job"].is_null();++test)
        factory::testInnovation(book);
    registerTeam(book);
    for (int round=0;round<4 && !book.campaign()["innovation"]["labs"].at(0)["job"].is_null();++round) finish(book);
    const auto& office=book.campaign()["innovation"]["labs"].at(0);
    check(!office["roster"].empty(),"Bench and classified rounds did not release a patent.");
    const auto id=office["roster"].at(0).get<int>();
    factory::installPatent(book,id);
    while (book.nextSession()->kind!=SessionKind::Championship) finish(book);
    const auto entry=*book.nextSession();
    const auto device=entry.setup["factory"]["cars"].at(0)["invention"];
    check(entry.setup["factory"]["cars"].at(0)["invention_id"].get<int>()==id,"The patent stayed in the archive after installation.");
    auto control=entry;
    control.setup["factory"]["cars"].at(0).as_object().erase("invention");
    const auto revised=factory::fit(entry,0),standard=factory::fit(control,0);
    close(revised.spec.massKg-standard.spec.massKg,device["kg"].get<int>(),1e-10,"Installed patent mass");
    finish(book);
    const auto& patent=book.campaign()["innovation"]["patents"].at(static_cast<std::size_t>(id));
    check(patent["starts"].get<int>()==2 && patent["wins"].get<int>()==1,"Patent start and victory did not follow the official result.");
    check(Career::load(Json::parse(book.document().dump())).document()==book.document(),"The patent or approval changed on reload.");
}

void engines() {
    auto book=quick();
    factory::signSupplier(book,"hartwell");
    factory::exchangeEngines(book,0,0,2);
    const auto swapped=book.season()["engine_stock"]["pool"]["units"].at(0).at(0)["serial"].as_string();
    check(swapped=="08-3","Exchange changed engine identity.");
    factory::orderEngine(book,0,0,"Replace");
    reject(book,[&]{factory::exchangeEngines(book,0,0,1);},"An engine on order was exchanged.");
    const auto [index,pull]=factory::testEngine(book,{1});
    check(pull.warning==DynoWarning::none && pull.peakPower().horsepower>400,"The dyno did not use the signed engine.");
    factory::commissionEngine(book,index);
    factory::fitRevision(book,0,2,1);
    registerTeam(book);
    const auto engine=factory::fit(*book.nextSession(),0);
    check(engine.spec.engine.family==EngineFamily::v8 && engine.spec.supplierWear==.76 &&
          engine.engine.tune.cam==1 && factory::revision(*book.nextSession(),0)==1,
          "Fitted engine lost supplier layout, wear or revision.");
    finish(book);
    const auto& stock=book.season()["engine_stock"];
    check(stock["day"].get<int>()==14 && stock["jobs"].empty() && stock["retired"].at(0)["serial"].as_string()==swapped &&
          stock["pool"]["units"].at(0).at(0)["serial"].as_string()=="07-4","Engine trade-in did not arrive on its contracted day.");
    check(Career::load(Json::parse(book.document().dump())).document()==book.document(),"Engine stock changed on reload.");
}

void compareLegacy(const std::filesystem::path& path) {
    const auto evidence=read_json(path);
    auto book=Career::load(evidence["career"]);
    for (const auto field:{"materials","parts","research","factory","engine_lab"})
        check(evidence["career"][field]==book.document()[field],"Legacy factory ledger was rewritten.");
    const auto balance=factory::measure({3,2,2,112},200,Floor{1979,true,1},5);
    check(balance.front==evidence["tunnel"]["front"].get<int>() && balance.rear==evidence["tunnel"]["rear"].get<int>() &&
          balance.drag==evidence["tunnel"]["drag"].get<int>(),"Tunnel readings differed from Python.");
    registerTeam(book);
    const auto spec=*book.nextSession();
    for (std::size_t i=0;i<2;++i) {
        const auto fitted=factory::fit(spec,i);
        const auto& legacy=evidence["build"].at(i);
        close(fitted.spec.massKg,600+legacy["kg"].get<int>(),1e-10,"Legacy prototype mass");
        close(fitted.spec.powerWatts,(440+legacy["hp"].get<int>())*745.7,1e-10,"Legacy prototype output");
        close(fitted.grip,1+legacy["grip"].get<int>()*.001,1e-10,"Legacy prototype grip");
    }
    const auto dyno=runDyno(factory::fit(spec,0).spec,{1});
    const auto& expected=evidence["peak"];
    close(dyno.peakPower().horsepower,expected["hp"].as_number(),1e-8,"Legacy dyno peak output");
    close(dyno.peakPower().coolant,expected["coolant"].as_number(),1e-8,"Legacy dyno cooling");
}

void liveHardware(const std::filesystem::path& assets) {
    auto book=quick();
    factory::fundResearch(book,factory::researchPlan(book,2,0));
    const auto weights=std::filesystem::exists(assets/"Adelaide.dfai")?assets/"Adelaide.dfai":assets/"assets"/"Adelaide.dfai";
    const auto networks=std::filesystem::exists(assets/"data")?assets/"data":assets/"downforce"/"data";
    const auto model=drivers::loadModel(weights,networks);
    const auto trial=factory::testResearch(book,2,factory::trackTrials(assets,{},model));
    check(trial.reference.seconds>0 && trial.candidate.seconds>0,"Research did not run a real matched trial.");
    factory::fitResearch(book,0,2);
    factory::testSample(book,1,0);
    factory::buildTub(book,0,1,0);
    registerTeam(book);
    const auto spec=*book.nextSession(assets/"circuits");
    auto working=spec;
    auto course=Course::load(spec.path);
    const auto run=[&](factory::SessionRole role,const Positions& grid) {
        auto pack=std::make_shared<drivers::PackSettings>();
        RaceSettings settings;
        settings.seed=spec.seed;
        settings.track=course.physics;
        settings.pack=pack;
        for (std::size_t i=0;i<gridSize;++i) {
            pack->assignments.push_back({spec.grid[i].pace,1,drivers::Tactic::race,{}});
            settings.entries.push_back(factory::fit(working,i,role));
            settings.grid.push_back(7+grid[i]);
        }
        Race race(course.nodes,6,spec.laps,model,settings);
        for (std::size_t i=0;i<gridSize;++i)
            if (const auto unit=factory::startingEngine(working,i,role)) race.vehicle(i).engine.installEngine(*unit);
        while (race.elapsed<240 && std::ranges::any_of(race.cars,[](const Car& car) {return !car.finished;}))
            race.step({},true);
        for (const auto& car:race.cars) check(car.finished && car.best>0,"A native factory entry did not complete its timed lap.");
        return race;
    };
    Classification result;
    result.qualified=true;
    const auto qualifying=run(factory::SessionRole::qualifying,carOrder);
    for (std::size_t i=0;i<gridSize;++i) result.qualifying[i]=qualifying.cars[i].best;
    std::stable_sort(result.grid.begin(),result.grid.end(),[&](int a,int b) {
        return result.qualifying[static_cast<std::size_t>(a)]<result.qualifying[static_cast<std::size_t>(b)];
    });
    (void)factory::betweenRuns(working,qualifying,factory::SessionRole::qualifying);
    const auto race=run(factory::SessionRole::race,result.grid);
    auto support=spec;
    support.kind=SessionKind::Junior;
    support.setup=Json();
    check(factory::buildArchive(support,race)["buildSheets"].size()==gridSize,"Support entries did not produce chassis observations.");
    result.clocks=race.ticks();
    result.hardware=factory::betweenRuns(working,race,factory::SessionRole::race);
    for (std::size_t i=0;i<gridSize;++i) {
        result.finish[i]=race.finishTime(i);
        result.laps[i]=spec.laps;
        result.order.at(static_cast<std::size_t>(race.cars[i].position-1))=static_cast<int>(i);
    }
    const auto best=static_cast<std::size_t>(result.order.front());
    result.fastest=std::pair(static_cast<int>(best),race.cars[best].best);
    book.submit(spec,result);
    const auto& tub=book.document()["materials"]["fitted"].at(0);
    check(tub["km"].get<int>()>0 && tub["condition"].get<int>()<1000,"The shell did not accrue on-track wear.");
    check(book.season()["engine_stock"]["pool"]["units"].at(0).at(2)["km"].as_number()>0,
          "The race mileage did not accrue on its numbered engine.");
    check(book.season()["engine_stock"]["pool"]["units"].at(0).at(1)["km"].as_number()>0,
          "The qualifying engine did not retain its mileage when the race unit was fitted.");
    std::cout<<"Matched Goldstone trials "<<trial.reference.seconds<<" s and "<<trial.candidate.seconds
             <<" s; live six-car result in "<<race.elapsed<<" s.\n";
}

} // namespace

int main(int argc,char** argv) try {
    workforce();
    hardware();
    engines();
    inheritance();
    innovation();
    if (argc>=3) compareLegacy(argv[2]);
    if (argc>=2) liveHardware(argv[1]);
    std::cout<<"Factory tests passed.\n";
    return 0;
} catch (const std::exception& error) {
    std::cerr<<error.what()<<'\n';
    return 1;
}
