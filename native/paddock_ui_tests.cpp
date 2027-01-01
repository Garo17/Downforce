#include "window.hpp"
#include "capture.hpp"
#include "paddock_ui_internal.hpp"
#include "grid_networks.hpp"
#include "federation.hpp"
#include "factory.hpp"
#include <algorithm>
#include <fstream>
#include <iostream>

namespace {
using namespace df;
using namespace df::ui;
using namespace df::desktop;

void check(bool value,std::string_view failure) {if (!value) throw std::runtime_error(std::string(failure));}

void classify(Book& c) {
    const auto spec=c.nextSession();
    check(spec.has_value(),"No scheduled race for the native ledger fixture.");
    career::Classification result;
    result.clocks=6600;
    result.qualified=spec->qualifyingRequired;
    for (int i=0;i<6;++i) {
        result.laps[i]=spec->laps;
        result.finish[i]=50.+i;
        if (result.qualified) result.qualifying[i]=48.+i;
    }
    if (spec->kind==career::SessionKind::Championship) result.fastest=std::pair{0,45.};
    c.submit(*spec,result);
}

void signAndRegister(Book& c) {
    for (int seat=0;seat<2;++seat) {
        const auto candidates=c.roster();
        if (std::ranges::any_of(candidates,[=](const career::Driver& driver){return driver.seat==seat;})) continue;
        const auto person=std::ranges::min_element(candidates,{},[](const career::Driver& driver){return driver.seat?1000:driver.asking;});
        check(person!=candidates.end() && !person->seat,"No available driver for the test constructor.");
        const auto offer=c.quote(seat,person->id,person->asking,0,1);
        check(c.sign(seat,person->id,offer.counter,0,1).accepted,"The native opening fixture could not sign a driver.");
    }
    c.registerSeason();
}

Book opening(Mode mode) {
    auto settings=career::defaultsFor(mode);
    settings.seed=23198;settings.laps=1;settings.weather="dry";settings.name="Team Eclipse";
    auto c=Book::create(settings);
    while (!c.founded()) classify(c);
    signAndRegister(c);
    return c;
}

Book gpOpening(const fs::path& fixtures) {
    const auto file=fixtures/"legacy-gp1-opening-season.json";
    return fs::is_regular_file(file)?Book::open(file):opening(Mode::GP1);
}

Book gpMid(const fs::path& fixtures) {
    const auto file=fixtures/"legacy-gp1-mid-season.json";
    if (fs::is_regular_file(file)) return Book::open(file);
    auto c=gpOpening(fixtures);
    while (c.rounds()<6) classify(c);
    return c;
}

Book secondWinter(Book c) {
    while (!c.complete()) classify(c);
    c.advance();
    return c;
}

struct Checks {
    Front& f;
    Window& window;
    fs::path pictures;
    fs::path scratch;
    int files=0;

