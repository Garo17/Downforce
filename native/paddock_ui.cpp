#include "gl.hpp"
#include "paddock_ui.hpp"
#include "paddock_ui_internal.hpp"
#include <algorithm>
#include <ranges>

namespace df::ui::paddock {
namespace {
struct Palette {Colour paper,ink,dim,accent,rule,highlight,alert,panel;};
constexpr Palette parchment{paper,ink,dim,teal,line,gold,red,card};
constexpr Palette terminal{0x0e2222,0xbefdcd,0x79c19f,0x86f0ab,0x31624e,0xffd67a,0xff9d50,0x13312d};
constexpr Palette workstation{0xc6d0d6,0x0b1c35,0x2d4355,0x0f407c,0x6b84a1,0xf4c449,0x971e20,0xebf2f5};
const Palette& palette(int year) {return year<1978?parchment:year<1990?terminal:workstation;}
Colour translate(Colour source,const Palette& p) {
    if (source==ink) return p.ink;
    if (source==teal) return p.accent;
    if (source==dim) return p.dim;
    if (source==line) return p.rule;
    if (source==red) return p.alert;
    return source;
}
bool contains(std::span<const Tab> tabs,std::string_view route) {
    return std::ranges::find(tabs,route,&Tab::route)!=tabs.end();
}
bool gpRoute(std::string_view route) {
    return route.starts_with("paddock") &&
        (contains(constructor,route) || contains(federation,route) || contains(archives,route));
}
bool owned(std::string_view route) {
    return gpRoute(route) || route=="archive" || route=="paddock-year" || route=="retrospective";
}
Visit& visit(Front& f) {
    auto& state=f.state<Visit>("paddock-ui");
    if (!f.book) return state;
    const auto& c=*f.book;
    const auto id=c.document()["seed"].dump()+"/"+c.teams().front()+"/"+std::to_string(int(c.mode()));
    if (id!=state.identity) {
        state={};
        state.identity=id;
    }
    return state;
}
}

int wrap(int value,int n) {return n>0 ? (value%n+n)%n:0;}
std::string time(const std::optional<double>& elapsed) {return elapsed ? clockText(*elapsed):"—";}
std::string serial(const Json& frame) {
    return "GP"+digits(integer(frame,"year")%100)+"-"+digits(integer(frame,"number"),3);
}
std::string serial(const Book& c,int frame) {
    const auto& frames=c.campaign()["chassis"]["frames"];
    return frame<0 || frame>=count(frames) ? "—":serial(item(frames,frame));
}
std::vector<int> eligible(const Book& book,bool local) {
    const auto& d=book.document();
    const auto& reserves=book.campaign()["contracts"]["substitutes"].as_array();
    const int host=local?career::Config(book.campaign()["config"]).host(book.calendar().at(book.rounds())):-1;
    std::vector<int> result;
    for (const auto& driver:book.roster()) {
        if (!driver.seat && !driver.retired && std::ranges::find(reserves,Json(driver.id))==reserves.end() &&
            career::detail::medicallyFit(d,driver.id) && (!local || driver.nation==host)) result.push_back(driver.id);
    }
    std::ranges::sort(result);
    return result;
}
bool locked(const Book& book) {return book.retired() || career::detail::lockActive(book.document());}

void Sheet::header(std::string_view section,std::string_view edition) {
    period=true;
    if (c.year()<1978) {b.header(section,c.year(),edition,false);return;}
    const auto& p=palette(c.year());
    b.rect({0,0,1280,768},p.paper);
    if (c.year()<1990) for (int y=0;y<768;y+=4) b.rect({0,float(y),1280,1},0x0d1f1e);
    b.border({22,20,1236,728},p.rule);
    b.rect({23,21,1234,56},c.year()<1990?p.panel:p.accent);
    for (int i=0;i<15;i+=2) b.rect({46.f+(i%5)*6.f,40.f+(i/5)*6.f,6,6},p.highlight);
    b.label(90,44,"GP1   /   "+std::to_string(c.year()),12,card,Face::mono,196,Align::left,2);
    b.label(310,44,section,12,card,Face::mono,588,Align::left,2);
    b.label(1221,44,edition,11,card,Face::mono,300,Align::right,1);
    b.rect({23,78,1234,1},p.rule);
}

Colour Sheet::tone(Colour source,Point point) const {
    for (const auto& [area,year]:documents | std::views::reverse)
        if (area.contains(point)) return translate(source,palette(year));
    return period?translate(source,palette(c.year())):source;
}
void Sheet::text(float x,float y,std::string_view caption,int size,Colour dye,Face face,float width,Align align,float spacing) {
    b.label(x,y-size*.5f,caption,size,tone(dye,{x,y}),face,width,align,spacing);
}
void Sheet::title(std::string_view caption,std::string_view stamp) {
    text(317,191,upper(caption),30,ink,Face::title,570);
    text(1221,191,upper(stamp),12,teal,Face::mono,326,Align::right,1);
    lineAt(221,317,1221,ink);
}
void Sheet::lineAt(float y,float x,float end,Colour dye) {b.rect({x,y,end-x,1},tone(dye,{x,y}));}
void Sheet::row(float x,float y,float w,std::string_view label,std::string_view value) {
    text(x,y,label,13,ink,Face::bold,w*.46f);
    text(x+w,y,value,13,teal,Face::mono,w*.52f,Align::right);
    lineAt(y+15,x,x+w);
}
void Sheet::metric(Box box,std::string_view label,std::string_view value) {
    b.rect(box,dark);
    text(box.x+16,box.y+22,upper(label),11,0x96e8c5,Face::mono,box.w-32,Align::left,1);
    text(box.x+16,box.y+55,value,23,card,Face::title,box.w-32);
}
void Sheet::action(std::string id,Box box,std::string caption,Action click,int hot,Style style) {
    int y=period?c.year():0;
    for (const auto& [area,year]:documents | std::views::reverse) if (area.contains({box.cx(),box.cy()})) {y=year;break;}
    if (y<1978) b.button(id,box,caption,style==Style::inactive?0:hot,style,{},11);
    else {
        const auto& p=palette(y);
        const bool focus=style!=Style::inactive && b.link(id,box,hot);
        const bool primary=style==Style::accept || style==Style::hot;
        const auto selected=style==Style::selected;
        auto fill=style==Style::inactive?p.paper:primary?p.highlight:selected?p.accent:p.panel;
        auto letters=style==Style::inactive?p.dim:primary?dark:selected?p.paper:p.ink;
        if (focus) {fill=y<1990 || primary || selected?terminal.accent:dark;letters=fill==dark?card:dark;}
        if (y>=1990) b.rect({box.x+2,box.y+2,box.w,box.h},dim);
        b.rect(box,fill);
        if (!primary && !selected && !focus) b.border(box,p.rule);
        b.label(box.cx(),box.cy()-5.5f,caption,11,letters,Face::mono,box.w-12,Align::centre,box.w>150?.8f:0.f);
    }
    if (click && style!=Style::inactive) f.actions[std::move(id)]=std::move(click);
}
void Sheet::navigate(std::string_view route,Box box,std::string caption,int hot,Style style) {
    action(std::string(route),box,std::move(caption),{},hot,style);
}
void Sheet::key(std::string id,int hot,Action click) {
    b.link(id,{},hot);
    f.actions[std::move(id)]=std::move(click);
}
void Sheet::link(std::string id,Box box,Action click) {
    if (b.link(id,box)) b.border(box,gold,2);
    f.actions[std::move(id)]=std::move(click);
}
int Sheet::selection(std::string_view id,int n,int initial) const {
    const auto pos=v.choices.find(id);
    return wrap(pos==v.choices.end()?initial:pos->second,n);
}
void Sheet::cycle(std::string id,Box box,std::string caption,int n,bool keys,int initial,Action change) {
    auto& slot=v.choices.try_emplace(id,initial).first->second;
    cycle(std::move(id),box,std::move(caption),slot,n,keys,std::move(change));
}
void Sheet::cycle(std::string id,Box box,std::string caption,int& slot,int n,bool keys,Action change) {
    auto step=[&slot,n,change=std::move(change)](int dir) {
        slot=wrap(slot+dir,n);
        if (change) change();
    };
    const float w=std::min(45.f,box.h+5);
    action(id+"-",{box.x,box.y,w,box.h},"<",[step]{step(-1);},keys?VK_LEFT:0,n>1?Style::soft:Style::inactive);
    action(id+"+",{box.right()-w,box.y,w,box.h},">",[step]{step(1);},keys?VK_RIGHT:0,n>1?Style::soft:Style::inactive);
    text(box.cx(),box.cy(),caption,14,ink,Face::bold,box.w-2*w-20,Align::centre);
}
void Sheet::files() {key("paddock-files",VK_F12,[&f=f]{f.issue("files");});}
void Sheet::back(std::string route,std::string caption) {
    action("paddock-back",{51,687,223,43},std::move(caption)+"   ESC",[&f=f,route]{f.go(route);},VK_ESCAPE);
}
void Sheet::sheet(Box area,int historicalYear) {
    const auto& p=palette(historicalYear);
    documents.emplace_back(area,historicalYear);
    b.rect(area,historicalYear<1978?p.panel:p.paper);
    b.border(area,p.rule);
    if (historicalYear<1978) {
        b.rect({area.x+11,area.y+10,area.w-22,1},line);
        b.rect({area.x+11,area.bottom()-10,area.w-22,1},line);
    } else if (historicalYear<1990) {
        for (float y=area.y+4;y<area.bottom()-2;y+=4) b.rect({area.x+2,y,area.w-4,1},0x0d1f1e);
    }
}
void Sheet::paperTitle(Box area,std::string_view heading,std::string_view stamp) {
    text(area.x+16,area.y+28,heading,21,ink,Face::title,area.w-157);
    text(area.right()-16,area.y+28,stamp,11,teal,Face::mono,132,Align::right);
    lineAt(area.y+48,area.x+15,area.right()-15);
}

void Sheet::chrome(std::string_view group,std::span<const Tab> tabs,int department) {
    header(upper(c.teams().front())+"   /   "+upper(group),c.retired()?"ARCHIVED":"PADDOCK    /    F4");
    lineAt(670,23,1257,ink);
    constexpr std::array full{
        Tab{"paddock","Constructor"},Tab{"staff-cash","Commercial"},Tab{"design-briefs","Engineering"},
        Tab{"paddock-clubs","Federation"},Tab{"staff-profile","Personnel"},Tab{"staff-press","Media"},Tab{"paddock-archives","Archives"}};
    constexpr std::array reading{
        Tab{"paddock-archives","Archives"},Tab{"staff-profile","Personnel"},Tab{"design-briefs","Drawings"},
        Tab{"staff-press-archive","Press"},Tab{"staff-junior-results","Juniors"}};
    const auto groups=c.retired()?std::span<const Tab>(reading):std::span<const Tab>(full);
    const auto selected=c.retired()?0:department;
    for (int i=0;i<int(groups.size());++i) {
        const float w=1178.f/float(groups.size());
        navigate(groups[i].route,{51+w*i,98,w-8,45},std::to_string(i+1)+"  "+upper(groups[i].label),'1'+i,
                 i==selected?Style::selected:Style::soft);
    }
    int active=0;
    for (int i=0;i<int(tabs.size());++i) {
        const auto& tab=tabs[i];
        if (f.page==tab.route) active=i;
        navigate(tab.route,{51,171.f+51*i,223,44},upper(tab.label),0,f.page==tab.route?Style::selected:Style::soft);
    }
    auto flip=[&f=f,tabs,active](int delta) {f.issue(std::string(tabs[wrap(active+delta,int(tabs.size()))].route));};
    key("paddock-tab-up",VK_UP,[flip]{flip(-1);});
    key("paddock-tab-down",VK_DOWN,[flip]{flip(1);});
    const auto next=std::string(groups[wrap(selected+1,int(groups.size()))].route);
    key("paddock-next-department",VK_TAB,[&f=f,next]{f.issue(next);});
    b.rect({295,167,1,480},tone(line));
    metric({51,545,223,82},c.retired()?"Principal retired":"Free budget",c.retired()?std::to_string(c.year()):money(c.available()));
    text(51,646,(c.winter()?std::string("Winter"):c.complete()?"Classified":"Round "+digits(c.rounds()+1))+
         "    /    "+std::to_string(c.year()),12,teal,Face::mono,223);
    const auto dest=c.retired()?std::string("retrospective"):v.origin;
    back(dest,"BACK");
    key("paddock-leave",VK_F4,[&f=f,dest]{f.go(dest);});
    files();
    text(317,708,c.retired()?"1–5   Shelf      ↑ ↓   Page      ← →   Selection":"1–7   Department      ↑ ↓   Page      ← →   Selection",12,teal);
}

}

