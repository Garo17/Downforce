#include "window.hpp"
#include "broadcast.hpp"
#include "capture.hpp"
#include "factory.hpp"
#include "front.hpp"
#include <algorithm>
#include <chrono>
#include <iostream>

using namespace df;
using namespace df::desktop;
using namespace df::ui;

namespace {
void require(bool okay,std::string reason) {
    if (!okay) throw std::runtime_error(std::move(reason));
}

struct Review {
    Front& f;
    Window& window;
    const fs::path& images;
    bool before;

    void draw(std::string_view name={}) {
        require(f.error.empty(),f.page+" / "+f.error);
        f.render(width,height);
        require(f.error.empty(),f.page+" / "+f.error);
        gl::check("Historical championship test");
        if (!name.empty()) capturePng(images/((before?"before-":"after-")+std::string(name)+".png"),width,height);
        window.flip();
    }
    void settle() {
        const auto deadline=std::chrono::steady_clock::now()+std::chrono::minutes(5);
        while (f.busy() && std::chrono::steady_clock::now()<deadline) {
            std::this_thread::sleep_for(std::chrono::milliseconds(5));
            f.tick(0);
        }
        require(!f.busy(),"Championship worker timed out.");
        draw();
    }
    void key(int input) {
        f.key(input);
        f.held.at(input)=false;
        settle();
    }
    void click(std::string_view id) {
        const auto link=std::ranges::find(f.b.links,id,&Link::id);
        require(link!=f.b.links.end(),"Missing "+std::string(id)+" on "+f.page);
        const auto box=link->bounds;
        require(f.b.action({box.cx(),box.cy()})==id,"Overlapped control "+std::string(id));
        f.click(width,height,int(box.cx()),int(box.cy()));
        settle();
    }
};

void baseline(Review& r) {
    r.key('Y');r.click("year-1981");r.key('N');r.draw("power");
    r.key('F');r.click("works-car0");r.click("floor-ride2");r.click("works-car1");r.click("floor-ride0");r.draw("floor");
    r.key('S');r.key('7');r.key('3');r.draw("suspension");r.key(VK_RETURN);
    r.key(VK_F2);r.key('2');r.draw("brakes");r.key(VK_RETURN);
    r.key(VK_F3);r.click("gear-count2");r.key(VK_OEM_PLUS);r.draw("gears");r.key(VK_RETURN);
    r.key(VK_ESCAPE);r.key('C');r.draw("entry");
    r.click("laps1");r.click("dry");r.click("off");r.key(VK_RETURN);r.draw("calendar");
    r.key(VK_RETURN);r.draw("weekend");
    r.key('R');r.key(VK_RETURN);
    for (int tick=0;tick<451;++tick) r.f.tick(1./120);
    r.key('V');
    r.draw("race");
    r.key(VK_ESCAPE);r.key('D');r.key('3');r.key('D');r.key('1');r.draw("progress");

    // The old port could import a historical save and start a native journal
    // with its existing bare car. Preserve this exact checkpoint for replay.
    auto options=career::defaultsFor(Mode::Championship);
    options.seed=1967;options.laps=1;options.weather="dry";options.reliability="off";
    auto old=Book::create(options);
    old.mutate([](Json& season){season["formula"]=Json::object({{"year",1981},{"turbo",false}});});
    storage::RollingFile output(r.f.home.parent_path()/"prior-native",storage::Shelf::season);
    output.create(old);
    const auto entry=*old.nextSession(r.f.root/"circuits");
    journal::Recording run(entry,r.f.ground.survey(entry),r.f.ground.drivers());
    SessionChoice race;race.run=Run::race;
    run.start(race);
    for (int tick=0;tick<451;++tick) run.step();
    run.checkpoint(old);
    output.save(old);
}

#ifndef DF_ERA_BASELINE
void checkFormula() {
    auto options=career::defaultsFor(Mode::Championship);
    auto defaults=*Book::create(options).nextSession();
    require(defaults.year==1967 && !defaults.grid[0].turbo && !defaults.grid[0].tunnels && !defaults.setup.contains("wings"),
            "The original wingless 1967 championship changed.");
    for (int year=1977;year<=1989;++year) {
        const auto rules=career::periodRules(year);
        for (bool turbo:{false,true}) {
            const bool legal=(!turbo || rules.turboAllowed) && (turbo || !rules.turboRequired);
            std::optional<Book> book;
            try {book=Book::enterChampionship(options,{year,turbo,rules.tunnelsAllowed});}
            catch (const std::runtime_error&) {if (legal) throw;}
            require(bool(book)==legal,"The registration accepted an illegal engine formula.");
            if (!book) continue;
            const auto entry=*Book::load(book->document()).nextSession();
            const auto car=factory::fit(entry,0);
            const auto rival=factory::fit(entry,5);
            require(entry.year==year && car.spec.year==year && car.wing.stage==3 && rival.wing.stage==3 &&
                    bool(car.spec.turbo)==turbo && car.spec.rules.refuelling==rules.refuelling &&
                    car.spec.rules.tank(turbo)==rules.tank(turbo).value_or(0) &&
                    car.spec.rules.boostCap.has_value()==rules.manifoldBar.has_value() &&
                    car.floor.active==rules.tunnelsAllowed && rival.floor.active==(year>=1979 && year<=1982),
                    "The fitted cars violate "+std::to_string(year)+" rules.");
            if (rules.manifoldBar) require(*car.spec.rules.boostCap==*rules.manifoldBar-1.,"Wrong absolute manifold limit.");
        }
    }
}

void checkPriorJournal(Front& front) {
    storage::RollingFile input(front.home.parent_path()/"prior-native",storage::Shelf::season);
    if (!input.exists()) return;
    auto book=input.open().book;
    const auto entry=*book.nextSession(front.root/"circuits");
    require(journal::native(entry.checkpoint) && factory::fit(entry,0).wing.stage==0 && entry.grid[2].tunnels,
            "The old native replay's fitments changed on load.");
    auto run=journal::Recording::resume(entry,front.ground.survey(entry),front.ground.drivers());
    require(run.weekend().clocks()==451,"The old journal did not replay through its saved tick.");
    run.delegate();
    book.submit(entry,run.weekend().result());
    require(factory::fit(*book.nextSession(),0).wing.stage==3 && !book.nextSession()->grid[2].tunnels,
            "The next round did not use the original period formula.");
    std::cout<<"Pre-change historical journal replayed at tick 451 with its original fitments\n";
}

void championship(Review& r) {
    auto& f=r.f;
    checkFormula();
    r.key('Y');r.click("year-1981");r.key('N');r.draw("power");
    r.key('F');r.click("works-car0");r.click("floor-ride2");r.click("works-car1");r.click("floor-ride0");r.draw("floor");

    // Configure the car in the era desk before registering the championship.
    r.key('S');r.key('7');r.key('3');r.key(VK_RETURN);
    r.key(VK_F2);r.key('2');r.key(VK_RETURN);
    r.key(VK_F3);r.click("gear-count2");r.key(VK_OEM_PLUS);r.key(VK_RETURN);
    r.key('C');r.draw("entry");
    require(f.page=="new-season" && !f.book && f.championshipEntry().year==1981 &&
            f.championshipEntry().setup.size()==3,"The era specifications were not carried into the entry desk.");

    r.key('S');r.draw("suspension");r.click("rearheight+");r.key(VK_RETURN);
    r.key(VK_F2);r.draw("brakes");r.key('8');r.key('3');r.key(VK_RETURN);
    r.key(VK_F3);r.draw("gears");r.key(VK_OEM_PLUS);r.key(VK_RETURN);
    r.click("laps1");r.click("dry");r.click("off");r.key(VK_RETURN);r.draw("calendar");
    const auto saved=f.book->document();
    require(f.book->year()==1981 && f.book->raceDistance()==1 &&
            saved["formula"]==Json::object({{"year",1981},{"turbo",false}}) &&
            saved["ground"]["ride"]==Json::array({2,0}),"The season save registration differs from the entered formula.");

    r.key(VK_ESCAPE);r.key('C');
    require(f.page=="calendar" && f.book->document()==saved,"Garage Championship did not reopen the historical save.");
    r.key(VK_RETURN);r.draw("weekend");
    require(f.page=="weekend" && f.recording,"The first weekend could not open.");
    const auto& spec=f.recording->weekend().fitted();
    const auto car=factory::fit(spec,0), teammate=factory::fit(spec,1);
    const auto floor=Floor{1981,true,2};
    require(spec.year==1981 && spec.round==0 && spec.track=="Goldstone" && spec.weather=="dry" && spec.reliability=="off" &&
            car.floor.active && car.floor.ride==2 && teammate.floor.active && teammate.floor.ride==0 &&
            car.wheels.suspension.rear.height==std::max(60,floor.height()-6)+2 &&
            car.wheels.suspension.rear.spring>teammate.wheels.suspension.rear.spring &&
            car.wheels.brakes.pressure==110 && teammate.wheels.brakes.frontDuct==5 &&
            car.engine.gearbox && car.engine.gearbox->count==6 && car.engine.gearbox->bite==60,
            "The first weekend lost the selected suspension, brake or gearbox settings.");

    r.key('R');r.key(VK_RETURN);
    for (int tick=0;tick<451;++tick) f.tick(1./120);
    r.key('V');
    r.draw("race");
    require(f.page=="live" && df::ui::tv(f).area.w>0 && f.recording->weekend().clocks()==451,
            "The historical 3D race did not advance.");
    r.key(VK_ESCAPE);r.key(VK_ESCAPE);r.key('C');r.key(VK_RETURN);
    require(f.page=="live" && f.paused && f.recording->weekend().clocks()==451 &&
            factory::fit(f.recording->weekend().fitted(),0).wing.stage==3,
            "The historical race did not reopen at the saved tick with period wings.");
    r.key(VK_ESCAPE);r.key('D');r.key('1');
    require(f.page=="calendar" && f.book->rounds()==1 && !f.book->season()["records"][0]["finish"][0].is_null(),
            "The first real race did not save its classification.");
    r.key(VK_F2);r.key('1');r.key(VK_RETURN);
    require(f.book->season()["brake_setup"][0]["pressure"].get<int>()==85,"Between-round setup changes were not saved.");
    r.key('D');r.key('3');
    require(f.book->rounds()==4 && f.book->year()==1981 && f.next->round==4 && f.next->track=="Clementine" &&
            f.book->standings().front().points>0 && f.book->standings(true).front().points>0,
            "Delegation or historical championship scoring did not progress through four races.");
    for (int round=1;round<4;++round) {
        const auto& record=f.book->season()["records"][round];
        require(record["brake_setup"][0]["pressure"].get<int>()==85 && record["gear_setup"]==saved["gear_setup"] &&
                std::ranges::any_of(record["finish"].as_array(),[](const Json& time){return !time.is_null();}),
                "A later round lost its settings or had no race finisher.");
    }
    r.key(VK_ESCAPE);r.key('C');
    require(f.book->rounds()==4 && f.next->setup["formula"]==saved["formula"] && f.next->setup["ground"]==saved["ground"],
            "The progressed historical season did not reopen.");
    r.draw("progress");

    r.click("new-season");
    require(f.championshipEntry().year==1967,"A new setup inherited the historical season's formula.");
    r.key(VK_RETURN);
    require(bool(f.confirmAction),"Season replacement did not request confirmation.");
    r.key(VK_ESCAPE);
    require(f.book->rounds()==4 && f.book->year()==1981,"Cancelling replacement changed the prior season.");
    r.key(VK_ESCAPE);r.key('D');r.key(VK_RETURN);
    require(f.book->complete() && f.book->rounds()==12 && !f.next && f.book->standings().front().dropped.size()==2,
            "The historical championship did not reach the twelve-round classification.");
    r.key(VK_ESCAPE);r.key('C');
    require(f.book->complete() && f.book->year()==1981 && f.book->season()["gear_setup"]==saved["gear_setup"],
            "The finished historical championship did not reopen with its fitted gearboxes.");
    checkPriorJournal(f);
    std::cout<<"13 historical years checked, 12 races saved, "<<f.book->standings().front().points<<" champion points\n";
}
#endif
}