    void draw(std::string_view name={}) {
        f.render(width,height);
        gl::check("Paddock frame");
        check(f.error.empty(),f.page+" / "+f.error);
        if (!name.empty()) capturePng(pictures/(std::string(name)+".png"),width,height);
        window.flip();
    }
    void open(std::string_view route,std::string_view shot={}) {
        f.issue(std::string(route));
        draw(shot);
        check(f.page==route,"Wrong route for "+std::string(route)+" / "+f.page);
    }
    void attach(Book book) {
        const auto home=scratch/("case-"+std::to_string(++files));
        f.file=std::make_unique<storage::RollingFile>(home,storage::Shelf::career);
        f.file->create(book,f.file->exists());
        f.book=std::move(book);
        f.states.erase("paddock-ui");
        f.states.erase("staff-ui");
        f.states.erase("paddock-archived-from");
        f.landing();
        draw();
    }
    bool has(std::string_view id) const {return std::ranges::find(f.b.links,id,&Link::id)!=f.b.links.end();}
    void click(std::string_view id,std::string_view shot={}) {
        const auto found=std::ranges::find(f.b.links,id,&Link::id);
        check(found!=f.b.links.end(),f.page+" missing "+std::string(id));
        const auto box=found->bounds;
        check(box.w>0 && f.b.action({box.cx(),box.cy()})==id,"Unreachable control "+std::string(id));
        f.click(width,height,int(box.cx()),int(box.cy()));
        draw(shot);
    }
    void key(int code,std::string_view route) {
        f.key(code);
        f.held[code]=false;
        draw();
        check(f.page==route,"Keyboard route did not lead to "+std::string(route));
    }
    void persisted() const {
        storage::RollingFile reopened(f.file->primary().parent_path().parent_path(),storage::Shelf::career);
        check(reopened.open().book.document()==f.book->document(),"Paddock change did not survive reopening the rolling file.");
    }
};

void archive(Checks& u,const fs::path& repository,const fs::path& output) {
    const auto fixtures=repository/"build"/"career-check";
    const auto quick=output/"quick-archive.json";
    u.attach(fs::is_regular_file(quick)?Book::open(quick):secondWinter(opening(Mode::Quick)));
    u.open("archive","Quick career history");
    if (u.has("past-1967")) {
        u.click("past-1967","Quick historical standings");
        u.click("history-detail-1");u.click("history-round-");
        u.click("history-detail-2","Quick historical ledger");
        u.key(VK_ESCAPE,"archive");
    }
    u.open("retrospective");
    const auto winterFile=fixtures/"legacy-gp1-second-winter.json";
    u.attach(fs::is_regular_file(winterFile)?Book::open(winterFile):secondWinter(gpOpening(fixtures)));
    u.open("archive","GP1 career history");
    const auto mid=gpMid(fixtures);
    u.attach(mid);
    const auto original=u.f.book->document();
    u.key(VK_F4,"paddock");u.draw("Home & freight");
    u.key(VK_DOWN,"paddock-entries");u.draw("Race entries");
    u.key(VK_DOWN,"staff-academy");u.draw("Junior team");
    u.open("staff-junior-results","Junior results");
    u.open("staff-tyres","Tyre suppliers");
    u.open("paddock-clubs","National clubs");u.key(VK_TAB,"staff-profile");
    u.open("paddock-regulations","Regulations");
    u.open("paddock-protests","Protests");
    u.open("paddock-safety","Race safety");
    u.open("paddock-hosts","Hosting rights");
    u.open("paddock-works","Circuit works");
    u.open("paddock-archives","GP1 results");
    if (u.has("arc-see-press")) {u.click("arc-see-press");u.key(VK_ESCAPE,"paddock-archives");}
    u.click("arc-toggle-results","GP1 standings");
    u.click("arc-toggle-results");u.click("arc-results-2","GP1 lap records");
    u.click("arc-results-0");u.click("arc-see-photo","Photographs");
    u.click("arc-photo-frame");u.click("arc-frame-");
    u.open("paddock-chassis","Chassis register");
    u.open("paddock-personnel","Personnel");
    u.click("arc-people-mode","Personnel staff rolls");u.click("arc-people-mode");
    u.open("paddock-constructors","Constructors");u.click("arc-makers-mode","Constructor manufacturers");
    u.open("paddock-contracts","Contracts");
    u.click("arc-contract-driver");check(u.f.page=="paddock-personnel","Contract could not open its driver's record.");
    u.open("paddock-contracts");u.click("arc-contract-kind+");
    u.open("paddock-prehistory","Pre-1967");u.click("cup-entries","Pre-1967 entry papers");
    u.open("retrospective","Principal report");
    check(u.f.book->document()==original,"Archive navigation changed the career.");
    u.click("ambition+");u.key(VK_UP,"retrospective");u.click("set-goal");
    check(u.f.book->campaign()["ambition"]==Json(1) && u.f.book->campaign()["legacy"]["target"]==Json(2),"Ambition and target were not written.");
    u.persisted();
    const auto hearing=repository/"build"/"federation-check"/"legacy-121-hearing.json";
    auto caseBook=fs::is_regular_file(hearing)?Book::open(hearing):mid;
    if (!fs::is_regular_file(hearing)) federation::lodge(caseBook,1,federation::grounds.front(),true);
    u.attach(caseBook);
    u.open("paddock-hearings","Hearings");
}

void decisions(Checks& u,const fs::path& fixtures) {
    u.attach(gpOpening(fixtures));
    u.open("paddock-entries");u.click("lic-1");u.click("omit-0");
    const auto guest=u.f.book->campaign()["invitation"]["driver"];
    if (u.has("guest+")) {u.click("guest+");check(u.f.book->campaign()["invitation"]["driver"]!=guest,"Guest selector changed no driver.");}
    const auto& filed=u.f.book->season()["register"]["filed"];
    check(filed["kind"]==Json("Guest") && filed["nominated"][0]==Json(false) && filed["nominated"][5]==Json(true),
        "Guest nomination did not amend the entry sheet.");
    u.open("paddock-clubs");u.click("meet");
    check(u.f.book->campaign()["federation"]["campaigns"].size()==1,"Club delegation was not recorded.");
    u.open("paddock-regulations");u.click("vote-2");u.click("seek");
    const auto& accepted=u.f.book->campaign()["federation"]["motions"][0];
    check(accepted["vote"]==Json(1) && accepted["canvassed"].size()==1,"Congress failed to store the vote and canvass.");
    for (int i=0;!u.has("propose") && i<7;++i) u.click("measure+");
    const auto before=u.f.book->campaign()["federation"]["motions"].size();
    u.click("propose");
    check(u.f.book->campaign()["federation"]["motions"].size()==before+1,"Motion was not tabled.");
    u.open("paddock-safety");u.click("grant");
    check(!u.f.book->campaign()["safety"]["funded"].empty(),"Safety grant was not funded.");
    u.open("paddock-hosts");u.click("venue-endorse");
    check(!u.f.book->campaign()["venues"]["endorsement"].as_string().empty(),"Venue endorsement was not filed.");
    u.open("paddock-works");
    const std::array projects{"venue-fund-Chicane","venue-fund-Runoff","venue-fund-Facilities"};
    bool placed=false;
    for (int i=0;i<24 && !placed;++i) {
        if (u.has(projects[0])) {u.click(projects[0]);placed=true;}
        else u.click("venue-select+");
    }
    if (!placed) for (const auto project:projects) if (u.has(project)) {u.click(project);placed=true;break;}
    check(placed,"No surveyed circuit accepted a co-funding pledge.");
    u.open("paddock-protests");u.click("lodge");
    check(u.f.page=="paddock-hearings" && u.f.book->campaign()["tribunal"]["cases"].size()==1,"Technical protest did not open its docket.");
    u.persisted();

    auto finished=*u.f.book;
    std::string stem,project;
    for (const auto& [name,row]:finished.campaign()["venues"]["operators"].as_object()) if (!row["pledged"].as_string().empty()) {
        stem=name;project=row["pledged"].as_string();break;
    }
    check(!stem.empty(),"The works pledge did not survive on the operator accounts.");
    const auto beforeWorks=finished.campaign()["venues"]["operators"][stem];
    while (!finished.complete()) classify(finished);
    finished.advance();
    const auto& afterWorks=finished.campaign()["venues"]["operators"][stem];
    const bool built=project=="Facilities"?afterWorks["facilities"].get<int>()==beforeWorks["facilities"].get<int>()+1:
        (afterWorks["works"].get<int>()&(project=="Runoff"?1:2))!=0;
    check(built && afterWorks["pledged"].as_string().empty(),"Promoter failed to commission the funded circuit works.");
}

void practiceNomination(Checks& u,const fs::path& fixtures) {
    auto c=gpOpening(fixtures);
    auto candidates=paddock::eligible(c);
    check(!candidates.empty(),"No guest driver for the suspended practice fixture.");
    c.fileEntries({career::EntryKind::Guest,candidates.front(),5,{},false});
    const auto spec=c.nextSession(u.f.root/"circuits",u.f.home);
    check(spec.has_value(),"No GP1 session for suspended practice.");
    const auto venue=u.f.ground.survey(*spec);
    journal::Recording recovered(*spec,venue,u.f.ground.drivers());
    SessionChoice p;p.run=Run::practice;p.seat=0;
    recovered.start(p);
    for (int i=0;i<270;++i) recovered.step({.7,0,.06});
    recovered.checkpoint(c);
    const auto before=recovered.snapshot();
    u.attach(c);u.open("paddock-entries");
    check(!u.has("lic-0") && u.has("omit-1"),"Practice should allow only the scoring nomination to change.");
    u.click("omit-1");u.persisted();
    u.draw("Guest nominations during practice");
    const auto changed=u.f.book->nextSession();
    check(changed && !changed->grid[1].nominated && changed->grid[5].nominated,"The amended entry did not place both scoring nominations.");
    const auto& after=changed->checkpoint;
    for (auto key:{"inputs","commands","state","ticks","drivers","circuit"})
        check(before[key]==after[key],std::string("Nomination changed saved practice ")+key);
    auto reopened=journal::Recording::resume(*changed,venue,u.f.ground.drivers());
    check(reopened.snapshot()==after && reopened.inputs().size()==270,"Practice replay changed after the nomination.");
    reopened.act(journal::Command::practiceEnd);
    SessionChoice q;q.run=Run::qualifying;
    reopened.start(q);reopened.checkpoint(*u.f.book);
    u.f.refresh();u.draw();
    check(!u.has("omit-1"),"Qualifying should close constructor nominations.");
}

void drawingLink(Checks& u) {
    auto c=secondWinter(opening(Mode::GP1));
    factory::fileBrief(c,0);
    factory::decideDrawing(c,1968,0,false);
    factory::decideDrawing(c,1968,1,true);
    factory::compareDrawings(c,1968,0,{0,1},[](const auto&,std::size_t,const auto&,const auto&) {
        factory::TrialLap a{54.,250.,160.,{18.,18.,18.}},b{53.4,252.,163.,{17.8,17.8,17.8}};
        a.speeds.fill(182.);b.speeds.fill(185.);
        return factory::Trial{a,b};
    });
    factory::releaseDrawing(c,1968,1);
    signAndRegister(c);
    factory::assignDrawing(c,1968,0);
    classify(c);
    const auto frame=c.campaign()["chassis"]["starts"].as_array().back()[0].get<int>();
    c=secondWinter(std::move(c));
    factory::fileBrief(c,1); // The latest brief differs from the one fitted to this frame.
    u.attach(c);
    u.open("paddock-chassis");
    u.f.state<paddock::Visit>("paddock-ui").frame=frame;
    u.draw();
    u.click("arc-chassis-drawing","Archived engineering drawing");
    check(u.f.page=="design-briefs" && !u.has("brief-years+") && !u.has("assign-drawing") && !u.has("file-brief") && u.has("design-sheet1"),
        "The chassis failed to open its specific read-only drawing.");
    u.key(VK_ESCAPE,"paddock-chassis");
    check(u.f.book->document()==c.document(),"Opening an archived engineering drawing modified the career.");
}

void finale(Checks& u,const fs::path& fixture,bool screenshots) {
    const auto c=Book::open(fixture);
    u.attach(c);
    if (screenshots) {
        u.open("paddock-archives");
        u.f.state<paddock::Visit>("paddock-ui").year=1986;
        u.draw("1986 archive document");
    }
    u.open("calendar");u.key(VK_RETURN,"retrospective");
    if (screenshots) u.draw("1999 retrospective");
    u.click("retire",screenshots?"1999 retirement":"");u.click("keep-reviewing");
    check(!u.f.book->retired(),"Cancel retired the principal.");
    u.click("future",screenshots?"2000 entry":"");u.click("confirm-decision");
    check(u.f.book->year()==2000 && u.f.book->rules().year==1999 &&
        u.f.book->campaign()["archive"]["races"].size()==396 && !u.f.book->retired(),"Continuing lost the clock, archive or formula.");
    u.persisted();
    u.attach(c);
    u.open("retrospective");u.click("retire");u.click("confirm-decision",screenshots?"Retired archive":"");
    check(u.f.book->retired() && !u.f.book->nextSession(),"Retirement did not freeze the grand prix schedule.");
    u.persisted();
    u.key('H',"paddock-archives");
    check(!u.has("paddock-clubs"),"The retired desk exposed the live Federation department.");
    u.key(VK_ESCAPE,"retrospective");
}

void film(Checks& u,const fs::path& repo,const fs::path& output) {
    const auto fixtures=repo/"build"/"career-check";
    const auto mid=gpMid(fixtures);
    auto first=gpOpening(fixtures);
    auto spec=first.nextSession(u.f.root/"circuits",u.f.home);
    check(spec && spec->kind==career::SessionKind::Championship,"Expected an opening championship round.");
    const auto venue=u.f.ground.survey(*spec);
    Weekend weekend(*spec,venue,u.f.ground.drivers());
    weekend.delegate();
    const auto result=weekend.result();
    const auto& plates=result.archive["exposures"];
    check(plates.is_array() && plates.size()==6 && plates.at(0)["terrain"].as_string().size()==960,
        "The actual delegated Grand Prix did not capture six film exposures.");
    first.submit(*spec,result);
    u.attach(first);u.persisted();
    check(u.f.book->campaign()["archive"]["races"][0]["exposures"]==plates,"Film exposures changed after banking the race.");
    u.open("paddock-photos","Actual race photographs");u.click("arc-seat-3");u.click("arc-photo-result");
    // The comparison holds classifications constant and develops the same physical film plate on both sides.
    auto display=mid;
    display.mutate([&](Json& d){d["campaign"]["archive"]["races"].as_array().back()["exposures"]=plates;});
    u.attach(display);u.open("paddock-photos","Developed photograph");
    std::ofstream f(output/"film.json",std::ios::binary);
    f<<plates.dump();
}
}

