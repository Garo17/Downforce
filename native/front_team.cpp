#include "gl.hpp"
#include "broadcast.hpp"
#include "pit_desk.hpp"
#include "tyre_review.hpp"
#include <cmath>

namespace df::ui {
namespace {
using namespace pit;
constexpr Colour night=0x102527,blue=0xa2dcee;
void text(Board& b,float x,float y,std::string_view s,float w,Colour col=card,int size=14,Align align=Align::left) {
    size=std::max(9,int(std::round(.78f*size)));
    b.label(x,y-size*.5f,s,size,col,Face::mono,w,align,.45f);
}
void panelKey(Front& f,std::string id,Box box,int key,std::string caption,Action call,bool selected=false) {
    auto& b=f.b;
    bool hot=b.link(id,box,key);
    f.actions[id]=std::move(call);
    b.rect(box,hot?teal:selected?gold:night);b.border(box,hot||selected?gold:dim);
    text(b,box.cx(),box.cy(),caption,box.w-10,selected&&!hot?ink:hot?gold:card,14,Align::centre);
}
std::string interval(const Weekend& w,int i,int lead) {
    auto& r=w.race();auto& car=r.cars[i];auto& t=w.report().timing[i];
    if (t.reason=="Disqualified") return "DSQ";
    if (car.retired) return "OUT";
    if (r.live() && r.live()->director.stewards[i].blackFlag) return "BOX / DSQ";
    if (r.visiting(i)) return "PIT";
    if (w.countdown() || w.forming()) return "GRID";
    if (w.report().run!=Run::race) return t.best?fixed(*t.best,3):r.waiting(i)?"WAIT":"—";
    if (i==lead) return "LEADER";
    if (w.paperTiming()) {
        const auto stamp=r.interval(i,lead,true);
        return stamp?(*stamp>=0?"+":"")+fixed(*stamp,1):"--";
    }
    int laps=int((r.progress(lead)-r.progress(i)+1.e-6)/r.length());
    if (laps>0) return "+"+std::to_string(laps)+(laps==1?" LAP":" LAPS");
    auto gap=r.interval(i,lead);
    return gap?"+"+fixed(*gap,2):"--";
}
void timingDesk(Front& f) {
    auto& b=f.b;auto& rec=*f.recording;
    auto& w=rec.weekend();auto& r=w.race();auto& report=w.report();
    auto order=report.run!=Run::race?timingOrder(report.timing,w.sessionSeed()):
        w.forming()||w.countdown()?report.grid:w.timingPositions();
    auto& banner=tv(f);
    b.rect({14,76,326,434},night);
    if (!banner.log) {
        for(auto [x,what]:{std::pair{28.f,"P"},{60.f,"NO"},{101.f,"DRIVER"},{200.f,"TY"},{226.f,"LAP"},{285.f,"GAP"}})
            text(b,x,94,what,90,0xbaccc0,12);
        for(int k=0;k<6;++k) {
            int i=order[k];
            auto& car=r.cars[i];auto& entry=w.spec().grid[i];auto& colour=entry.paint;
            float y=111.f+k*39;
            auto id="driver"+std::to_string(i);
            bool hot=b.link(id,{14,y,326,39},'1'+i);
            f.actions[id]=[&f,i]{f.recording->view.focus=i;f.raceAudio.reset();tv(f).lastChange=f.seconds;};
            if (hot || i<2) b.rect({14,y,326,39},hot?teal:0x184741);
            if (rec.view.focus==i) b.rect({14,y,4,39},gold);
            b.rule({14,y},{340,y},dim);
            Colour col=i<2?mint:card;
            b.title(33,y+10,std::to_string(k+1),20,col,21,Align::centre);
            b.rect({53,y+7,37,26},Colour(colour[0]<<16|colour[1]<<8|colour[2]));
            text(b,71,y+20,digits(car.number),33,white,15,Align::centre);
            auto last=entry.name.find_last_of(' ');
            text(b,101,y+20,w.choice().seat==i?"YOU":upper(entry.name.substr(last==entry.name.npos?0:last+1)),90,col,15);
            badge(b,{208,y+20},r.vehicle(i).wheels.setup.tyres.compound,11);
            auto* time=r.lapTimer(i);
            text(b,239,y+20,std::to_string(time?time->laps:0),30,col,14,Align::centre);
            text(b,329,y+20,interval(w,i,order[0]),72,i==order[0]?gold:col,14,Align::right);
        }
    }
    float topY=banner.log?77.f:345.f;
    b.rule({14,topY},{340,topY},dim);
    text(b,27,topY+23,banner.log?"RACE LOG":w.paperTiming()?"LAP CHART":"PIT BOARD",167,gold);
    panelKey(f,"events",{207,topY+6,122,32},'L',banner.log?"TIMING   L":"LOG    L",[&f]{auto& v=tv(f);v.log=!v.log;});
    float y=topY+55;
    if (auto* live=r.live()) {
        for (auto it=live->events.rbegin();it!=live->events.rend() && y<501;++it) {
            int sec=int(it->tick/120);
            text(b,26,y,digits(sec/60)+":"+digits(sec%60),49,0xbaccc0,12);
            bool alert=it->kind==LiveEvent::Kind::retired || it->kind==LiveEvent::Kind::impact || it->kind==LiveEvent::Kind::flag;
            const std::string who=it->driver<6?digits(int(it->driver)+7)+"  ":"";
            text(b,82,y,who+it->text,247,alert?gold:it->driver<2?mint:card,12);y+=22;
        }
    }
    if (y<478 && r.environment() && r.environment()->forecast().expectedWater(0)>.14) {
        text(b,26,y,"00:00",49,0xbaccc0,12);
        text(b,82,y,"Wet start, treaded tyres advised",247,gold,12);y+=22;
    }
    if (y<501) {
        text(b,26,y,"00:00",49,0xbaccc0,12);
        text(b,82,y,w.spec().grid[0].teamName+(report.run==Run::race?" on the grid":" in the garage"),247,mint,12);
    }
}
void carPanel(Front& f,int i) {
    auto& b=f.b;auto& rec=*f.recording;auto& w=rec.weekend();auto& r=w.race();
    auto& c=r.cars[i];auto& fit=r.vehicle(i);auto& e=fit.engine.state;auto& tyres=fit.wheels;
    auto& timing=w.report().timing[i];const auto order=w.requestedOrder(i);
    bool main=w.report().run==Run::race;
    bool active=!c.retired && !c.finished;
    float x=14.f+632*i;
    const auto id=std::to_string(i);
    b.rect({x,519,620,188},paper);b.border({x,519,620,188},ink);
    b.rect({x,519,620,38},teal);b.rect({x,519,56,38},night);
    b.title(x+28,526,digits(c.number),25,card,45,Align::centre);
    b.title(x+69,527,upper(w.spec().grid[i].name),22,card,180);
    auto slot=int(std::ranges::find(w.report().grid,i)-w.report().grid.begin())+1;
    const auto positions=w.timingPositions();
    const int chartPosition=int(std::ranges::find(positions,i)-positions.begin())+1;
    text(b,x+260,538,c.retired?"OUT":"P"+std::to_string(w.countdown()?slot:chartPosition),42,gold,18);
    if (w.liveTelemetry()) {
        text(b,x+310,538,"G"+std::to_string(c.gear)+"  "+fixed(std::abs(c.speed)*3.6,0)+" KM/H",89,card,13);
        text(b,x+404,538,"OIL "+fixed(e.oil.pressure),64,e.oil.warning?gold:mint,12);
        text(b,x+473,538,"RAD "+fixed(e.cooling.coolant,0)+"°",65,e.cooling.coolant>=103?gold:mint,12);
        text(b,x+542,538,"OIL "+fixed(e.cooling.oil,0)+"°",65,e.cooling.oil>=125?gold:mint,12);
    } else if (w.boardPending(i)) text(b,x+311,538,"ORDER ON PIT BOARD",233,gold,13);
    auto tap=[&](std::string prefix,Box area,std::string caption,Action call) {
        auto target=prefix+id;
        if(b.link(target,area,0,caption)) b.border(area,gold,2);
        f.actions[target]=std::move(call);
    };
    tap("follow", {x,519,620,38},"Follow this driver",[&f,i]{f.recording->view.focus=i;f.raceAudio.reset();});
    for (int k=0;k<2;++k) {
        text(b,x+13+152*k,572,k?"BEST":"LAST",42,dim,12);
        const double seconds=k?c.best:c.last;
        text(b,x+56+152*k,572,w.paperTiming() && seconds>0?fixed(seconds,1)+" s":clockText(seconds),105,ink,14);
    }
    if (!w.paperTiming()) for (int k=0;k<3;++k) {
        auto t=timing.sectors[k];
        text(b,x+321+k*98,572,"S"+std::to_string(k+1),21,dim,12);
        text(b,x+344+k*98,572,t?fixed(*t,3):"--.---",71,ink,13);
    }
    if (w.liveTelemetry()) {
    badge(b,{x+30,604},tyres.setup.tyres.compound,17);
    double wear=0,temp=0,damage=0;
    for (auto& wheel:tyres.state.tyres) {
        if (wheel.punctured) wear=1;
        for (auto& tread:wheel.tread) {wear=std::max(wear,tread.wear);temp+=tread.temperature/12;}
    }
    if (auto* live=r.live()) damage=std::ranges::max(live->entries[i].health.damage);
    text(b,x+54,596,pct(std::max(0.,1-wear))+"  "+fixed(temp,0)+" C",105,wear>.86?red:teal,13);
    text(b,x+58,615,fixed(tyres.life())+" LAPS",100,dim,12);
        tap("tyre-status",{x+6,584,148,37},"Compare tyre temperatures and pressures",[&f]{openTyreReview(f);});
    b.rect({x+162,584,82,37},damage>.5?red:teal);
    text(b,x+203,594,"CAR   H",72,card,11,Align::centre);
    text(b,x+203,611,pct(std::max(0.,1-damage)),73,card,13,Align::centre);
    tap("health",{x+162,584,82,37},"Inspect car condition",[&f,i]{f.openWall("wall");f.seat=i;});
    text(b,x+262,596,"FUEL  "+fixed(e.fuel)+" / 30",173,e.fuel<1?red:teal);
    text(b,x+262,615,"RANGE  "+fixed(e.fuel/std::max(.05,e.fuelDuty))+" LAPS",173,teal,12);
    tap("fuel-level",{x+252,584,184,37},"Fuel system",[&f,i]{f.openWall("wall-hardware");f.seat=i;f.selection=5;});
    }
    auto& rows=w.pits().plans[i];
    auto stop=std::ranges::find_if(rows,[&](auto& plan){return plan.lap>=c.lap;});
    std::string caption=!main?"PIT WALL":w.pits().visits[i]?"IN PIT":stop==rows.end()?"PIT PLAN":"PIT LAP "+std::to_string(stop->lap);
    f.button({"plan"+id,caption+"    >",i?'N':'B',Style::selected},{x+445,584,162,37},[&f,i]{
        f.openWall("race-plan");f.seat=i;
    });
    text(b,x+12,645,"PACE",48,dim,12);text(b,x+328,645,"MIX",36,dim,12);text(b,x+12,682,"TACTIC",65,dim,12);
    auto choice=[&](Box box,std::string keyName,int key,std::string label,OrderField field,int value,bool selected,bool enabled) {
        f.button({keyName+id+std::to_string(value),label,key,!enabled?Style::inactive:selected?Style::selected:Style::soft},box,
            [&f,i,field,value] {
                auto& recording=*f.recording;auto& meeting=recording.weekend();
                if (!recording.order(i,field,value)) {f.notify("Order declined.");return;}
                if (meeting.report().run==Run::race && meeting.pits().delegate) recording.act(C::crewAuto,0,false);
            });
    };
    for (int k=0;k<3;++k) {
        auto key=w.choice().seat?0:(i?"ASD":"QWE")[k];
        choice(Box{x+64,630,245,30}.column(k,3,4),"pace",key,std::array{"SAVE","NORMAL","PUSH"}[k],OrderField::pace,k,k==order.pace,active);
        choice(Box{x+366,630,242,30}.column(k,3,4),"mix",0,std::array{"LEAN","STD","RICH"}[k],OrderField::mixture,k,k==order.mixture,active);
    }
    for (int k=0;k<4;++k) {
        int option=std::array{0,3,1,2}[k];
        choice(Box{x+81,667,527,30}.column(k,4,4),"tactic",0,std::array{"RACE","DEFEND","HOLD","LET BY"}[k],
               OrderField::tactic,option,option==int(order.tactic),active && main && w.choice().seat!=i);
    }
}
void weatherDesk(Front& f) {
    auto& b=f.b;auto& w=f.recording->weekend();auto& env=*w.race().environment();
    b.rect({14,716,849,45},night);
    auto shade=env.rain>.03?blue:gold;
    b.ellipse({38,739},7,7,shade);
    for(int j=-1;j<=1;++j) if(env.rain>.03) b.rule({40.f+7*j,746},{36.f+7*j,753},blue,2);
    else {
        b.rule({38.f+10*j,729},{38.f+14*j,725},gold,1.5f);
        b.rule({38.f+10*j,749},{38.f+14*j,753},gold,1.5f);
    }
    for(float x:{163.f,280.f,381.f}) b.rule({x,724},{x,754},dim);
    text(b,61,729,env.rain>.55?"HEAVY RAIN":env.rain>.03?"RAIN":"CLEAR",96,card,13);
    int mins=int(std::round(env.hour*60))%1440;
    text(b,61,748,digits(mins/60)+":"+digits(mins%60)+" LOCAL",96,blue,12);
    text(b,174,729,"AIR",51,blue,12);text(b,174,748,"TRACK",51,blue,12);
    text(b,269,729,fixed(env.ambient,0)+"°C",45,card,13,Align::right);
    text(b,269,748,fixed(env.road,0)+"°C",45,card,13,Align::right);
    bool wet=env.water>.005;
    text(b,330,729,wet?"WATER":"RUBBER",86,card,12,Align::centre);
    text(b,330,748,pct(wet?env.water:env.lineRubber()),86,wet?blue:gold,13,Align::centre);
    for (int j=0;j<3;++j) {
        float x=397.f+72*j;
        text(b,x,734,"S"+std::to_string(j+1)+"  "+pct(env.sector[j]),66,card,12);
        b.meter({x,747,56,4},env.sector[j],blue,dim);
    }
    text(b,847,738,(wet?std::string(env.water>.24?"WETS   /   ":"SLICKS   /   "):"")+env.forecast().outlook(env.elapsed),233,blue,13,Align::right);
    for (int j=0;j<3;++j)
        f.button({"sky"+std::to_string(j),std::array{"SKY T","GRIP G","HEAT K"}[j],w.choice().seat&&j==1?0:"TGK"[j]},
            Box{875,719,244,39}.column(j,3,5),[&f,j]{f.openWall("wall-track");f.selection=j;});
    f.button({"alerts",tv(f).autoPause?"AUTO PAUSE ON":"AUTO PAUSE OFF",'F',tv(f).autoPause?Style::selected:Style::soft,
        "Pause on warnings, weather changes, contact, invalid laps and retirements"},{1126,719,140,39},
        [&f]{auto& t=tv(f);t.autoPause=!t.autoPause;});
}
}
void teamDesk(Front& f) {
    auto& b=f.b;auto& record=*f.recording;auto& w=record.weekend();auto& r=w.race();
    b.rect({0,0,1280,63},night);
    for (int i=0;i<5;++i) for (int j=0;j<3;++j) if (!((i+j)%2)) b.rect({17.f+5*i,24.f+5*j,5,5},gold);
    b.title(54,16,"DOWNFORCE",31,card,154);
    b.rule({224,11},{224,53},dim);
    text(b,244,32,upper(readable(w.spec().track)),181,card,18);
    int lap=1;
    for (auto& car:r.cars) lap=std::max(lap,car.lap);
    auto mode=w.report().run;
    text(b,435,32,mode==Run::race?"LAP "+digits(std::min(lap,w.spec().laps))+"/"+digits(w.spec().laps):
        mode==Run::practice?"PRACTICE":"QUALIFYING",134,gold,17);
    text(b,581,32,r.elapsed?clockText(r.elapsed):"00:00.000",119,card,18);
    panelKey(f,"pause",{713,13,98,37},VK_SPACE,f.paused?"RESUME":"PAUSE",[&f]{f.paused=!f.paused;f.held.fill(false);f.accumulator=0;});
    for(int j=0;j<5;++j) {
        int rate=1<<j;
        panelKey(f,"rate"+std::to_string(rate),{820.f+j*53,13,49,37},0,std::to_string(rate)+"x",[&f,rate]{
            if (!f.recording->weekend().choice().seat) f.recording->view.rate=rate;
            else f.notify("Return the car to its driver to change simulation speed.");
        },record.view.rate==rate);
    }
    panelKey(f,"map",{1094,13,82,37},VK_TAB,"MAP",[&f]{cameraKeys(f,VK_TAB);});
    panelKey(f,"suspend",{1185,13,81,37},VK_ESCAPE,"MENU",[&f]{f.suspend();});
    timingDesk(f);
    for(int i=0;i<2;++i) carPanel(f,i);
    weatherDesk(f);
}
} // namespace df::ui
