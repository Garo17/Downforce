#include "gl.hpp"
#include "driver_ui_internal.hpp"
#include "broadcast.hpp"
#include "works_ui_internal.hpp"
#include <algorithm>

namespace df::ui::driver_desk {
namespace {
struct Route {
    std::string_view action,page,title,keyName;
    int garageKey,liveKey,year;
    unsigned seed;
};
constexpr std::array<Route,7> routes{{
    {"fitness","driver-fitness","DRIVER FITNESS","END",VK_END,VK_END,1986,1986},
    {"mind","driver-mind","DRIVER PSYCHOLOGY","INS",VK_INSERT,VK_INSERT,1988,1988},
    {"team","driver-team","TEAM RELATIONS","PGUP",VK_PRIOR,VK_PRIOR,1989,1994},
    {"politics","driver-politics","TEAM POLITICS","PGDN",VK_NEXT,VK_NEXT,1991,1994},
    {"crew","driver-crew","PIT CREW","8",'U','8',1995,2013},
    {"strategy","driver-strategy","RACE STRATEGY","7",'P','7',1996,1996},
    {"engineers","driver-engineers","RACE ENGINEERS","9",'9','9',1993,1994},
}};
const Route& route(Panel p) {return routes.at(size_t(p));}
void returnFrom(Front& f) {
    auto to=desk(f).from;
    if (to=="live") {
        const auto& lane=run(f).pits();
        if (!lane.delegate) for (int i=0;i<2;++i) {
            if ((lane.visits[i] && lane.visits[i]->jam.pending) || lane.mismatch[i]>=0) {
                f.notify("Resolve the crew's question to resume.");
                f.go(std::string(route(Panel::crew).page));
                return;
            }
        }
        f.paused=desk(f).paused;
    }
    f.go(std::move(to));
}
void launch(Front& f) {
    f.plan.run=Run::race;f.plan.seat.reset();
    f.launchSession();
}
SessionChoice plan(Panel p) {
    SessionChoice selection;
    selection.run=Run::race;
    selection.strategy.delegate=p!=Panel::strategy && p!=Panel::crew;
    if (p==Panel::crew || p==Panel::strategy) {
        selection.laps=p==Panel::crew?3:6;
        for (auto& rows:selection.strategy.plans)
            rows={{0,TyreCompound::soft,6},{p==Panel::crew?1:2,TyreCompound::supersoft,p==Panel::crew?0:6}};
    }
    return selection;
}
void engineeringPlan(Front& f) {
    auto& w=run(f);
    const Forecast dry(Sky::dry,w.spec().seed,w.spec().laps,w.venue().nominal);
    for (int i=0;i<2;++i) {
        auto& rows=f.plan.strategy.plans[i];
        rows=suggestion(w.spec().laps,dry,i,factory::fit(w.fitted(),i).spec);
        rows.front().pressure=i?lowTyrePressure:highTyrePressure;
    }
}
void mood(career::SessionSpec& spec) {
    const auto& stakes=spec.setup["office"]["profiles"]["stakes"];
    auto profiles=Json::array();
    for (int i=0;i<6;++i) {
        const double stake=stakes.at(i).as_number();
        profiles.push_back(i==0?Json::array({.42,.51,.79,.10,0.,stake}):
            i==1?Json::array({.62,.47,.45,.81,0.,stake}):Json::array({.6,.6,.1,0.,0.,stake}));
    }
    spec.setup["driver_lab_minds"]=std::move(profiles);
}
career::SessionSpec entry(Front& f,Panel p) {
    const auto& r=route(p);
    const bool vintage=p==Panel::fitness || p==Panel::mind;
    const int laps=p==Panel::strategy?6:p==Panel::crew?3:f.founder.laps;
    auto s=df::exhibition(f.circuit,r.year,r.seed,p==Panel::strategy?5:laps,vintage?f.founder.weather:"dry",
                          vintage?f.founder.reliability:"off");
    s.laps=laps;
    s.setup["driver_lab"]=r.action;
    const auto& edited=works::exhibition(f).setup;
    for (auto key:{"suspension","brake_setup","gear_setup"})
        if (const auto* rows=edited.find(key);rows && !rows->is_null()) s.setup[key]=*rows;
    if (r.year<1989 && s.setup.contains("gear_setup"))
        for (auto& row:s.setup["gear_setup"].as_array()) if (!row.is_null()) row["paddles"]=false;
    s.setup["formula"]=Json::object({{"year",r.year},{"turbo",vintage}});
    auto wings=Json::array();
    for (auto& car:s.grid) {
        car.turbo=vintage && (car.team<2 || r.year==1986);
        wings.push_back(factory::detail::wingJson(Wings{3,2,2}));
    }
    s.setup["wings"]=std::move(wings);
    if (p==Panel::fitness) {
        DriverCondition first(s.grid[0].name,s.year);
        first.automatic=false;first.arms=.66;first.legs=.27;first.neck=.54;
        first.fatigue=.53;first.core=38.7;first.deficit=.41;first.focus();
        s.setup["driver_lab_body"]=first.save();
    }
    if (p==Panel::mind) mood(s);
    auto& office=s.setup["office"];
    if (p==Panel::engineers) office["engineers"]=demonstrationEngineers();
    if (p==Panel::team) {
        auto& profiles=office["profiles"];
        profiles["trust"].at(0)=.15;profiles["trust"].at(1)=.83;
        auto& pairs=profiles["pairs"];
        pairs.at(0)=office::DriverBond{.26,.84,5,2,0}.save();
        pairs.at(1)=office::DriverBond{.78,.73,7,0,0}.save();
        pairs.at(7)=office::DriverBond{.82,.24,4,0,2}.save();
    }
    if (p==Panel::politics) {
        office["leader"]=1;
        office["pay"]=Json::array({28,55});
        office["politics"]["satisfaction"]=Json::array({.24,.77});
        office["politics"]["reply"]=Json::array({"challenger",""});
        office["profiles"]["people"].at(0)["points"]=36;
        office["profiles"]["people"].at(1)["points"]=27;
    }
    auto staff=Mechanics::build(p==Panel::crew?1995u:1967u);
    if (p==Panel::crew) {
        staff.cohesion=55;
        for (int i=1;i<=3;++i) staff.members[i].fatigue=42;
    }
    s.setup["mechanics"]=staff.save();
    return s;
}
void exhibition(Front& f,Panel p) {
    auto spec=entry(f,p);
    auto course=Course::from(f.circuit);
    f.run("Preparing "+readable(spec.track),[&f,p,spec=std::move(spec),course=std::move(course)](std::stop_token stop)->Action {
        auto venue=f.ground.train(course,stop);
        if (stop.stop_requested() || !venue) return {};
        auto recording=std::make_shared<journal::Recording>(spec,venue,f.ground.drivers());
        return [&f,p,recording=std::move(recording)] {
            f.recording=std::make_unique<journal::Recording>(std::move(*recording));
            f.submitted=false;f.timedRain=false;f.lastCheckpoint=0;f.seat=0;
            f.plan=plan(p);f.paused=true;f.held.fill(false);f.accumulator=0;
            if (p==Panel::engineers) engineeringPlan(f);
            f.states.erase("pit wall");tv(f)=Broadcast{};
            desk(f)={};
            f.go("weekend");
            open(f,p);
        };
    });
}
}
void open(Front& f,Panel p) {
    if (!f.recording || run(f).spec().kind!=career::SessionKind::Championship) return;
    if (!f.page.starts_with("driver-")) {
        desk(f).from=f.page;
        desk(f).paused=f.paused;
    }
    if (desk(f).from=="live") {
        f.paused=true;
        f.accumulator=0;
        f.held.fill(false);
    }
    f.go(std::string(route(p).page));
}
bool preRace(Front& f) {return (!run(f).started() || run(f).done()) && !run(f).complete();}
bool liveRace(Front& f) {return run(f).started() && !run(f).done() && run(f).report().run==Run::race;}
bool onTrack(Front& f,int seat) {
    if (!liveRace(f)) return false;
    const auto& race=run(f).race();
    const auto& c=race.cars.at(seat);
    return !c.retired && !c.finished && !race.waiting(seat) && !race.visiting(seat) &&
        (!race.live() || !race.live()->inLane(race,seat));
}
bool lab(const Weekend& w,Panel p) {return w.spec().setup.value("driver_lab","")==route(p).action;}
void order(Front& f,Command what,int seat,Json data) {
    const bool accepted=f.recording->act(what,size_t(seat),std::move(data));
    if (!accepted && what==Command::jam) f.notify("The crew cannot safely release that car on its current tyres.");
    if (!accepted && what==Command::accept) f.notify("No change to the pit plan.");
    f.commitEvent(false);
}
void control(Front& f,std::string id,Box area,std::string caption,Action call,bool available,
             bool selected,int key,std::string help) {
    auto style=selected?Style::selected:available?Style::normal:Style::inactive;
    if (!available && selected) {
        f.b.rect(area,teal);f.b.border(area,line);
        f.b.rect({area.x+5,area.y+6,3,area.h-12},gold);
        f.b.label(area.cx(),area.cy()-6,caption,11,card,Face::mono,area.w-18,Align::centre);
        return;
    }
    f.button({std::move(id),std::move(caption),key,style,std::move(help)},area,std::move(call));
}
void small(Board& b,float x,float y,std::string_view value,Colour tone,float width,Align align) {
    b.label(x,y,value,10,tone,Face::mono,width,align,.8f);
}
std::string percent(double value) {return fixed(100*value,0)+"%";}
void heading(Front& f,Panel p,std::string_view tag) {
    const auto& w=run(f);const auto& r=route(p);
    std::string_view status=f.page=="driver-deck"?"WEEKEND":w.complete()?"RESULT":
        w.started()&&!w.done()?"PAUSED":p==Panel::crew||p==Panel::strategy?"RACE GRID":"GARAGE";
    if (p==Panel::engineers && !w.complete()) {
        if (w.started() && !w.done()) status=w.report().run==Run::race?"PIT WALL":"ON TRACK";
        else if (desk(f).from=="result") status="DEBRIEF";
        else status=f.plan.run==Run::race?"RACE GRID":f.plan.run==Run::qualifying?"QUALIFYING":"PRACTICE";
    }
    f.b.header(f.page=="driver-deck"?"DRIVER & CREW":r.title,w.spec().year,
        std::string(status)+"    "+std::string(r.keyName),false);
    f.b.title(48,98,upper(readable(w.spec().track)),32,ink,657);
    if (!tag.empty()) small(f.b,1232,109,tag,teal,489,Align::right);
    else if (w.started()) {
        std::string session=w.report().run==Run::practice?"FREE PRACTICE":w.report().run==Run::qualifying?"QUALIFYING":
            "LAP "+digits(std::max(w.race().cars[0].lap,w.race().cars[1].lap))+" / "+digits(w.spec().laps);
        small(f.b,1232,109,session+"    /    "+(w.race().elapsed?clockText(w.race().elapsed):"00:00.000"),teal,489,Align::right);
    } else small(f.b,1232,109,"GRAND PRIX",teal,489,Align::right);
}
void footer(Front& f,std::string_view note,std::initializer_list<Panel> links) {
    control(f,"driver-back",{1041,701,191,37},"BACK   ESC",[&f]{returnFrom(f);},true,false,VK_ESCAPE);
    float at=1031;
    for (auto p:links) {
        const auto& r=route(p);
        at-=138;
        control(f,std::string(r.page),{at,701,138,37},std::string(r.action=="team"?"TEAM":upper(r.action))+"  "+std::string(r.keyName),
                [&f,p]{open(f,p);},true,false,r.liveKey);
        at-=8;
    }
    if (!note.empty()) f.b.label(49,710,note,14,ink,Face::bold,at-61);
}
void sheet(Front& f,Box box,int seat,std::string_view state,bool inverse) {
    auto& b=f.b;
    const auto& d=run(f).spec().grid.at(seat);
    b.rect(box,paper);b.border(box,ink);
    b.rect({box.x+1,box.y+1,box.w-2,44},inverse?dark:teal);
    b.rect({box.x+1,box.y+1,59,44},inverse?teal:dark);
    b.title(box.x+30,box.y+10,digits(d.carNumber),24,card,54,Align::centre);
    b.title(box.x+74,box.y+12,upper(d.name),21,card,350);
    if (!state.empty()) small(b,box.right()-18,box.y+17,state,inverse?mint:gold,144,Align::right);
}
std::string location(const Weekend& w,int seat) {
    if (!w.started()) return "GARAGE";
    const auto& r=w.race();
    const auto& c=r.cars.at(seat);
    if (c.retired) return "RETIRED";
    if (c.finished) return "FINISHED";
    if (r.visiting(seat)) return "PIT LANE";
    if (r.waiting(seat)) return "GARAGE";
    if (w.countdown() || w.forming()) return "GRID";
    return "ON TRACK";
}
} // namespace df::ui::driver_desk

