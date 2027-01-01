#pragma once
#include "works_ui.hpp"
#include "front.hpp"
#include "factory_internal.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <span>

namespace df::ui::works {

inline const Json empty;
inline const Json& child(const Json& parent, std::string_view key) {
    auto item=parent.find(key);
    return item ? *item : empty;
}
inline const Json& row(const Json& parent, int index) {
    return index>=0 && size_t(index)<parent.size() && parent.is_array() ? parent.at(size_t(index)) : empty;
}

struct Exhibition {
    int year=1967;
    int eraYear=1977;
    bool turbo=false, tunnels=false, eraTurbo=true, aeroActive=false;
    std::array<int,2> ride{1,1};
    std::array<Wings,2> wings{};
    std::array<RackSetup,2> racks{RackSetup{1994,1,2},RackSetup{1994,1,0}};
    Json setup=Json::object();
};
struct Visit {
    std::string origin="garage", last;
    bool career=false;
    int car=0;
};
inline Exhibition& exhibition(Front& f) {return f.state<Exhibition>("works exhibition");}
inline Visit& visit(Front& f) {return f.state<Visit>("works visit");}
inline bool championshipDraft(Front& f) {return visit(f).origin=="new-season";}
inline const Weekend* meeting(Front& f) {
    const auto& origin=visit(f).origin;
    if (f.recording && (origin=="weekend" || origin=="run-setup")) return &f.recording->weekend();
    return nullptr;
}
inline const Book* career(Front& f) {
    auto& context=visit(f);
    return context.career && f.book ? &*f.book : nullptr;
}
inline int year(Front& f) {
    if (auto w=meeting(f)) return w->fitted().rules.year;
    if (auto c=career(f)) return c->year();
    if (championshipDraft(f)) return f.championshipEntry().year;
    return exhibition(f).year;
}
inline bool locked(Front& f) {
    if (auto w=meeting(f)) return !w->canEditSetup();
    auto c=career(f);
    return c && (c->complete() || c->retired() || (f.next && !f.next->checkpoint.is_null()));
}
inline int choice(int current,int delta,int count) {return (current+delta+count)%count;}
inline std::string carNumber(int car) {return digits(7+car);}
inline std::string signedValue(double v,int places=1) {return (v>0?"+":"")+fixed(v,places);}
inline std::string percent(double v) {return fixed(v,0)+"%";}
inline const std::array<std::string_view,3> modes{"SAVE","STANDARD","PUSH"};

inline void label(Board& b,float x,float y,std::string_view text,float width=0,Colour colour=teal) {
    b.label(x,y,text,11,colour,Face::mono,width,Align::left,1);
}
inline void cardTitle(Board& b,Box box,std::string_view strap,std::string_view title) {
    b.panel(box);
    b.rect({box.x,box.y,4,box.h},teal);
    label(b,box.x+17,box.y+15,strap,box.w-34);
    b.title(box.x+16,box.y+34,title,27,ink,box.w-34);
    b.rect({box.x+17,box.y+73,box.w-34,1},line);
}
inline void stat(Board& b,float x,float y,std::string_view title,std::string_view value,float width=155,Colour tone=ink) {
    label(b,x,y,title,width);
    b.label(x,y+20,value,17,tone,Face::bold,width);
}
inline void panel(Board& b,Box box,std::string_view title,Colour fill=card) {
    b.panel(box,fill);
    b.rect({box.x,box.y,box.w,31},teal);
    label(b,box.x+12,box.y+10,title,box.w-24,white);
}
inline void note(Board& b,std::string_view text,Box box={51,635,1176,33},Colour colour=dim) {
    b.body(box,text,13,colour,Face::body,17);
}
void base(Front& f,std::string_view title,std::string_view category,int shownYear=0);
void leave(Front& f,std::string page={});
void cars(Front& f,Box box,int first='7');
void shortcut(Front& f,std::string id,int key,Action action);
void keyList(Front& f,std::string id,int& current,int count);
void tabs(Front& f,Box box,std::string_view id,std::span<const std::string_view> names,int& current,int firstKey=0);
void section(Front& f,std::string id,Box box,std::string title,int key=0);
void action(Front& f,std::string id,Box box,std::string title,Action call,int key=0,bool available=true);
void save(Front& f,std::string description,std::string button,std::function<void(Book&)> change,std::string result);
void chart(Board& b,Box box,std::string_view heading,std::span<const double> a,std::span<const double> bLine={},
           double maximum=0.,std::string_view aName="",std::string_view bName="",std::span<const double> axis={});
void trialReport(Board& b,Box box,const factory::Trial& report);
using TrialWork=std::function<factory::Trial(Book&,const factory::Stopwatch&)>;
void trial(Front& f,std::string title,TrialWork work,std::function<void(factory::Trial)> finished);
bool setupPage(Front& f);
bool aeroPage(Front& f);
bool shopPage(Front& f);
bool enginePage(Front& f);
bool projectPage(Front& f);
void aeroUpdate(Front& f);
void dynoUpdate(Front& f);
}
