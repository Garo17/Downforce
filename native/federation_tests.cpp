#include "federation_control.hpp"
#include "career_internal.hpp"
#include "factory.hpp"
#include "live.hpp"
#include "weekend.hpp"
#include <iostream>

namespace {
using namespace df;
using namespace df::career;
using namespace df::career::detail;
namespace ubv=df::federation;

void reject(auto&& operation,std::string_view problem) {
    try { operation(); }
    catch (const std::exception&) { return; }
    throw std::runtime_error("Accepted "+std::string(problem));
}

constexpr Positions directOrder{5,3,0,2,1,4};

Classification classify(const SessionSpec& session,Positions order=directOrder) {
    Classification row;
    row.qualified=session.qualifyingRequired;
    row.order=order;
    row.laps.fill(session.laps);
    row.clocks=6700;
    if (row.qualified) {
        row.grid={1,0,2,3,4,5};
        row.qualifying={32.1,32.,32.2,32.3,32.4,32.5};
    }
    for (std::size_t i=0;i<gridSize;++i) row.finish[static_cast<std::size_t>(order[i])]=170.+double(i);
    if (session.kind==SessionKind::Championship) row.fastest=std::pair{3,31.2};
    return row;
}

SessionSpec grandPrix(Career& book) {
    auto session=book.nextSession();
    while (session && session->kind==SessionKind::Junior) {
        book.submit(*session,classify(*session));
        session=book.nextSession();
    }
    require(session && session->kind==SessionKind::Championship,"No Grand Prix available for the fixture.");
    return *session;
}

void race(Career& book,Positions order=directOrder) {
    const auto session=grandPrix(book);
    book.submit(session,classify(session,order));
}

Career campaign(std::uint32_t seed) {
    auto settings=defaultsFor(Mode::GP1);
    settings.name="Team Eclipse";
    settings.laps=1;
    settings.seed=seed;
    auto book=Career::create(settings);
    while (!book.founded()) {
        const auto session=book.nextSession();
        require(session && session->kind==SessionKind::Historical,"Missing historical heat.");
        book.submit(*session,classify(*session));
    }
    for (int seat=0;seat<2;++seat) {
        const auto roster=book.roster();
        const auto driver=std::ranges::find_if(roster,[](const Driver& candidate) { return !candidate.seat; });
        require(driver!=roster.end(),"Missing founding driver.");
        const auto proposal=book.quote(seat,driver->id,std::max(driver->asking,30),0,1);
        book.sign(seat,driver->id,proposal.counter,0,1);
    }
    book.registerSeason();
    return book;
}

const Json& docket(const Career& book,std::size_t index) { return book.campaign()["tribunal"]["cases"].at(index); }

void sameTiming(const Json& first,const Json& second) {
    require(first["order"]==second["order"] && readTimes(first["finish"])==readTimes(second["finish"]) &&
            first["reasons"]==second["reasons"] && first["fastest"]==second["fastest"],"Different official timing.");
}

void appeals(const std::filesystem::path& reference) {
    for (auto seed:{121,139}) {
        const auto title="legacy-"+std::to_string(seed);
        auto book=reference.empty() ? campaign(static_cast<std::uint32_t>(seed)) : Career::open(reference/(title+"-before.json"));
        const auto n=ubv::lodge(book,2,"Engine output");
        const auto before=book.document();
        reject([&] { ubv::hear(book,n); },"a hearing before the result");
        reject([&] { ubv::lodge(book,2,"Materials"); },"a duplicate protest");
        require(book.document()==before && ubv::pending(book.document(),1967,1),"A failed action changed the docket.");
        if (!reference.empty()) {
            const auto legacy=Career::open(reference/(title+"-hearing.json"));
            require(docket(book,n)["evidence"]==docket(legacy,0)["evidence"],"The seeded protest used different evidence.");
        }
        race(book);
        const auto raw=book.season()["records"].at(0);
        require(docket(book,n)["stage"].get<int>()==1 && raw["order"].at(0).get<int>()==5,
                "A provisional classification changed before its hearing.");
        ubv::hear(book,n);
        require(book.season()["records"].at(0)["order"].at(0).get<int>()==3 && docket(book,n)["stage"].get<int>()==2,
                "Race exclusion did not promote the next finisher.");
        const auto constructors=book.standings(true);
        require(std::ranges::find(constructors,2,&Standing::index)->points==0,"Excluded entrant scored.");
        if (!reference.empty()) {
            const auto legacy=Career::open(reference/(title+"-hearing.json"));
            require(docket(book,n)==docket(legacy,0),"Hearing differs from the original.");
            sameTiming(book.season()["records"].at(0),legacy.season()["records"].at(0));
        }
        auto bad=book.document();
        bad["campaign"]["tribunal"]["sheets"].at(0)["times"].at(3)=1;
        reject([&] { Career::load(bad); },"a corrupted original timing sheet");
        book=Career::load(Json::parse(book.document().dump()));
        ubv::appeal(book,n);
        require(!ubv::pending(book.document(),1967,1) && (book.season()["records"].at(0)==raw)==(seed==139),
                "The independent inspection did not match the official amendment.");
        reject([&] { ubv::appeal(book,n); },"a repeat appeal");
        if (!reference.empty()) {
            const auto legacy=Career::open(reference/(title+"-final.json"));
            require(docket(book,n)==docket(legacy,0),"Appeal differs from the original.");
            require(book.campaign()["tribunal"]["findings"]==legacy.campaign()["tribunal"]["findings"],"Tribunal finding differs.");
            sameTiming(book.season()["records"].at(0),legacy.season()["records"].at(0));
        }
        require(Career::load(book.document()).document()==book.document(),"Amended classification did not survive loading.");
    }
}

void caseLifecycle() {
    auto book=campaign(3);
    const auto first=ubv::lodge(book,1,"Engine output");
    race(book);
    require(docket(book,first)["stage"].get<int>()==1,"Hearing did not open after R01.");
    race(book);
    require(docket(book,first)["stage"].get<int>()==2,"The stewards did not hold the overdue hearing.");
    race(book);
    require(docket(book,first)["stage"].get<int>()==3 && docket(book,first)["appeal"].as_string()=="Confirmed",
            "The overdue ruling skipped an independent appeal.");

    auto exclusion=campaign(23198);
    race(exclusion,carOrder);
    const auto raw=exclusion.season()["records"].at(0);
    std::size_t scandal=0;
    exclusion.mutate([&](Json& data) { scandal=ubv::investigate(data,0,95,"Sealed drawings in the workshop."); });
    ubv::hear(exclusion,scandal);
    require(docket(exclusion,scandal)["amount"].get<int>()==60 && exclusion.season()["register"]["excluded"]==Json::array({0}),
            "A title exclusion did not update the constructor register or fine.");
    require(exclusion.season()["records"].at(0)==raw && exclusion.standings().front().points==9 &&
            exclusion.standings(true).back().index==0,"Title exclusion changed the individual classification.");
    ubv::confirm(exclusion,scandal);
    const auto notice=exclusion.document();
    reject([&] { ubv::confirm(exclusion,scandal); },"a repeat ruling");
    require(exclusion.document()==notice,"A repeat ruling changed the finances.");
}

void congress(const std::filesystem::path& reference) {
    auto book=reference.empty() ? campaign(23198) : Career::open(reference/"legacy-congress-before.json");
    const auto opening=ubv::activeMotions(book);
    require(opening.size()==1,"Expected a founding motion.");
    const auto& federation=book.campaign()["federation"];
    const auto& clubs=federation["clubs"].as_array();
    const auto& allies=federation["allies"];
    int candidate=-1, interest=-51;
    for (const auto& club:clubs)
        if (!has(allies,club["nation"]) && integer(club,"interest")>interest) {
            candidate=integer(club,"nation");
            interest=integer(club,"interest");
        }
    auto allianceProbe=Career::load(book.document());
    ubv::persuade(allianceProbe,candidate);
    require(has(allianceProbe.campaign()["federation"]["allies"],candidate),"Delegation did not join the alliance.");
    reject([&] { ubv::persuade(allianceProbe,candidate); },"a duplicate delegation meeting");
    std::size_t motion=0;
    book.mutate([&](Json& data) { motion=ubv::tableMotion(data,"Ban fuel stops","Marshals request a review.",0); });
    ubv::cast(book,motion,1);
    for (int team=1;team<count(book.season()["register"]["teams"]);++team) ubv::lobby(book,motion,team);
    const auto preliminary=ubv::votes(book.document(),book.campaign()["federation"]["motions"].at(motion));
    if (!reference.empty())
        require(toArray(preliminary)==read_json(reference/"legacy-ballot.json"),"The predicted ballot differs from the original.");
    reject([&] { ubv::cast(book,motion,-1); },"a vote changed after canvassing");
    for (int n=0;n<12;++n) race(book);
    require(book.complete() && book.rules().refuelling,"The fuel rules changed before winter.");
    for (int team=3;team<count(book.season()["register"]["teams"]);++team) ubv::lobby(book,motion,team);
    std::size_t hearing=0;
    book.mutate([&](Json& data) { hearing=ubv::investigate(data,0,55,"Additional inspection after the finale."); });
    const auto electorate=book.season()["register"]["teams"];
    const auto forecast=ubv::votes(book.document(),book.campaign()["federation"]["motions"].at(motion));
    book.advance();
    const auto& ballot=book.campaign()["federation"]["motions"].at(motion);
    require(ballot["electorate"]==electorate && ballot["voices"]==toArray(forecast) && flag(ballot,"carried") &&
            !book.rules().refuelling,"Winter did not apply the approved amendment with one ballot per entrant.");
    require(docket(book,hearing)["stage"].get<int>()==3 && docket(book,hearing)["amount"].get<int>()==25,
            "Winter did not close the outstanding final-round hearing.");
    require(Career::load(book.document()).document()==book.document(),"Congress archive failed save validation.");
}

void safetyCommission(const std::filesystem::path& reference) {
    auto book=campaign(23198);
    const auto before=book.funds();
    ubv::sponsorSafety(book);
    require(book.funds()==before-12 && integer(book.campaign()["safety"],"credits")==1,"Safety grant did not post to treasury.");
    reject([&] { ubv::sponsorSafety(book); },"a duplicate annual safety grant");
    const auto session=grandPrix(book);
    const auto first=session.grid[0].uid;
    auto result=classify(session,{1,2,3,4,5,0});
    result.finish[0].reset();
    result.reasons[0]="Medical stop";
    result.laps[0]=0;
    result.archive=Json::parse(R"({"trackLengthM":2500,"safetyInquiry":true,"raceControl":{
        "reports":[{"car":0,"when":2.0,"speed":42.0,"severity":1.35,"site":"front left","medical":3,"recovery":35}],
        "minutes":8,"disputes":1,"conceded":1,"interventions":["2.0s   Red flag, stop"],"boycotts":[],"withdrawn":[],
        "protection":1,"facilities":0}})");
    book.submit(session,result);
    const auto& commission=book.campaign()["safety"];
    require(commission["cases"].size()==1 && commission["cases"].at(0)["driver"].get<int>()==first &&
            integer(commission,"credits")==2 && integer(commission,"minutes")==8,
            "Race control did not post the GP1 medical case and stoppage.");
    require(integer(book.campaign()["venues"]["operators"]["Goldstone"],"incidents")==1 &&
            ubv::medicalSummary(book.document(),first)=="Permanent disability   /   out for 8 GP","The venue or driver missed a consequence.");
    const auto relief=grandPrix(book).grid[0].uid;
    require(relief!=first,"The injured driver did not get a reserve.");
    const auto& market=book.document()["market"];
    const auto reserve=std::ranges::find_if(array(market,"drivers"),[&](const Json& row) {
        const auto uid=integer(row,"id");
        return uid!=relief && existingSeat(market,uid)<0 && medicallyFit(book.document(),uid) && !flag(row,"retired");
    });
    require(reserve!=array(market,"drivers").end(),"No alternative relief driver for the fixture.");
    const int reserveId=integer(*reserve,"id");
    ubv::nominateReserve(book,0,reserveId);
    require(grandPrix(book).grid[0].uid==reserveId,"Picking a relief driver did not refile the entry.");
    for (int n=0;n<8;++n) race(book);
    const auto returned=grandPrix(book);
    require(returned.grid[0].uid==first && returned.setup["safety"]["adapted"].at(0).as_bool() &&
            ubv::medicalSummary(book.document(),first)=="Cleared with adapted controls","The driver's adapted return was not fitted.");
    auto light=returned;
    light.setup.as_object().erase("safety");
    const auto adaptation=factory::fit(returned,0).spec.massKg-factory::fit(light,0).spec.massKg;
    require(std::abs(adaptation-ubv::adaptedMassKg)<1e-10,"Adaptive equipment has no vehicle mass.");

    const auto compute=[](double speed,std::uint32_t seed,int protection,int venue) {
        return ubv::assess(2,10.,Strike{speed,3.,HitEnd::front,-1,0,true},seed,protection,venue);
    };
    if (!reference.empty()) {
        const auto original=read_json(reference/"legacy-impact-curves.json");
        const std::array reports{compute(42,1234,1,0),compute(47,1234,1,0),compute(54,1234,1,0),
            compute(54,1234,5,3),compute(65,23198,2,1)};
        for (std::size_t i=0;i<reports.size();++i) {
            const auto& hit=reports[i];
            const auto& former=original.at(i);
            require(hit["medical"]==former["medical"] && hit["recovery"]==former["recovery"] &&
                    hit["site"]==former["site"] && hit["severity"]==former["severity"],"Legacy impact assessment mismatch.");
        }
        const auto imported=Career::open(reference/"legacy-medical.json");
        require(imported.campaign()["safety"]["cases"].size()==2,"Frozen medical records failed to import.");
    }
}

