#include "gl.hpp"
#include "front.hpp"
#include "broadcast.hpp"
#include "demo.hpp"
#include "works_ui.hpp"
#include "drive_ui.hpp"
#include "paddock_ui.hpp"
#include "staff_ui.hpp"
#include "creator_ui.hpp"
#include "driver_ui.hpp"
#include "display.hpp"
#include "inspection.hpp"
#include "team_reports.hpp"
#include "tyre_review.hpp"
#include <algorithm>
#include <chrono>

namespace df::ui {
using namespace std::chrono_literals;
Front::Front(fs::path assets,fs::path saveDirectory,DriverModel drivers,bool silence,bool diagnostics,bool software)
    :b(software),root(std::move(assets)),home(std::move(saveDirectory)),ground(std::move(drivers)),records(home),
     circuits(listCircuits(root/"circuits",home/"circuits")),muted(silence),testing(diagnostics) {
    if (circuits.empty()) throw std::runtime_error("No circuits in the game folder.");
    for (size_t i=0;i<circuits.size();++i) {
        try {loadTrack(i);}
        catch (const std::exception&) {
            if (i+1==circuits.size()) throw;
            continue;
        }
        if (!circuit.route.empty()) break;
    }
    if (circuit.route.empty()) creatorEnter(*this,"edit");
    mixer=AudioPreferences::load(home/"Native"/"audio.txt");
    muted=muted || mixer.muted;
    raceAudio.radio().setChannel(mixer.channel);
}
Front::~Front() {
    if (worker.joinable()) {worker.request_stop();worker.join();}
}
void Front::close() {
    if (busy()) {
        worker.request_stop();worker.join();
        auto call=finished.get();if (call) call();
    }
    if (recording) suspend();
    if (audioChanged) mixer.save(home/"Native"/"audio.txt");
}
void Front::blur() {
    dragging={};held.fill(false);shift=0;
    if (!busy() && (page=="live" || spectating())) paused=true;
    if (!busy() && page=="drive-live") driveBlur(*this);
}
void Front::notify(std::string caption) {
    message=std::move(caption); noticeUntil=seconds+4.5;
}
void Front::go(std::string to) {
    if (page=="sound" && to!=page) {soundLab.stop();silence();states.erase("oscilloscope");}
    if ((page=="live" || spectating()) && to!=page) silence();
    if (finalRadio && to!="result" && to!="result-pits" && to!="result-damage") {
        raceAudio.radio().clear();finalRadio=false;silence();
    }
    if ((spectating() || page=="demo-result") && to!="demo-result") {
        states.erase("demo");
        held.fill(false);
    }
    dragging={};
    b.focus.clear();
    b.cursor={-1,-1};
    editing=false;
    page=std::move(to);
    selection=offset=0;
}
void Front::confirm(std::string text,std::string accept,Action call) {
    confirmText=std::move(text);confirmLabel=std::move(accept);confirmAction=std::move(call);
    b.focus.clear();
}
void Front::run(std::string title,std::function<Action(std::stop_token)> work) {
    if (busy()) throw std::runtime_error("A session is already running.");
    silence();
    progress=0;goal=0;
    activity=std::move(title);
    std::packaged_task<Action(std::stop_token)> job(std::move(work));
    finished=job.get_future();
    worker=std::jthread([task=std::move(job)](std::stop_token token) mutable {task(token);});
    b.focus.clear();
}
void Front::cancel() {
    if (!busy()) return;
    worker.request_stop();activity="Saving progress";
}
void Front::tick(double dt) {
    seconds+=std::clamp(dt,0.,.5);
    try {
        if (busy()) {
            if (finished.wait_for(0s)!=std::future_status::ready) return;
            worker.join();
            auto action=finished.get();
            if (action) action();
            b.focus.clear();
        }
        if (!busy() && error.empty() && !confirmAction) {
            worksUpdate(*this);
            if (page=="drive-live") driveUpdate(*this,dt);
            if (page=="live") updateLive(dt);
            if (spectating()) updateDemo(*this,dt);
        }
    } catch (const std::exception& e) {paused=true;error=e.what();}
}
void Front::hover(int width,int height,int x,int y) {
    b.cursor=Board::virtualPoint(width,height,x,y);
    b.focus.clear();
}
void Front::click(int width,int height,int x,int y) {
    dragging={};
    hover(width,height,x,y);
    auto id=b.action(b.cursor);
    if (editing && id!="name") editing=false;
    if (!id.empty()) issue(std::move(id));
}
void Front::character(wchar_t symbol) {
    if (!busy() && !confirmAction && error.empty() && creatorCharacter(*this,symbol)) return;
    if (!editing || busy() || !error.empty() || confirmAction) return;
    if ((symbol>=L'a' && symbol<=L'z') || (symbol>=L'A' && symbol<=L'Z') ||
        (symbol>=L'0' && symbol<=L'9') || std::wstring_view(L" &'.,-").find(symbol)!=std::wstring_view::npos) {
        if (replaceName) { founder.name.clear();replaceName=false; }
        if (founder.name.size()<14) founder.name+=char(symbol);
    }
}
bool Front::spectating() const {
    return page=="demo";
}
void Front::key(int code,bool repeat) {
    if (code<0 || code>=256) return;
    if (spectating() && error.empty() && !confirmAction) {
        if (!repeat) {
            held[code]=true;
            demoKey(*this,code);
        }
        return;
    }
    held[code]=true;
    if (!busy() && !confirmAction && error.empty() && creatorKey(*this,code,repeat)) return;
    if (editing && !busy() && error.empty() && !confirmAction) {
        if (code==VK_BACK && !founder.name.empty()) {founder.name.pop_back();replaceName=false;}
        if (code==VK_RETURN || code==VK_ESCAPE || code==VK_TAB) editing=false;
        return;
    }
    if (code=='S' && held[VK_CONTROL] && !busy() && error.empty() && !confirmAction && saveShortcut(repeat)) return;
    if (repeat) return;
    b.cursor={-1,-1};
    if (!busy() && !confirmAction && error.empty() && page=="live" && driverLive(*this,code)) return;
    if (!busy() && !confirmAction && error.empty() && page=="live" && cameraKeys(*this,code)) return;
    if (!busy() && !confirmAction && error.empty() && (page=="drive-live" || page=="duel-setup") && driveKey(*this,code)) return;
    if (code==VK_TAB && (busy() || !error.empty() || confirmAction || held[VK_SHIFT] || b.keyAction(code).empty())) {
        b.tab(held[VK_SHIFT]);return;
    }
    auto id=b.keyAction(code);
    if (!id.empty()) issue(std::move(id));
    else if (code==VK_ESCAPE) {
        if (busy()) cancel();
        else if (!error.empty()) error.clear();
        else if (confirmAction) confirmAction={};
        else if (page=="garage") requested=Return::exit;
    }
}
void Front::issue(std::string id) {
    try {
        message.clear();
        if (busy()) {if (id=="cancel") cancel();return;}
        auto it=actions.find(id);
        if (it!=actions.end()) {
            Action call=it->second;
            call();
        } else if (id=="garage") go("garage");
        else if (id=="sprint") requested=Return::sprint;
        else if (id=="trial89") requested=Return::solo;
        else if (id=="watch") requested=Return::watch;
        else if (id=="attack") requested=Return::attack;
        else if (id=="pair") requested=Return::pair;
        else if (id=="quit") requested=Return::exit;
        else if (id=="mute") toggleMute();
        else if (id=="inspect") openInspection(*this,inspectPair(*this,page!="garage" && book.has_value()));
        else if (id=="sound") {soundLab.open(soundLab.fitted(),soundLab.fittedTurbo());go("sound");}
        else if (id=="career") open(storage::Shelf::career);
        else if (id=="campaign") {
            open(storage::Shelf::career);
            if (page=="found") openCharter();
        }
        else if (id=="championship") open(storage::Shelf::season);
        else if (id=="new-season") {championshipEntry()={};go(id);}
        else if (id=="files") {backPage=page;slots=file->slots();go("files");}
        else if (id=="demo") startDemo(*this);
        else if (id=="dry" || id=="wet" || id=="grand-prix") exhibitionWeekend(*this,id);
        else if (id=="wall" || id=="run-setup" || id=="run-tyres" || id=="race-plan") openWall(id);
        else if (creatorEnter(*this,id) || driverEnter(*this,id) || driveEnter(*this,id) ||
                 paddockEnter(*this,id) || worksEnter(*this,id)) {}
        else go(id);
    } catch (const std::exception& e) {error=e.what();}
    b.focus.clear();
    b.links.clear();
}
void Front::button(const Control& c,Box box,Action action) {
    b.button(c.id,box,c.caption,c.key,c.style,c.help);
    if (action) actions[c.id]=std::move(action);
}
void Front::bar(Box box,std::initializer_list<Control> controls,float gap) {
    int i=0;
    for (auto& c:controls) button(c,box.column(i++,int(controls.size()),gap));
}
void Front::select(std::string id,Box box,std::string caption,int key,bool chosen,Action call) {
    button({std::move(id),std::move(caption),key,chosen ? Style::selected:Style::soft},box,std::move(call));
}
void Front::arrows(std::string id,Box box,std::string caption,Action prev,Action nextOption,int left,int right) {
    float w=std::min(45.f,box.h+5);
    button({id+"-","<",left,Style::soft}, {box.x,box.y,w,box.h},std::move(prev));
    button({id+"+",">",right,Style::soft}, {box.right()-w,box.y,w,box.h},std::move(nextOption));
    b.label(box.cx(),box.cy()-7,caption,14,ink,Face::bold,box.w-2*w-20,Align::centre);
}
void Front::back(std::string id,std::string label) {
    button({std::move(id),"ESC   "+label,VK_ESCAPE,Style::soft},{50,688,168,43});
}
void Front::primary(std::string id,Box box,std::string caption,Action call,int key) {
    b.primary(id,box,caption,key);
    if (call) actions[id]=std::move(call);
}
void Front::errorCard() {
    b.links.clear();actions.clear();
    b.rect({0,0,1280,768},dark,.6f);
    b.panel({298,250,684,268});
    bool failure=!error.empty();
    b.rect({298,250,684,6},failure ? red:teal);
    b.label(324,283,failure ? "MESSAGE FROM THE GARAGE":"CONFIRM",12,failure?red:teal,Face::mono,604,Align::left,2);
    b.body({324,323,620,108},failure?error:confirmText,16,ink,Face::bold);
    if (failure) {
        button({"dismiss","RETURN   ENTER",VK_RETURN,Style::selected},{706,448,244,44},[this]{error.clear();});
    } else {
        button({"cancel","CANCEL   ESC",VK_ESCAPE},{324,448,200,44},[this]{confirmAction={};});
        button({"proceed",confirmLabel+"   ENTER",VK_RETURN,Style::hot},{661,448,289,44},[this]{
            auto call=std::move(confirmAction);confirmAction={};call();
        });
    }
}
void Front::waiting() {
    b.header("RACE OPERATIONS",1967,"DOWNFORCE   /   GP1");
    b.rect({51,185,1178,350},teal);
    b.label(84,232,"LIVE SIMULATION    /    120 HZ",13,gold,Face::mono,950,Align::left,2);
    b.title(82,281,upper(activity),52,card,1100);
    int limit=goal.load(),at=progress.load();
    b.rect({85,409,1107,7},0x39736a);
    if (limit>0) {
        b.meter({85,409,1107,7},double(at)/limit,gold,0x39736a);
        b.label(86,454,std::to_string(at)+"  /  "+std::to_string(limit)+"  EVENTS COMPLETE",13,card);
    } else b.rect({85+float((1-std::cos(seconds*3))*475),409,157,7},gold);
    button({"cancel","ESC    SUSPEND",VK_ESCAPE,Style::soft},{51,688,223,43});
}
void Front::menu() {
    if (page=="garage") garage();
    else if (page=="graphics") displaySettings(*this);
    else if (page=="inspect") inspectionPage(*this);
    else if (page=="guide") guide();
    else if (page=="sound") audioDesk();
    else if (page=="found") founding();
    else if (page=="charter") charter();
    else if (page=="new-season") championship();
    else if (page=="office") office();
    else if (page=="calendar" || page=="delegate") calendar();
    else if (page=="table") table();
    else if (page=="files") saveDesk();
    else if (page=="weekend") weekend();
    else if (page=="starts") launchBoard();
    else if (teamReportPage(*this) || tyreReviewPage(*this)) return;
    else if (page=="wall" || page=="run-setup" || page=="run-tyres" || page=="race-plan" ||
             page=="wall-repairs" || page=="wall-people" || page=="wall-hardware" || page=="wall-track") serviceDesk();
    else if (page=="live") {
        if (tv(*this).area.w>0) production(*this);
        else timing();
    }
    else if (page=="result") raceResults();
    else if (page=="result-pits" || page=="result-damage") raceReview(page=="result-damage");
    else if (page=="demo-result") demoResults(*this);
    else if (creatorPage(*this) || driverPage(*this) || drivePage(*this) ||
             paddockPage(*this) || staffPage(*this) || worksPage(*this)) return;
    else throw std::runtime_error("Unknown page "+page);
}
void Front::render(int width,int height) {
    actions.clear();
    b.begin(width,height,!spectating());
    if (busy()) waiting();
    else {
        try {
            applyDisplay(*this);
            if (page=="live") coverage(*this,width,height);
            if (page=="drive-live") driveRender(*this,width,height);
            if (spectating()) drawDemo(*this,width,height);
            else menu();
        }
        catch (const gl::Error&) {throw;}
        catch (const std::exception& e) {
            error=e.what();go("garage");
            actions.clear();b.begin(width,height);garage();
        }
        if (!error.empty() || confirmAction) errorCard();
        else if (!spectating() && seconds<noticeUntil && !message.empty()) {
            float w=std::min(1060.f,b.measure(message,12)+42.f);
            b.rect({640-w*.5f,82,w,39},dark);
            b.label(640,95,message,12,card,Face::mono,w-30,Align::centre);
        } else b.tip();
    }
    b.end();
}
} // namespace df::ui
