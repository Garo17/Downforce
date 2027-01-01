#include "office.hpp"
#include "office_driver.hpp"
#include "office_strategy.hpp"
#include "career_internal.hpp"
#include "track_probe.hpp"
#include <iostream>

namespace {
using namespace df;
using namespace df::career;
using namespace df::career::detail;

void check(bool condition,std::string_view message) {
    if (!condition) throw std::runtime_error(std::string(message));
}

void rejects(Career& c,const auto& action,std::string_view message) {
    const auto snapshot=c.document();
    try { action(); }
    catch (const std::exception&) {
        check(c.document()==snapshot,"A failed office action changed the saved career.");
        return;
    }
    throw std::runtime_error("Accepted "+std::string(message));
}

void compare(const Json& actual,const Json& expected,std::string_view what) {
    if (actual.is_number() && expected.is_number() && std::abs(actual.as_number()-expected.as_number())<1e-12) return;
    if (actual==expected) return;
    if (actual.is_array() && expected.is_array() && actual.size()==expected.size()) {
        for (std::size_t i=0;i<actual.size();++i) compare(actual.at(i),expected.at(i),std::string(what)+"["+std::to_string(i)+"]");
        return;
    }
    if (actual.is_object() && expected.is_object() && actual.size()==expected.size()) {
        for (const auto& [key,value]:actual.as_object()) {
            if (!expected.contains(key)) throw std::runtime_error(std::string(what)+" missing key "+key);
            compare(value,expected[key],std::string(what)+"."+key);
        }
        return;
    }
    throw std::runtime_error(std::string(what)+" differs: native="+actual.dump()+" legacy="+expected.dump());
}

Classification resultFor(const SessionSpec& spec) {
    Classification result;
    result.qualified=spec.qualifyingRequired;
    result.clocks=6600;
    result.laps.fill(spec.laps);
    for (std::size_t i=0;i<gridSize;++i) {
        result.finish[i]=170.+static_cast<double>(i);
        if (result.qualified) result.qualifying[i]=29.+static_cast<double>(i);
    }
    if (result.qualified) result.fastest=std::pair{0,27.};
    return result;
}

SessionSpec championshipRound(Career& book) {
    auto event=book.nextSession();
    while (event && event->kind!=SessionKind::Championship) {
        book.submit(*event,resultFor(*event));
        event=book.nextSession();
    }
    check(event.has_value(),"Expected a championship classification.");
    return *event;
}

Career found() {
    Founding charter;
    charter.seed=23198;
    charter.laps=1;
    charter.name="Team Eclipse";
    auto book=Career::create(charter);
    for (int i=0;i<40;++i) {
        const auto event=*book.nextSession();
        check(event.kind==SessionKind::Historical,"Historical heat missing.");
        book.submit(event,resultFor(event));
    }
    check(book.winter() && book.founded(),"Opening the historical charter did not unlock the office.");
    return book;
}

void signPair(Career& book,const office::Clauses& terms={}) {
    office::sign(book,0,0,40,1,3,terms);
    office::sign(book,1,1,40,0,1,{});
}

void transactions(const std::filesystem::path& home) {
    auto book=found();
    const auto original=book.funds();
    office::bank(book,office::BankAction::borrow);
    office::bank(book,office::BankAction::repay);
    check(book.funds()==original,"Repayment changed the starting funds.");
    for (int i=0;i<3;++i) {
        office::bank(book,office::BankAction::borrow);
        office::trade(book,2,true);
    }
    rejects(book,[&] { office::bank(book,office::BankAction::borrow); },"a fourth loan");
    rejects(book,[&] { office::trade(book,1,false); },"a repurchase from the wrong backer");
    auto protectedBook=book;
    office::bank(protectedBook,office::BankAction::defend);
    for (auto campaign:{&book,&protectedBook}) {
        signPair(*campaign);
        campaign->registerSeason();
        const auto event=championshipRound(*campaign);
        campaign->submit(event,resultFor(event));
    }
    check(book.campaign()["treasury"]["founder"]==Json(40) && protectedBook.campaign()["treasury"]["founder"]==Json(70),
        "A controlling takeover or voting agreement did not reach the financial ledger.");

    auto management=found();
    const auto offered=office::sponsorQuote(management,0,1,true,2,true);
    office::signSponsor(management,offered);
    rejects(management,[&] { office::signSponsor(management,offered); },"a repeat sponsor signature");
    rejects(management,[&] { office::signSponsor(management,office::sponsorQuote(management,2,0,false,1)); },"exclusivity conflict");
    office::appearance(management,0);
    office::appearance(management,0);
    rejects(management,[&] { office::appearance(management,0); },"a third sponsor appearance");
    office::signTyres(management,"slick_willies");
    rejects(management,[&] { office::signTyres(management,"rubber_johnny"); },"an unavailable tyre supplier");
    office::acquire(management,0,true);
    check(management.campaign()["treasury"]["companies"].at(0)["shares"]==Json(60),"Acquisition did not buy a controlling stake.");
    const auto frame=management.campaign()["chassis"]["fleet"].at(0);
    office::sellChassis(management,0,"Palmer Sport");
    check(management.campaign()["chassis"]["delivered"]["Palmer Sport"]==frame && management.campaign()["chassis"]["fleet"].at(0)!=frame,
        "Customer chassis lost its serial or replaced the original archive entry.");
    signPair(management,{12,2,3,true,2});
    const auto clauses=office::termsFor(management,0,0);
    check(clauses==office::Clauses{12,2,3,true,2},"The driver agreement lost its guarantees.");
    rejects(management,[&] { office::sign(management,1,1,40,0,1,{0,1,0}); },"conflicting team status");
    office::setStatus(management,-1);
    management.registerSeason();
    check(management.campaign()["contracts"]["claims"].size()==1,"Registration failed to open the status dispute.");
    const auto roster=management.roster();
    const auto driver=std::ranges::find_if(roster,[](const Driver& p) { return !p.seat.has_value(); });
    check(driver!=roster.end(),"No available reserve driver.");
    office::substitute(management,0,driver->id);
    rejects(management,[&] { office::substitute(management,1,driver->id); },"a reserve driving both cars");
    auto event=championshipRound(management);
    check(event.grid[0].uid==driver->id && event.setup["office"]["sponsor_panels"].at(1)==Json("Sonitec"),"Filed office decisions did not reach the session.");
    const auto tyre=office::tyreSupply(event,0);
    check(tyre.key=="slick_willies" && tyre.dryGrip==.024 && tyre.wetWear==1.09,"Tyre contract lost its racing specification.");
    auto result=resultFor(event);
    result.finish[0].reset();
    result.order={1,2,3,4,5,0};
    result.laps[0]=0;
    result.reasons[0]="Engine failure";
    management.submit(event,result);
    const auto file=home/"office-career.json";
    management.save(file);
    management=Career::open(file);
    check(management.nextSession().has_value() && management.campaign()["contracts"]["substitutes"].at(0)==Json(-1),"The relief assignment did not expire.");
    check(management.campaign()["press"]["interview"]["accurate"].as_bool(),"Engine retirement did not produce a verifiable press interview.");
    office::answerPress(management,office::InterviewReply::records);
    check(management.campaign()["press"]["archive"].as_array().back()["kind"]==Json("Confirmation"),"Garage records did not verify the press report.");
    for (int n=1;n<seasonRounds;++n) {
        event=championshipRound(management);
        management.submit(event,resultFor(event));
    }
    check(management.campaign()["contracts"]["claims"].size()==3,"Test and start breaches did not reach the claims ledger.");
    office::resolveClaim(management,0,true);
    rejects(management,[&] { office::resolveClaim(management,0,false); },"an already-disposed claim");
    auto malformed=management.document();
    malformed["campaign"]["contracts"]["agreements"].at(0)["terms"]["starts"]=13;
    rejects(management,[&] { Career::load(malformed); },"invalid guaranteed starts in a save");
    management.advance();
    check(management.winter() && management.year()==1968 && management.campaign()["sponsors"]["active"].empty() &&
        management.campaign()["contracts"]["agreements"].at(0)["award"]==Json(8),"Annual sponsor or contract settlement did not roll over.");
    check(Career::load(management.document()).document()==management.document(),"Office data changed when reopening a native save.");
}

void seasonOnly() {
    auto book=Career::create(defaultsFor(Mode::Championship));
    auto round=*book.nextSession();
    const auto experience=integer(round.setup["office"]["strategist"],"experience");
    check(round.setup["office"]["engineers"].size()==2,"Standalone championship did not get race engineers.");
    book.submit(round,resultFor(round));
    round=*book.nextSession();
    check(integer(round.setup["office"]["strategist"],"experience")==experience+1,"Standalone strategist did not learn from the round.");
    check(Career::load(book.document()).nextSession()->setup["office"]==round.setup["office"],"Standalone staff did not survive reload.");
}

void compareLegacyOffice(const std::filesystem::path& fixtures) {
    const auto read=[&](std::string_view name) { return read_json(fixtures/("legacy-"+std::string(name)+".json")); };
    const auto expected=read("quotes");
    auto book=Career::load(read("base"));
    const auto& financial=expected["financial"];
    compare(office::interestRate(book),financial["rate"],"First season credit rate");
    const auto freight=office::freight(book,3);
    compare(Json::array({freight.staff,freight.shipping}),financial["freight"],"Freight and staffing");
    const auto equity=office::equityQuote(book,2,true);
    compare(Json::array({equity.shares,equity.price}),financial["equity"],"Equity offer");
    compare(office::acquisitionQuote(book,0,true),financial["takeover"],"Rival acquisition valuation");
    for (int i=0;i<5;++i) {
        const auto offer=office::sponsorQuote(book,i,0,false,0);
        const auto& original=item(expected["sponsors"],i);
        compare(offer.retainer,original["retainer"],"Sponsor retainer");
        compare(offer.condition,original["condition"],"Sponsor condition");
        compare(offer.demand,original["demand"],"Sponsor demand");
        compare(offer.target,original["target"],"Sponsor target");
    }
    const auto engineer=expected["engineer"].get<int>();
    const auto staff=office::engineerQuote(book,0,engineer,2);
    compare(staff.salary,expected["engineer_offer"]["salary"],"Engineer salary");
    compare(staff.cost,expected["engineer_offer"]["cost"],"Engineer fee");
    auto directors=office::technicalMarket(book,"director");
    auto strategists=office::strategistMarket(book);
    for (std::size_t i=0;i<directors.size();++i) {
        compare(directors[i].person,expected["technical"].at(i)["person"],"Technical candidate");
        compare(directors[i].fee,expected["technical"].at(i)["fee"],"Technical recruitment fee");
    }
    for (std::size_t i=0;i<strategists.size();++i) {
        compare(strategists[i].person,expected["strategists"].at(i)["strategist"],"Race strategist candidate");
        compare(strategists[i].fee,expected["strategists"].at(i)["fee"],"Strategist recruitment fee");
    }
    office::hireEngineer(book,0,engineer,2);
    office::hireTechnical(book,"director",str(directors.front().person,"name"));
    office::hireStrategist(book,str(strategists.front().person,"name"));
    const office::Clauses terms{12,2,3,true,2};
    const auto offer=office::quote(book,0,0,40,1,3,terms);
    compare(offer.counter,expected["contract"]["counter"],"Driver concession");
    compare(offer.severance,expected["contract"]["severance"],"Driver severance");
    office::sign(book,0,0,offer.counter,1,3,terms);
    office::sign(book,1,1,30,0,1,{});
    office::bank(book,office::BankAction::borrow);
    office::trade(book,2,true);
    office::signSponsor(book,office::sponsorQuote(book,0,1,true,2,true));
    office::signSponsor(book,office::sponsorQuote(book,1,0,false,0));
    office::appearance(book,0);
    office::appearance(book,0);
    office::signTyres(book,"slick_willies");
    office::interviewDriver(book,0,1);
    book.registerSeason();
    const auto registered=read("registered");
    compare(book.funds(),registered["funds"],"Post-signing funds");
    for (auto key:{"staff","strategist","technical"}) compare(book.season()[key],registered["season"][key],key);
    for (auto key:{"sponsors","contracts","rubber","profiles","treasury","press"}) compare(book.campaign()[key],registered["campaign"][key],key);
    // The same saved grid and recorded classifications isolate office rules from
    // any differences in rival selection or the race simulator.
    book=Career::load(registered);
    const auto first=read("classified");
    const auto season=read("classified-season");
    const auto& rounds=array(season["season"],"records");
    auto stage=championshipRound(book);
    auto result=RaceRecord::load(rounds.front()).result;
    result.qualified=true;
    book.submit(stage,result);
    compare(book.funds(),first["funds"],"First-round funds");
    compare(book.campaign()["treasury"],first["campaign"]["treasury"],"First-round operating expenses");
    for (auto key:{"sponsors","contracts","press"}) compare(book.campaign()[key],first["campaign"][key],key);
    for (const auto& [key,person]:first["campaign"]["profiles"]["people"].as_object()) {
        compare(book.campaign()["profiles"]["people"][key]["confidence"],person["confidence"],"Driver confidence");
        compare(book.campaign()["profiles"]["people"][key]["morale"],person["morale"],"Driver morale");
    }
    office::answerPress(book,office::InterviewReply::records);
    const auto answered=read("responded");
    for (auto key:{"sponsors","treasury","press"}) compare(book.campaign()[key],answered["campaign"][key],key);
    for (std::size_t i=1;i<rounds.size();++i) {
        stage=championshipRound(book);
        result=RaceRecord::load(rounds[i]).result;
        result.qualified=true;
        book.submit(stage,result);
    }
    compare(book.campaign()["sponsors"],season["campaign"]["sponsors"],"Sponsor obligations and race payments");
    compare(book.campaign()["contracts"],season["campaign"]["contracts"],"Driver starts and guarantees");
    for (std::size_t i=0;i<book.campaign()["contracts"]["claims"].size();++i) office::resolveClaim(book,i,true);
    const auto mediated=read("mediated");
    compare(book.campaign()["contracts"],mediated["campaign"]["contracts"],"Mediated driver claims");
    book.advance();
    const auto winter=read("next-year");
    compare(book.campaign()["sponsors"],winter["campaign"]["sponsors"],"Annual sponsorship reset");
    compare(book.campaign()["contracts"]["agreements"],winter["campaign"]["contracts"]["agreements"],"Annual driver contract settlement");
}

void legacyMind(const std::filesystem::path& fixtures) {
    const auto reference=read_json(fixtures/"legacy-mind.json");
    office::DriverMind mind;
    mind.traits=office::DriverMind::Traits::from("Gino Arlen",.73);
    mind.confidence=.42;
    mind.morale=.51;
    mind.pressure=.79;
    mind.frustration=.10;
    mind.stakes=.5;
    mind.assess();
    using office::RadioCall;
    for (unsigned tick=0;tick<48;++tick) {
        switch (tick) {
        case 0: mind.speak(RadioCall::focus,.62); break;
        case 8: mind.incident(.34); break;
        case 11: mind.incident(.8); break;
        case 16: mind.lap(true,true); break;
        case 20: mind.speak(RadioCall::press,.48); break;
        case 30: mind.speak(RadioCall::calm,.76); break;
        case 37: mind.lap(false,false); break;
        case 45: mind.speak(RadioCall::home,.77); break;
        default: break;
        }
        mind.sample(.16+.029*(tick%13),15<=tick && tick<29);
        const auto effort=mind.controls({.6,.024,.37},tick*60,.51);
        const auto row=Json::object({{"confidence",mind.confidence},{"morale",mind.morale},{"pressure",mind.pressure},
            {"frustration",mind.frustration},{"shock",mind.shock},{"commitment",mind.commitment},{"pace",mind.paceFactor},
            {"strain",mind.strain},{"style",mind.style},{"mood",mind.mood()},{"effort",Json::array({effort.gas,effort.brake,effort.steer})}});
        compare(row,reference.at(tick),"Original psychology sample "+std::to_string(tick));
    }
}

void strategistFixture(const Course& course,const DriverModel& model,SessionSpec event,const std::filesystem::path& fixtures) {
    const auto reference=read_json(fixtures/"legacy-strategist.json");
    event.seed=1996;
    event.laps=6;
    RaceSettings settings;
    settings.seed=event.seed;
    settings.track=course.physics;
    settings.grid={7,8,9,10,11,12};
    auto pack=std::make_shared<drivers::PackSettings>();
    pack->launch=false;
    for (int i=0;i<6;++i) {
        auto vehicle=VehicleSetup::club();
        vehicle.spec.carNumber=7+i;
        vehicle.engine.startingFuel=6.;
        settings.entries.push_back(vehicle);
        pack->assignments.push_back({});
    }
    settings.pack=pack;
    auto weather=std::make_shared<WeatherSettings>();
    weather->lapSeconds=34.;
    weather->laps=6;
    settings.weather=weather;
    settings.live=std::make_shared<LiveSettings>();
    Race race(course.nodes,6,6,model,settings);
    Allocation stock;
    PitLane pits;
    for (int i=0;i<3;++i) pits.crew.at(static_cast<std::size_t>(i))=Mechanics::build(1967,i);
    for (std::size_t i=0;i<6;++i) {
        stock.fit(i,race.vehicle(i).wheels,3,Run::race,standardTyrePressure);
        pits.plans[i]={{2,TyreCompound::supersoft,6}};
    }
    for (std::size_t i=0;i<3;++i) {
        event.year=i==0 ? 1967 : 1996;
        auto strategist=Json::object({{"name",i==2 ? "Expert" : "Novice"}});
        for (auto skill:{"tactics","weather","tyres","risk","composure","experience","adaptability"}) strategist[skill]=i==2 ? 100 : 0;
        event.setup["office"]["strategist"]=std::move(strategist);
        office::StrategistSession desk(event);
        const auto advice=desk.advice(race,pits,stock,1);
        check(advice.has_value(),"Strategist desk did not report a running car.");
        const auto& expected=reference.at(i);
        compare(advice->call,expected["call"],"Strategist call");
        compare(advice->reason,expected["reason"],"Strategist reasoning");
        compare(advice->confidence,expected["confidence"],"Strategist skill and era");
        compare(advice->fuel,expected["fuel"],"Strategist remaining fuel");
        compare(advice->life,expected["life"],"Strategist tyre reading");
        compare(advice->loss,expected["loss"],"Strategist pit loss estimate");
        compare(advice->gain,expected["gain"],"Strategist queue avoidance gain");
        compare(Json::array({advice->early,advice->latest}),expected["window"],"Strategist pit window");
        compare(advice->button,expected["button"],"Strategist proposed stop");
        check(advice->actionable && advice->stop && advice->stop->lap==3 && pits.plans[1].front().lap==2,"Reading advice changed a pit plan.");
        if (i==2) {
            check(desk.accept(race,pits,stock,1,{}) && pits.plans[1].front().lap==3,"Accepting an overstay did not change the native pit plan.");
            race.vehicle(0).engine.state.fuel=.2;
            bool saved=false;
            check(desk.accept(race,pits,stock,0,[&](std::size_t seat) { saved=seat==0; }) && saved,"A fuel call did not reach driver orders.");
        }
    }
}

void liveSession(const std::filesystem::path& project,const std::filesystem::path& fixtures) {
    auto book=found();
    signPair(book);
    book.registerSeason();
    const auto event=championshipRound(book);
    const auto model=drivers::loadModel(project/"assets"/"Adelaide.dfai",project/"downforce"/"data");
    const auto course=Course::load(resolveCircuit(project/"circuits",event.track),false,event.layout);
    strategistFixture(course,model,event,fixtures);
    auto pack=std::make_shared<drivers::PackSettings>();
    pack->launch=false;
    for (const auto& car:event.grid) pack->assignments.push_back({car.pace,1,drivers::Tactic::race,{}});
    RaceSettings settings;
    settings.seed=event.seed;
    settings.track=course.physics;
    settings.pack=pack;
    settings.variationSeed=event.seed;
    Race baseline(course.nodes,6,1,model,settings), coached(course.nodes,6,1,model,settings);
    office::DriverSession plain(event), assisted(event);
    assisted.radio(0,office::RadioCall::home);
    bool diverged=false;
    while (coached.elapsed<180. && (!coached.cars[0].finished || !baseline.cars[0].finished)) {
        plain.before(baseline);
        assisted.before(coached);
        baseline.step({},true);
        coached.step({},true);
        plain.after(baseline);
        assisted.after(coached);
        diverged|=std::abs(baseline.progress(0)-coached.progress(0))>.1;
    }
    check(diverged && coached.cars[0].finished && baseline.cars[0].finished,"A coaching call did not affect a completed native lap.");
    const auto time=coached.finishTime(0);
    check(std::abs(time-baseline.finishTime(0))>.001,"The original radio pace factor did not reach the neural race.");
    while (coached.elapsed<200. && std::ranges::any_of(coached.cars,[](const auto& car){return !car.finished;})) {
        assisted.before(coached);
        coached.step({},true);
        assisted.after(coached);
    }
    auto classified=resultFor(event);
    for (std::size_t i=0;i<gridSize;++i) classified.finish[i]=coached.cars[i].finished ? std::optional(coached.finishTime(i)) : std::nullopt;
    std::ranges::stable_sort(classified.order,[&](int a,int b) {
        return coached.cars.at(static_cast<std::size_t>(a)).position<coached.cars.at(static_cast<std::size_t>(b)).position;
    });
    assisted.finish(coached,classified);
    check(classified.archive["driver_form"].size()==6 && classified.archive["relationships"]["pairs"].size()==15,"Race sign-off lost office telemetry.");
    for (std::size_t i=0;i<gridSize;++i) if (!classified.finish[i]) {
        classified.laps[i]=0;
        classified.reasons[i]="Retired";
    }
    book.submit(event,classified);
    const auto key=std::to_string(event.grid[0].uid)+"/"+event.grid[0].name;
    check(book.campaign()["profiles"]["people"][key]["debriefs"].size()==1,"Real session debrief did not reach the driver file.");
    std::cout<<"Original radio pace factor changed native car 07 from "<<baseline.finishTime(0)<<" s to "<<time<<" s at "<<event.track<<".\n";
}

} // namespace

int main(int argc,char** argv) {
    try {
        check(argc>=2 && argc<=4,"Usage: office-tests ISOLATED_HOME [LEGACY_FIXTURES] [SOURCE_PROJECT]");
        const auto home=std::filesystem::path(argv[1]);
        std::filesystem::create_directories(home);
        seasonOnly();
        transactions(home);
        if (argc>=3) {
            const auto fixtures=std::filesystem::path(argv[2]);
            compareLegacyOffice(fixtures);
            legacyMind(fixtures);
        }
        if (argc==4) liveSession(std::filesystem::path(argv[3]),std::filesystem::path(argv[2]));
        std::cout<<"Constructor office transactions and save/load passed"<<(argc>=3 ? " with original-source comparisons.\n" : ".\n");
        return 0;
    } catch (const std::exception& e) {
        std::cerr<<"Constructor office: "<<e.what()<<'\n';
        return 1;
    }
}