int wmain(int argc,wchar_t** argv) try {
    require(argc==4,"Usage: era-championship-tests <assets> <image folder> <before|after>");
    const auto assets=fs::absolute(argv[1]),images=fs::absolute(argv[2]);
    const bool before=std::wstring_view(argv[3])==L"before";
    require(before || std::wstring_view(argv[3])==L"after","Choose before or after.");
    require(GetEnvironmentVariableW(L"DOWNFORCE_HOME",nullptr,0)>0,"Set DOWNFORCE_HOME to an isolated test directory.");
    const auto home=storage::homeDirectory();
    require(home.is_absolute() && fs::is_directory(home) && fs::equivalent(home.parent_path(),images.parent_path()),
            "Set DOWNFORCE_HOME to an isolated test folder beside the image folder.");
    Window window(GetModuleHandleW(nullptr),true);
    const auto model=drivers::loadModel(assets/"Adelaide.dfai",assets/"data");
    const auto save=home/(before?"before":"after");
    require(!fs::exists(save),"Use a fresh test save folder.");
    Renderer renderer(assets/"Adelaide.dfpack");
    Front app(assets,save,model,true,true);
    engine(app)=&renderer;
    Review r{app,window,images,before};
    r.draw();
    if (before) baseline(r);
#ifndef DF_ERA_BASELINE
    else championship(r);
#else
    else require(false,"This executable contains only the original reference.");
#endif
    std::cout<<"PASS historical championship WGL "<<(before?"reference":"test")<<'\n';
    return 0;
} catch (const std::exception& e) {
    std::cerr<<e.what()<<'\n';
    return 1;
}