void controlReview(const SessionSpec& spec,Venue venue,DriverModel model) {
    auto fixture=spec;
    fixture.qualifyingRequired=false;
    fixture.setup.as_object().erase("safety");
    const auto setup=[&](int caution) {
        auto match=spec;
        match.setup["safety"]["caution"]=Json::array(Json::Array(gridSize,caution));
        for (auto& person:match.grid) person.attack=.5;
        return match;
    };
    const auto run=[&](auto&& exercise) {
        Weekend week(fixture,venue,model);
        SessionChoice choice;
        choice.sky=Sky::dry;
        week.start(choice);
        while (week.countdown() || week.race().ticks()<120) week.step();
        exercise(week.race());
    };
    run([&](Race& race) {
        ubv::RaceControl control(setup(40));
        race.live()->strike(race,0,Strike{54.,3.,HitEnd::front,-1,0,true});
        control.afterStep(race);
        const auto elapsed=race.elapsed;
        const auto ticks=race.ticks();
        require(control.notice().pending && !control.notice().objectors.empty() && !control.beforeStep(race,false) &&
                race.elapsed==elapsed && race.ticks()==ticks && control.flag(race)=="RED","A medical decision did not hold the race clock.");
        const auto hold=control.notice().delay;
        require(control.act(race,ubv::RaceAction::release) && !control.notice().pending &&
                control.notice().minutes==hold && control.report()["boycotts"].size()==5,
                "An immediate restart did not apply the driver's individual refusal thresholds.");
        for (int i=1;i<6;++i) require(race.live()->entries.at(i).reason=="Boycott","A refusing driver stayed in the race.");
    });
    run([&](Race& race) {
        ubv::RaceControl control(setup(15));
        race.live()->strike(race,0,Strike{54.,3.,HitEnd::front,-1,0,true});
        control.afterStep(race);
        const auto held=control.notice().delay;
        const auto time=race.elapsed;
        require(control.notice().pending && !control.notice().objectors.empty() && !control.beforeStep(race,false) &&
                control.beforeStep(race,true) && !control.notice().pending,"Delegation did not resolve a race stoppage.");
        require(control.notice().disputes==1 && control.notice().conceded==1 && control.notice().minutes==held+15 &&
                control.report()["boycotts"].empty() && race.elapsed==time && control.flag(race)=="YELLOW" &&
                race.live()->director.federationYellowUntil>=race.elapsed+10,
                "Unattended officials lost the extended hold, clean restart or no-passing window.");
    });
    run([&](Race& race) {
        auto response=setup(20);
        response.grid[5].team=0;
        ubv::RaceControl control(response);
        require(control.act(race,ubv::RaceAction::object) && !control.notice().pending && control.notice().conceded==0 &&
                !control.act(race,ubv::RaceAction::object),"Officials accepted a repeated or unsupported objection.");
        race.environment()->sector={.53,.89,.71};
        race.environment()->rain=.9;
        // Use a fresh control meeting to isolate it from the dry objection.
        ubv::RaceControl water(response);
        water.afterStep(race);
        require(water.notice().pending && water.notice().message.find("Standing water")!=std::string::npos,
                "Standing water did not stop the race.");
        require(water.act(race,ubv::RaceAction::withdraw) && water.report()["withdrawn"]==Json::array({0,1,5}) &&
                !water.act(race,ubv::RaceAction::withdraw),"The withdrawal omitted the team's guest entry.");
        require(water.act(race,ubv::RaceAction::object) && water.notice().conceded==1 &&
                water.act(race,ubv::RaceAction::release) && !water.notice().pending,"Wet-weather petition did not reach a restart.");
    });
}