int wmain(int argc,wchar_t** argv) try {
    check(argc==4,"Usage: paddock-ui-tests REPOSITORY ASSETS OUTPUT");
    check(GetEnvironmentVariableW(L"DOWNFORCE_HOME",nullptr,0)>0,"Set DOWNFORCE_HOME to an isolated test directory.");
    const auto repo=fs::absolute(argv[1]),root=fs::absolute(argv[2]),out=fs::absolute(argv[3]);
    const auto home=storage::homeDirectory();
    fs::create_directories(out/"current");
    fs::create_directories(home);
    Window w(GetModuleHandleW(nullptr),true);
    Front f(root,home,drivers::loadModel(root/"Adelaide.dfai",root/"data"),true,true);
    Checks u{f,w,out/"current",home/"Paddock tests"};
    archive(u,repo,out);std::cout<<"Archives and navigation passed.\n"<<std::flush;
    decisions(u,repo/"build"/"career-check");std::cout<<"Grid, Congress, safety and venue saves passed.\n"<<std::flush;
    practiceNomination(u,repo/"build"/"career-check");std::cout<<"Practice nomination retained exact replay and closed at qualifying.\n"<<std::flush;
    drawingLink(u);std::cout<<"Chassis drawing cross-reference opens the read-only period issue.\n"<<std::flush;
    const auto real=repo/"build"/"port-verification"/"season-2"/"career.json";
    const auto reference=out/"original-finale.json";
    if (fs::is_regular_file(real) || fs::is_regular_file(reference)) {
        if (fs::is_regular_file(real)) finale(u,real,!fs::is_regular_file(reference));
        if (fs::is_regular_file(reference)) finale(u,reference,true);
        std::cout<<"Retirement and post-1999 review passed.\n"<<std::flush;
    }
    film(u,repo,out);std::cout<<"Real weekend film capture and archive reopen passed.\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<"\n";
    return 1;
}
