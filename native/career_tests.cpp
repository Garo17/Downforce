#include "career.hpp"
#include <algorithm>
#include <cstdlib>
#include <iostream>
#include <numeric>
#include <set>

namespace {
using namespace df;
using namespace df::career;

void check(bool condition,std::string_view message) {
    if (!condition) throw std::runtime_error(std::string(message));
}

void rejects(const auto& command,std::string_view why) {
    try { command(); } catch (const std::exception&) { return; }
    throw std::runtime_error("Accepted invalid case: "+std::string(why));
}

// Synthetic classifications exercise the ledger. The game always supplies
// classifications from the simulator, including for archive and junior heats.
Classification fixture(const SessionSpec& spec,Positions order=carOrder) {
    Classification result;
    result.order=order;
    result.clocks=6600;
    result.qualified=spec.qualifyingRequired;
    result.laps.fill(spec.laps);
    for (std::size_t i=0;i<gridSize;++i) {
        result.finish[static_cast<std::size_t>(order[i])]=50.+double(i);
        if (spec.qualifyingRequired) result.qualifying[i]=48.+double(i);
    }
    if (spec.kind==SessionKind::Championship) result.fastest=std::pair{order[0],45.};
    return result;
}

void book(Career& c,Positions order=carOrder) {
    auto spec=c.nextSession();
    check(spec.has_value(),"Missing next session.");
    c.submit(*spec,fixture(*spec,order));
}

void signPair(Career& c) {
    for (int seat=0;seat<2;++seat) {
        auto available=c.roster();
        if (std::ranges::any_of(available,[&](const Driver& p) { return p.seat==seat; })) continue;
        auto p=std::ranges::min_element(available,{},[](const Driver& driver) { return driver.seat ? 1000 : driver.asking; });
        check(p!=available.end() && !p->seat,"Missing a free driver.");
        const auto offer=c.quote(seat,p->id,p->asking,0,1);
        c.sign(seat,p->id,offer.counter,0,1);
    }
    c.registerSeason();
}

void championship(const std::filesystem::path& home) {
    auto settings=defaultsFor(Mode::Championship);
    settings.seed=0xfffffff8;
    auto c=Career::create(settings);
    const auto initial=c.nextSession();
    check(initial && initial->year==1967 && initial->track=="Goldstone" && initial->laps==5,"Incorrect first championship round.");
    auto broken=fixture(*initial);
    broken.order[1]=0;
    rejects([&] { c.submit(*initial,broken); },"duplicate classified driver");
    broken=fixture(*initial);
    broken.completed=false;
    rejects([&] { c.submit(*initial,broken); },"incomplete race");
    check(c.rounds()==0,"Invalid result changed the championship.");
    c.submit(*initial,fixture(*initial));
    rejects([&] { c.submit(*initial,fixture(*initial)); },"duplicate round submission");
    check(c.nextSession()->seed==1001u,"Championship round seed did not wrap.");
    for (int i=1;i<11;++i) book(c);
    const auto drivers=c.standings();
    const auto teams=c.standings(true);
    check(drivers.front().points==90 && drivers.front().gross==99 && drivers.front().dropped==std::vector{10},"Incorrect dropped driver result.");
    check(teams.front().points==165 && teams.front().dropped.empty(),"Constructor dropped a result.");
    auto noFinish=c.nextSession();
    auto retirement=fixture(*noFinish);
    retirement.finish={};
    retirement.laps={};
    retirement.fastest.reset();
    retirement.reasons.fill("Retired");
    c.submit(*noFinish,retirement);
    check(c.complete() && !c.nextSession(),"Championship never completed.");
    check(c.standings().front().retirements==1 && c.standings().front().points==90,"All-retired round scored points.");
    const auto path=home/"championship.json";
    c.save(path);
    check(Career::open(path).document()==c.document(),"Championship failed native save and load.");
    auto damaged=c.document();
    damaged["records"].at(3)["grid"].at(0)=4;
    rejects([&] { Career::load(damaged); },"altered championship record");
}

void quickCareer() {
    auto c=Career::create(defaultsFor(Mode::Quick));
    check(c.funds()==345 && c.reserved()==40 && c.winter() && !c.nextSession(),"Incorrect Quick Career founding.");
    rejects([&] { c.registerSeason(); },"vacant player seats");
    bool allSeasons=false;
    for (int y=firstYear;y<=lastHistoricalYear;++y) {
        check(c.year()==y && c.winter(),"Quick Career skipped a winter.");
        check(c.rules().turboAllowed==(y>=1977 && y<=1988),"Wrong era induction rule.");
        check(c.rules().turboRequired==(y==1986),"Wrong turbo mandate.");
        check(c.rules().refuelling==!(y>=1984 && y<=1993),"Wrong historical refuelling rule.");
        if (y==1977) { c.setTurbo(true); c.setGround(true,{0,2}); }
        if (y==1981) check(c.rules().minimumRideMm==60,"Ride-height rule did not take effect.");
        if (y==1988) check(c.rules().manifoldBar==2.5 && c.rules().tank(true)==150 && !c.rules().tank(false),"Wrong 1988 fuel or boost rule.");
        if (y==1989) rejects([&] { c.setTurbo(true); },"banned turbo");
        signPair(c);
        auto spec=c.nextSession();
        check(spec && spec->qualifyingRequired && spec->grid[0].name!="Kit Arden","Career grid did not use signed drivers.");
        auto unqualified=fixture(*spec);
        unqualified.qualified=false;
        rejects([&] { c.submit(*spec,unqualified); },"unqualified career result");
        for (int n=0;n<12;++n) book(c);
        check(c.standings(true).front().name=="Meridian" && c.standings().front().points==90,"Quick Career did not score the season.");
        if (y<lastHistoricalYear) {
            const auto former=c.standings().front().name;
            c.advance();
            check(c.standings(false,{},y).front().name==former,"Winter transfer rewrote an archived championship.");
            check(c.funds()==430,"Wrong sponsor, prize or capped cash carryover.");
        } else allSeasons=true;
    }
    check(allSeasons && c.complete() && !c.decisionDue(),"Quick Career 1999 finale was incomplete.");
    check(c.document()["market"]["finished"].as_bool(),"Quick Career failed to bank the final driver results.");
    rejects([&] { c.advance(); },"Quick Career extension beyond 1999");
}

void gp1(const std::filesystem::path& home) {
    auto settings=defaultsFor(Mode::GP1);
    settings.seed=23198;
    settings.name="Team Eclipse";
    settings.laps=1;
    settings.ironman=true;
    write_json_atomic(home/"gp1.json",Json::parse(R"({"rules":{"points":[10,7,6,4,2,0],"drop":1},"rivals":["Red Arrow","Lilac"]})"));
    auto c=Career::create(settings,Config::load(home));
    check(!c.founded() && c.nextSession()->year==1947 && c.nextSession()->track=="Mozarelli","Invalid historical opening.");
    check(c.nextSession({},home)->path.empty(),"A local data folder hid the bundled circuit.");
    rejects([&] { c.sign(0,0,30,0,1); },"signing before historical handover");
    for (int i=0;i<40;++i) {
        const auto spec=c.nextSession();
        check(spec && spec->kind==SessionKind::Historical && spec->year==1947+i/2 && spec->round==i%2,
              "Incorrect history year, meeting or seat count.");
        c.submit(*spec,fixture(*spec));
        if (i==15) {
            const auto file=home/"campaign.json";
            c.save(file);
            auto restored=Career::open(file);
            check(restored.nextSession()->seed==c.nextSession()->seed,"Historical resume lost its place.");
            c=std::move(restored);
        }
    }
    check(c.founded() && c.winter() && c.ironman() && c.teams()[1]=="Red Arrow","Historical handover ignored the charter.");
    check(c.campaign()["past"]["grids"].size()==20,"Lost historical opening roster or staff archive.");
    c.sponsorJunior(0);
    signPair(c);
    auto roster=c.roster();
    auto guest=std::ranges::find_if(roster,[](const Driver& driver) { return !driver.seat; });
    check(guest!=roster.end(),"No guest available.");
    c.fileEntries({EntryKind::Guest,guest->id,5});
    const auto event=c.nextSession();
    check(event->grid[5].team==0 && !event->grid[5].nominated,"Incorrect guest nomination.");
    c.mutate([](Json& data) { data["season"]["checkpoint"]=Json::object({{"native",true}}); });
    rejects([&] { c.fileEntries({EntryKind::Guest,guest->id,1}); },"changing a race nomination after qualifying opened");
    auto classified=fixture(*event,{5,3,0,2,1,4});
    classified.learning[5]=Json::object({{"visits",3}});
    c.submit(*event,classified);
    check(c.standings().front().name==guest->name && c.standings().front().points==10,"Guest failed to score driver points.");
    const auto constructors=c.standings(true);
    check(std::ranges::find(constructors,0,&Standing::index)->points==8,"Guest incorrectly scored team points.");
    check(c.campaign()["memories"][guest->name]["visits"].get<int>()==3,"Driver experience was lost.");
    const auto last=c.lastStart(guest->id);
    check(last && last->team=="Team Eclipse" && last->position==1 && last->frame,"Guest start lost its team or chassis identity.");
    check(c.retrospective().firstWin->driver==guest->name,"Retrospective missed an un-nominated guest win.");
    auto junior=c.nextSession();
    check(junior && junior->kind==SessionKind::Junior && junior->track=="Aleph_Park","Junior heat not due before round two.");
    const auto juniorChampion=junior->grid[0].name;
    const auto jrNation=junior->grid[0].nation;
    while (!c.complete()) book(c);
    check(c.campaign()["academy"]["races"].size()==3,"Junior championship did not complete.");
    c.advance();
    const auto nextRoster=c.roster();
    const auto graduate=std::ranges::find(nextRoster,juniorChampion,&Driver::name);
    check(graduate!=nextRoster.end() && graduate->nation==jrNation,"Junior champion did not receive a GP1 licence.");
    write_json_atomic(home/"gp1.json",Json::parse(R"({"rules":{"points":[true]}})"));
    rejects([&] { Config::load(home); },"invalid points in local mod");
    check(Career::load(c.document()).rules().points[0]==10,"Saved data pack did not freeze the campaign rules.");
    for (int y=1968;y<=1999;++y) {
        check(c.year()==y && c.winter(),"GP1 skipped a winter.");
        signPair(c);
        while (!c.complete()) book(c);
        if (y<1999) c.advance();
    }
    check(c.decisionDue(),"GP1 did not offer the 1999 decision.");
    auto retirement=Career::load(c.document());
    retirement.retire();
    check(retirement.retired() && !retirement.nextSession() && !retirement.decisionDue(),"Retirement did not seal the campaign.");
    rejects([&] { retirement.advance(); },"advance after principal retirement");
    const auto original=c.teams(1967);
    const auto ideas=c.campaign()["innovation"]["concepts"].size();
    c.advance();
    check(c.year()==2000 && c.rules().year==1999 && c.winter() && c.teams(1967)==original,"2000 continuation lost the era or archives.");
    check(c.document()["history"].size()==33 && c.campaign()["archive"]["races"].size()==396 &&
          c.campaign()["academy"]["races"].size()==99,"Incomplete multi-decade GP1 archive.");
    check(c.campaign()["chassis"]["starts"].size()==396 && c.campaign()["innovation"]["concepts"].size()==ideas+1,
          "Future winter lost chassis identities or a new research direction.");
    signPair(c);
    book(c);
    c=Career::load(c.document());
    check(c.year()==2000 && c.rounds()==1,"Continuation beyond 1999 failed to reload.");
    const auto setup=c.nextSession();
    const auto current=c.document();
    rejects([&] { c.submit(*setup,fixture(*setup),[](Json& data) {
        data["campaign"]["chassis"]["starts"].as_array().back().at(0)=0x7fffffff;
    }); },"specialist transaction wrote an invalid archive index");
    check(c.document()==current,"Failed archive transaction erased a result or changed the career.");
}

void migration(const std::filesystem::path& fixtures) {
    const std::array files{"legacy-quick-opening.json","legacy-gp1-charter.json","legacy-gp1-mid-history.json",
        "legacy-gp1-opening-season.json","legacy-gp1-mid-season.json","legacy-gp1-second-winter.json","legacy-championship.json"};
    for (auto file:files) {
        try {
            const auto raw=read_json(fixtures/file);
            auto migrated=Career::load(raw);
            check(migrated.document()==raw,"Legacy file lost fields during migration.");
            check(Career::load(Json::parse(migrated.document().dump())).document()==migrated.document(),"Legacy roundtrip changed persisted state.");
            if (migrated.nextSession()) book(migrated);
        } catch (const std::exception& error) {
            throw std::runtime_error(std::string(file)+": "+error.what());
        }
    }
    auto settings=defaultsFor(Mode::Quick);
    settings.seed=23198;
    settings.name="Team Eclipse";
    settings.laps=1;
    auto native=Career::create(settings);
    const auto legacy=read_json(fixtures/files[0]);
    check(native.document()["market"]==legacy["market"],"Seeded opening drivers differ from the original game.");
    check(native.document()["teams"]==legacy["teams"] && native.document()["designs"]==legacy["designs"],"Seeded rivals differ from the original game.");
    auto original=legacy;
    original["version"]=1;
    for (auto field:{"aero","turbo","turbo_rounds"}) original.as_object().erase(field);
    original["native_extension"]=Json::object({{"opaque",1}});
    const auto upgraded=Career::load(original);
    check(upgraded.document()["version"].get<int>()==3 && upgraded.document()["native_extension"]==original["native_extension"],
          "Legacy version conversion did not preserve extension fields.");
    settings.mode=Mode::GP1;
    native=Career::create(settings);
    auto charter=read_json(fixtures/files[1]);
    check(Config().document()==charter["campaign"]["config"],"Bundled native data pack differs from the legacy charter.");
    check(native.campaign()["past"]==charter["campaign"]["past"],"Seeded historical entry differs from the original game.");
    check(native.campaign()["academy"]==charter["campaign"]["academy"],"Seeded junior entry differs from the original game.");
    for (int i=0;i<13;++i) book(native);
    auto midway=read_json(fixtures/files[2]);
    check(native.campaign()["past"]==midway["campaign"]["past"],"Historical races or workshop transfers differ from the original game.");
    for (int i=13;i<40;++i) book(native);
    auto firstSeason=read_json(fixtures/files[3]);
    check(native.campaign()["past"]==firstSeason["campaign"]["past"],"The 1967 handover differs from the original game.");
    check(native.document()["teams"]==firstSeason["teams"] && native.document()["designs"]==firstSeason["designs"],
          "Historical champions or designs failed to carry into the 1967 entry.");
}

} // namespace

int main(int argc,char** argv) {
    try {
        check(argc==2 || argc==3,"Usage: career-tests.exe <isolated scratch dir> [legacy fixture dir]");
        const auto home=std::filesystem::path(argv[1]);
        std::filesystem::create_directories(home);
        championship(home);
        std::cout<<"Championship ledger passed\n";
        quickCareer();
        std::cout<<"Quick Career, 1967–1999, passed\n";
        gp1(home);
        std::cout<<"GP1 history, 33 seasons, 1999 retirement and 2000 continuation passed\n";
        if (argc==3) {
            migration(argv[2]);
            std::cout<<"Legacy save roundtrips and seeded grids passed\n";
        }
        return 0;
    } catch (const std::exception& e) {
        std::cerr<<"Career regression failed: "<<e.what()<<'\n';
        return 1;
    }
}