namespace df::ui {
using namespace driver_desk;
bool driverEnter(Front& f,std::string_view id) {
    if (f.page!="garage") return false;
    for (auto p:panels) if (route(p).action==id) {
        exhibition(f,p);
        return true;
    }
    return false;
}
bool driverPage(Front& f) {
    if (f.page=="driver-deck") {
        heading(f,Panel::team,"DRIVER & CREW");
        for (int i=0;i<int(panels.size());++i) {
            auto p=panels[i];
            const auto& r=route(p);
            control(f,std::string(r.page),Box{48,170,1184,248}.row(i/3,3,16).column(i%3,3,14),
                std::string(r.title)+"   "+std::string(r.keyName),[&f,p]{open(f,p);},true,false,r.liveKey);
        }
        footer(f);return true;
    }
    constexpr std::array draw{fitness,mind,team,politics,crew,strategy,engineers};
    for (size_t i=0;i<panels.size();++i) if (f.page==route(panels[i]).page) {
        draw[i](f);return true;
    }
    return false;
}
bool driverLive(Front& f,int key) {
    if (f.page!="live" || !f.recording || run(f).spec().kind!=career::SessionKind::Championship) return false;
    if (const auto* control=run(f).federationControl();control && control->notice().pending && !run(f).pits().delegate)
        return false;
    for (auto p:panels) if (route(p).liveKey==key) {
        open(f,p);return true;
    }
    return false;
}
void driverWeekendLinks(Front& f) {
    if (!f.recording || run(f).spec().kind!=career::SessionKind::Championship) return;
    f.button({"driver-deck","DRIVER & CREW",0,Style::soft},{524,688,265,43},[&f]{
        desk(f).from="weekend";f.go("driver-deck");
    });
    for (auto p:{Panel::fitness,Panel::mind,Panel::team,Panel::politics,Panel::engineers}) {
        const auto& r=route(p);
        f.button({std::string(r.page),"",r.garageKey},{},[&f,p]{open(f,p);});
    }
    if (std::ranges::any_of(panels,[&f](Panel p){return lab(run(f),p);}))
        f.button({"driver-race","",'R'},{},[&f]{launch(f);});
}
} // namespace df::ui