namespace df::ui {
bool paddockEnter(Front& f,std::string_view route) {
    using namespace paddock;
    if (!owned(route)) return false;
    if (!f.book || f.book->mode()==Mode::Championship || !f.book->founded()) return true;
    auto& state=visit(f);
    const auto& c=*f.book;
    if (gpRoute(route)) {
        if (c.mode()!=Mode::GP1) return true;
        if (c.retired() && !contains(archives,route)) route="paddock-archives";
        if (!gpRoute(f.page)) state.origin=f.page=="retrospective"?"retrospective":"office";
    }
    if (route=="retrospective" && f.page!="files") {
        state.decision=0;
        state.goal=c.mode()==Mode::GP1?integer(c.campaign(),"ambition"):-1;
        state.target=c.mode()==Mode::GP1?integer(c.campaign()["legacy"],"target"):1;
    }
    if (route=="archive" && f.page!="paddock-year") state.historyPage=0;
    f.go(std::string(route));
    return true;
}

bool paddockPage(Front& f) {
    using namespace paddock;
    if (!owned(f.page) || !f.book || f.book->mode()==Mode::Championship || !f.book->founded()) return false;
    Sheet s{f,*f.book,f.b,visit(f),false,{}};
    if (f.page=="retrospective") retrospective(s);
    else if (f.page=="archive" || f.page=="paddock-year") historyPage(s);
    else if (contains(archives,f.page)) {s.chrome("Archives",archives,6);archivePage(s);}
    else if (contains(federation,f.page)) {s.chrome("Federation",federation,3);federationPage(s);}
    else {s.chrome("Constructor",constructor,0);constructorPage(s);}
    return true;
}
}