void liveWeekend(const std::filesystem::path& assets) {
    auto book=campaign(23198);
    const auto spec=book.nextSession(assets/"circuits");
    require(spec && spec->kind==SessionKind::Championship,"Missing live GP1 entry.");
    TrainingGround training(drivers::loadModel(assets/"Adelaide.dfai",assets/"data"));
    const auto venue=training.survey(*spec);
    controlReview(*spec,venue,training.drivers());
    Weekend week(*spec,venue,training.drivers());
    SessionChoice qualifying;
    qualifying.run=Run::qualifying;
    qualifying.sky=Sky::dry;
    week.start(qualifying);
    week.drive();
    SessionChoice race;
    race.sky=Sky::dry;
    week.start(race);
    while (week.countdown() || week.race().elapsed<2) week.step();
    require(week.paperTiming() && !week.teamRadio() && !week.liveTelemetry(),"1967 GP1 pit-wall equipment");
    const auto original=week.report().orders[0];
    auto queued=original;
    queued.mixture=(original.mixture+1)%3;
    require(week.order(0,queued) && week.boardPending(0) && week.report().orders[0]==original,
            "Board instructions reached the driver before crossing the line.");
    require(week.requestedOrder(0)==queued && week.order(0,original) && !week.boardPending(0),
            "Restoring the current setting did not cancel the board.");
    require(week.order(0,OrderField::mixture,queued.mixture) &&
            week.order(0,OrderField::pace,(original.pace+1)%3) &&
            week.order(0,OrderField::oil,!original.saveOil),"Could not post independent board orders.");
    const auto requested=week.requestedOrder(0);
    require(requested.mixture==queued.mixture && requested.pace!=original.pace && requested.saveOil!=original.saveOil,
            "Editing one board instruction replaced another.");
    require(week.order(0,OrderField::pace,original.pace) && week.requestedOrder(0).mixture==queued.mixture &&
            week.requestedOrder(0).saveOil!=original.saveOil && week.boardPending(0),
            "Cancelling a pace instruction cleared other board orders.");
    auto& liveRace=week.race();
    const auto crashTime=liveRace.elapsed;
    const Strike impact{42.,3.,HitEnd::front,-1,0,true};
    liveRace.live()->strike(liveRace,0,impact);
    require(liveRace.cars[0].retired && liveRace.live()->entries[0].reason=="Medical stop",
            "The live crash missed the GP1 medical stop.");
    week.drive();
    require(!week.boardPending(0),"Retired driver retained a pit-board order.");
    const auto& result=week.result();
    const auto& reports=result.archive["raceControl"]["reports"];
    const auto& safety=spec->setup["safety"];
    const auto expected=ubv::assess(0,crashTime,impact,spec->seed,integer(safety,"safety"),integer(safety,"facilities"));
    require(reports.at(0)==expected && result.reasons[0]=="Medical stop" && !result.finish[0] &&
            flag(result.archive,"safetyInquiry"),"The live impact was lost at classification.");
    book.submit(*spec,result);
    require(book.campaign()["safety"]["cases"].at(0)["report"]==expected &&
            grandPrix(book).grid[0].uid!=spec->grid[0].uid,"The live impact did not reach the career medical commission.");
    const auto finishers=std::ranges::count_if(result.finish,[](const auto& time) { return time.has_value(); });
    std::cout << "Goldstone live medical stop after " << crashTime << " s, grade " << expected["medical"].dump()
              << ", " << finishers << " finishers and " << reports.size() << " major impact reports.\n";
}
} // namespace

int main(int argc,char** argv) {
    try {
        const auto reference=argc>1 ? std::filesystem::path(argv[1]) : std::filesystem::path();
        appeals(reference);
        caseLifecycle();
        congress(reference);
        safetyCommission(reference);
        if (argc>2) liveWeekend(argv[2]);
        std::cout << "GP1 federation, congress ballot, tribunal amendments and safety commission passed.\n";
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
