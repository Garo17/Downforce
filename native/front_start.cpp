#include "gl.hpp"
#include "front.hpp"
#include "exhibition.hpp"
#include "legacy.hpp"
#include <algorithm>
#include <chrono>
#include <random>

namespace df::ui {
namespace {
std::string filename(const fs::path& path) {
    auto value=path.filename().u8string();
    return {value.begin(),value.end()};
}
}
void Front::open(storage::Shelf shelf) {
    auto candidate=std::make_unique<storage::RollingFile>(home,shelf,[](const Book& value){
        if (auto entry=value.nextSession();entry && !entry->checkpoint.is_null()) {
            if (journal::native(entry->checkpoint)) journal::check(*entry);
            else legacy::check(*entry);
        }
    });
    std::optional<storage::Opened> loaded;
    if (candidate->exists()) loaded=candidate->open();
    auto settings=career::defaultsFor(shelf==storage::Shelf::career?Mode::Quick:Mode::Championship);
    settings.seed=testing ? 1967u:std::random_device{}()&0x7fffffff;
    founder=settings;
    championshipEntry()={};
    file=std::move(candidate);
    book.reset();next.reset();recording.reset();
    if (loaded) {
        book=std::move(loaded->book);
        if (loaded->recovered) notify("Opened the last good backup. Your next save will restore the main file.");
        else if (loaded->legacy) notify("Opened the original save. Changes will go into the Native folder.");
        landing();
    } else go(shelf==storage::Shelf::career ? "found":"new-season");
}
void Front::openCharter() {
    config=career::Config::load(home);
    founder.base%=int(config.document()["countries"].size());
    go("charter");
}
career::ChampionshipEntry& Front::championshipEntry() {
    return state<career::ChampionshipEntry>("championship entry");
}
void Front::openChampionship(career::ChampionshipEntry entry) {
    open(storage::Shelf::season);
    championshipEntry()=std::move(entry);
    go("new-season");
}
void Front::refresh() {
    next.reset();
    if (book) next=book->nextSession();
}
void Front::landing() {
    refresh();
    if (!book) go("garage");
    else if (book->mode()==Mode::GP1 && book->retired()) go("retrospective");
    else if (book->mode()==Mode::Championship || !book->founded()) go("calendar");
    else go("office");
}
void Front::edit(std::function<void(Book&)> action,std::string success) {
    if (!book || !file) throw std::runtime_error("Open a championship or career first.");
    auto draft=*book;
    action(draft);
    auto entry=draft.nextSession();
    file->save(draft);
    book=std::move(draft);
    next=std::move(entry);
    if (!success.empty()) notify(std::move(success));
}
void Front::create(Mode mode) {
    auto generate=[this,mode] {
        founder.mode=mode;
        if (mode!=Mode::GP1) founder.ironman=false;
        Book result=mode==Mode::Championship ? Book::enterChampionship(founder,championshipEntry()) :
            Book::create(founder,mode==Mode::GP1 ? config:career::Config{});
        file->create(result,bool(book));
        book=std::move(result);
        landing();
        if (mode==Mode::GP1) startWork(40);
    };
    if (book) confirm("Start again? The current file will be archived in Native before creating this one.","START AGAIN",generate);
    else generate();
}
bool Front::saveShortcut(bool repeat) {
    if (!file || !book || book->mode()==Mode::Championship) return false;
    const bool session=recording && (page=="live" || page=="weekend" || page=="result" || page=="starts" ||
        page=="wall" || page.starts_with("wall-") || page.starts_with("driver-") || page=="run-setup" ||
        page=="run-tyres" || page=="race-plan");
    constexpr std::string_view careerDesks[]{"office","calendar","delegate","table","files","found","charter",
        "market","accounts","staff","crew","strategist","technical","archive","paddock","retrospective"};
    const bool careerDesk=page.starts_with("staff-") || page.starts_with("paddock-") ||
        std::ranges::find(careerDesks,page)!=std::end(careerDesks);
    if (!(session || careerDesk) || (session && isExhibition(recording->weekend().spec()))) return false;

    // S also brakes the player car. Consume the chord, including auto-repeat.
    held['S']=false;
    if (repeat) return true;
    try {
        if (session) commitEvent(recording->weekend().complete(),true,true);
        else edit([](Book&){});

        if (held[VK_SHIFT]) {
            file->copyCurrent();
            if (page=="files") {slots=file->slots();offset=0;}
            notify("Copy saved. Open Career Files with F12 in your office.");
        } else notify("Career saved.");
    } catch (const std::exception& e) {notify(e.what());}
    return true;
}
void Front::saveDesk() {
    bool iron=book && book->ironman();
    b.header("CAREER FILES",book ? book->year():1967,iron ? "IRONMAN":"OPEN SLOTS");
    b.title(50,102,"CAREER FILES",36,ink);
    b.label(1225,117,iron ? "ONE ROLLING SAVE":"AUTOSAVE  /  DATED COPIES",12,teal,Face::mono,590,Align::right,2);
    b.panel({50,163,1175,108});
    b.rect({50,163,6,108},teal);
    b.label(77,186,"CURRENT CAREER",11,teal,Face::mono,300,Align::left,2);
    std::string current="Found a team or open a saved copy below.";
    if (book) current=book->teams()[0]+"    /    "+std::to_string(book->year())+"    /    "+
        std::to_string(book->rounds())+" rounds complete"+(next && !next->checkpoint.is_null() ? "    /    Session suspended":"");
    b.label(77,221,current,18,ink,Face::bold,800);
    if (book && !iron) button({"duplicate","SAVE A COPY    S",'S',Style::selected},{936,190,260,52},[this]{
        auto saved=file->duplicate(*book);slots=file->slots();offset=0;notify("Saved "+filename(saved));
    });
    if (iron) b.body({51,315,995,124},"Ironman resumes the latest saved session. Dated copies and manual restarts are unavailable in this career.",16);
    else if (slots.empty()) b.label(51,313,"No dated copies yet.",15,dim,Face::bold);
    else for (int i=0;i<7 && offset+i<int(slots.size());++i) {
        auto slot=slots[offset+i];
        float y=299.f+i*49;
        b.rect({51,y,1174,43},i%2?field:card);
        b.label(70,y+16,slot.legacy ? "ORIGINAL":"NATIVE",11,slot.legacy ? red:teal,Face::mono,133,Align::left,1);
        b.label(211,y+15,filename(slot.path),12,ink,Face::mono,765);
        button({"restore"+std::to_string(i),"RESTORE",0,Style::soft},{1028,y,197,43},[this,slot]{
            confirm("Open "+filename(slot.path)+"? The game will keep a dated copy of your current career first.","RESTORE",[this,slot]{
                auto opened=file->restore(slot,book ? &*book:nullptr);book=std::move(opened.book);landing();notify("Career restored.");
            });
        });
    }
    back(backPage.empty()?"garage":backPage);
    if (offset>0) button({"prev","<   PGUP",VK_PRIOR},{860,688,173,43},[this]{offset=std::max(0,offset-7);});
    if (offset+7<int(slots.size())) button({"more","PGDN   >",VK_NEXT},{1044,688,181,43},[this]{offset+=7;});
}
namespace {
void formatRows(Front& f) {
    auto& b=f.b;auto& options=f.founder;
    b.rect({50,512,1170,1},line);
    b.label(51,546,"RACE LENGTH",11);
    for (int i=0;i<int(career::distances.size());++i) {
        int distance=career::distances[i];
        f.select("laps"+std::to_string(distance),Box{246,530,510,42}.column(i,7),std::to_string(distance),0,
            options.laps==distance,[&options,distance]{options.laps=distance;});
    }
    b.label(773,546,"LAPS",11,dim);
    b.label(875,546,"DAMAGE",11);
    f.select("damage",{969,530,125,42},"NORMAL",0,options.reliability=="normal",[&options]{options.reliability="normal";});
    f.select("off",{1103,530,117,42},"OFF",0,options.reliability=="off",[&options]{options.reliability="off";});
    b.label(51,612,"WEATHER",11);
    for (int i=0;i<4;++i) {
        auto kind=career::weatherModes[i];
        f.select(std::string(kind),Box{246,595,644,45}.column(i,4),upper(kind),0,
            options.weather==kind,[&options,kind]{options.weather=kind;});
    }
    b.label(918,612,"Random varies by race.",11,dim);
}
}
void Front::founding() {
    b.header("CAREER   /   FOUNDER'S ENTRY",1967,"GP1   /   OPENGL");
    b.rect({51,98,1170,159},teal);
    b.label(78,127,"GRAND PRIX ONE    /    1967 TO 1999",12,gold,Face::mono,716,Align::left,1.5f);
    b.title(75,164,"FOUND YOUR TEAM",49,card,735);
    b.label(78,227,"2 CARS    /    12 GRANDS PRIX PER YEAR",11,card,Face::mono,690,Align::left,1);
    Plate example{7,liveries.at(founder.paint)};example.yaw=0;
    carPlan(b,{974,177},76,example);
    b.label(51,299,"CONSTRUCTOR",11);
    bool nameHot=b.link("name",{246,278,397,51},'N');
    actions["name"]=[this]{editing=true;replaceName=true;};
    b.rect({246,278,397,51},card);b.border({246,278,397,51},editing?red:ink,nameHot || editing?2.f:1.f);
    b.label(260,294,founder.name+(editing?"_":""),18,ink,Face::bold,369);
    b.label(663,297,editing ? "Type a name, then press Enter.":"Click to edit   /   14 characters",11,dim);
    b.label(51,366,"PAINT",11);
    for (int i=0;i<4;++i) {
        auto box=Box{246,351,686,43}.column(i,4,10);
        auto id="paint"+std::to_string(i);
        bool hot=b.link(id,box);
        b.rect(box,liveries[i]);b.label(box.cx(),367,upper(career::paints[i]),11,card,Face::mono,box.w-10,Align::centre);
        if (hot || founder.paint==i) b.border(box.inset(-3),founder.paint==i?gold:ink,3);
        actions[id]=[this,i]{founder.paint=i;};
    }
    b.label(51,451,"BACKGROUND",11);
    constexpr int amounts[]={345,290,280};
    constexpr const char* figures[]={"440 hp   /   600 kg","440 hp   /   592 kg","456 hp   /   600 kg   /   -7% wear"};
    for (int i=0;i<3;++i) {
        auto box=Box{246,419,975,48}.column(i,3,9);
        select("origin"+std::to_string(i),box,upper(career::origins[i])+"    "+money(amounts[i]),0,
            founder.origin==i,[this,i]{founder.origin=i;});
        b.label(box.cx(),481,figures[i],11,teal,Face::mono,box.w-9,Align::centre);
    }
    formatRows(*this);
    back(book?"office":"garage");
    button({"files","FILES   F12",VK_F12},{232,688,174,43});
    button({"creator-pack","PACK   P",'P'},{415,688,104,43});
    button({"charter","FULL CAMPAIGN   F4",VK_F4},{531,680,302,55},[this]{openCharter();});
    primary("quick",{847,680,374,55},"QUICK CAREER",[this]{create(Mode::Quick);});
}
void Front::championship() {
    const auto& entry=championshipEntry();
    const auto rules=career::periodRules(entry.year);
    b.header("CHAMPIONSHIP ENTRY",entry.year,"WREN RACING");
    b.rect({51,98,1170,159},teal);
    b.label(78,127,"WREN RACING   /   "+std::to_string(entry.year),12,gold,Face::mono,650,Align::left,2);
    b.title(75,164,"NEW CHAMPIONSHIP",49,card,750);
    b.label(78,227,"6 DRIVERS    /    12 GRANDS PRIX",11,card,Face::mono,710,Align::left,1);
    if (entry.year!=career::firstYear) {
        const auto engine=entry.turbo ? "1.5 L TURBO":fixed(rules.naturallyAspiratedLitres)+" L ATMOSPHERIC";
        b.label(636,149,engine,12,card,Face::mono,281);
        b.label(636,177,entry.tunnels?"VENTURI TUNNELS":"FLAT FLOOR",11,card,Face::mono,281);
    }
    if (entry.year==career::firstYear) carPlan(b,{1051,177},76,{7});
    else carPlan(b,{1069,177},62,{7,ink,rules.lowWingMounts,rules.lowWingMounts,entry.tunnels});
    for (int i=0;i<12;++i) {
        Box cell=Box{51,286,1170,196}.row(i/4,3).column(i%4,4);
        b.rect(cell,card);b.border(cell,line);
        b.label(cell.x+15,cell.cy()-6,digits(i+1),12,red);
        b.label(cell.x+54,cell.cy()-7,readable(std::string(circuitCalendar[i])),14,ink,Face::bold,cell.w-70);
    }
    formatRows(*this);
    back(book?"calendar":"garage");
    button({"suspension","SUSPENSION S",'S',Style::soft},{234,688,170,43});
    button({"brakes","BRAKES F2",VK_F2,Style::soft},{414,688,138,43});
    button({"gears","GEARS F3",VK_F3,Style::soft},{562,688,138,43});
    primary("enter",{842,680,379,55},"ENTER SEASON",[this]{create(Mode::Championship);});
}
} // namespace df::ui
