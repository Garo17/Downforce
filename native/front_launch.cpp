#include "gl.hpp"
#include "pit_desk.hpp"
#include <cmath>
#include <numbers>

namespace df::ui {
using namespace pit;
namespace {
void revs(Board& b,Point c,double rpm) {
    auto tip=[&](double value,float radius) {
        double a=(135+value*270./10000)*std::numbers::pi/180;
        return Point{c.x+radius*float(std::cos(a)),c.y+radius*float(std::sin(a))};
    };
    b.ellipse(c,94,94,dim,1,96);b.ellipse(c,92,92,0x0c1d20,1,96);
    for (int i=0;i<=40;++i) {
        double k=i*250;
        b.rule(tip(k,84),tip(k,i%4?78.f:71.f),(i>=12&&i<=34)?mint:line,i%4?1.2f:2.5f);
        if (!(i%4)) {
            auto p=tip(k,59);
            b.label(p.x,p.y-6,std::to_string(i/4),11,card,Face::mono,30,Align::centre);
        }
    }
    auto t=tip(std::clamp(rpm,0.,10000.),75);
    Point d{(c.y-t.y)*.052f,(t.x-c.x)*.052f};
    b.triangle(c+d,c-d,t,0xfe592b);b.ellipse(c,7,7,card);b.ellipse(c,4,4,dark);
    b.label(c.x,c.y+32,"× 1000",10,line,Face::mono,80,Align::centre);
    b.label(c.x,c.y+49,"RPM",14,card,Face::mono,80,Align::centre);
}
struct Advisory {std::string_view tag,tip;Colour colour=teal;};
Advisory tipFor(LaunchPlan p,bool wet,bool dirty) {
    if (p.rpm<=3750 && p.bite>=65) return {"STALL RISK","Raise the revs or soften the clutch bite.",red};
    if (p.rpm>=6750 || p.bite>=65 || (wet && p.rpm>5000)) return {"WHEELSPIN","Lower the revs or ease the bite.",red};
    if (p.bite<=35) return {"SLIP","A low bite keeps the clutch plates slipping longer.",red};
    if (wet) return {"WET GRID","Try 3,750–4,500 RPM and 40–50% bite."};
    if (dirty) return {"LOW GRIP","Ease the bite if the rear tyres spin."};
    return {"DRY GRID","Try 4,500–5,500 RPM and 45–55% bite."};
}
}
void Front::launchBoard() {
    const auto& w=recording->weekend();
    const bool live=w.started() && !w.done();
    const bool main=live && w.report().run==Run::race;
    const bool enabled=!live || (main && w.choice().gridSequence && w.countdown()>30);
    const auto& s=w.spec();
    const auto order=main || w.qualified() ? w.report().grid:startingOrder(s.seed);
    auto sky=std::ranges::find(weatherNames,s.weather);
    bool wet=main ? w.race().environment()->forecast().wetStart :
        Forecast(plan.sky.value_or(sky==weatherNames.end()?Sky::dry:Sky(sky-weatherNames.begin())),s.seed,s.laps,w.venue().nominal).wetStart;
    bool parade=main?w.formationTick()>=0:plan.formation;
    const auto& nodes=w.venue().course.nodes;
    auto grid=drivers::startingGrid(nodes,w.venue().course.physics.get(),6,w.venue().course.physics->circuit->length,false);
    double a=(grid[0].heading+grid[1].heading)/2;
    bool single=std::abs((grid[1].y-grid[0].y)*std::cos(a)-(grid[1].x-grid[0].x)*std::sin(a))<1.2;
    top(b,w,"START PROCEDURE",upper(readable(s.track)));
    b.title(50,97,"RACE START",35,ink,413);
    b.label(622,111,main||w.qualified()?"STARTING GRID":"PROVISIONAL GRID",13,dim,Face::mono,245,Align::right,1);
    b.label(654,111,wet?"WET START":"DRY START",13,teal,Face::mono,223,Align::left,1);
    b.label(1228,111,enabled?"DRIVER ORDERS":"ORDERS LOCKED",13,dim,Face::mono,288,Align::right,1);
    for (int i=0;i<2;++i) {
        auto unit=factory::fit(w.fitted(),i);
        bool manual=(main?w.choice().seat:plan.seat)==size_t(i);
        const int pos=int(std::ranges::find(order,i)-order.begin());
        auto cfg=plan.launch[i].value_or(LaunchPlan{1,wet?4000:5000,unit.engine.gearbox?unit.engine.gearbox->bite:50});
        if (main) cfg=w.race().vehicle(i).engine.state.launch.plan;
        auto apply=[this,i,main](LaunchPlan setup){
            if (main && !recording->act(C::launch,i,Json::array({setup.style,setup.rpm,setup.bite})))
                throw std::invalid_argument("The starting procedure is locked.");
            plan.launch[i]=setup;
        };
        auto tyre=main?w.race().vehicle(i).wheels.setup.tyres.compound:
            !plan.strategy.plans[i].empty()?*plan.strategy.plans[i].front().compound:wet?TyreCompound::wet:TyreCompound::supersoft;
        float x=50+607.f*i;
        b.panel({x,150,571,407});
        b.rect({x,150,571,46},teal);b.rect({x,150,59,46},dark);
        b.title(x+17,162,digits(i+7),22,card);
        b.title(x+75,162,manual?"YOU":upper(s.grid[i].name),22,card,204);
        b.label(x+290,166,"P"+std::to_string(pos+1)+" / "+(single?"CENTRE":pos%2?"DIRTY":"CLEAN"),13,gold,Face::mono,129);
        b.label(x+549,166,type[int(tyre)],12,card,Face::mono,133,Align::right);
        b.rect({x,196,571,205},dark);
        revs(b,{x+116,298},manual?(main?w.race().cars[i].rpm:0.):cfg.rpm);
        b.rule({x+241,298},{x+549,298},dim);
        std::string id="grid-"+std::to_string(i);
        for (int j=0;j<2;++j) {
            float y=220.f+j*91;
            int value=j?cfg.bite:cfg.rpm;
            name(b,x+321,y, j?"CLUTCH BITE":manual?"THROTTLE":"STARTING RPM",173,line);
            b.title(x+391,y+25,!j&&manual?"W / UP":std::to_string(value)+(j?"%":""),28,card,155,Align::centre);
            if (!j && manual) continue;
            for (int dir:{-1,1}) {
                auto step=cfg;
                int target=value+dir*(j?5:250);
                bool valid=j?(target>=30 && target<=70):(target>=3000 && target<=8500);
                if (j) step.bite=target;else step.rpm=target;
                button({id+(j?"bite":"rpm")+(dir>0?"+":"-"),dir>0?"+":"-",0,enabled&&valid?Style::soft:Style::inactive},
                    {x+(dir<0?244.f:493.f),y+14,55,45},[apply,step]{apply(step);});
            }
        }
        name(b,x+19,437,manual?"MANUAL START":"APPROACH",133,teal);
        if (!manual) for (int j=0;j<3;++j) {
            auto picked=cfg;picked.style=j;
            button({id+"style"+std::to_string(j),std::array{"SAFE","BALANCED","ATTACK"}[j],0,
                cfg.style==j?Style::selected:enabled?Style::soft:Style::inactive},
                Box{x+135,421,417,41}.column(j,3,7),enabled?Action([apply,picked]{apply(picked);}):Action([]{}));
        }
        auto hint=tipFor(cfg,wet,!single && pos%2);
        if (main && !w.countdown()) {
            const auto& launch=w.race().vehicle(i).engine.state.launch;
            name(b,x+20,482,launch.jump?"JUMP START   +10 S":launch.stalled?"STALLED":launch.bogged?"BOGGED":"REACTION",236,launch.jump?red:teal);
            b.label(x+20,509,fixed(launch.reaction,3)+" s    /    0–100 km/h   "+
                (launch.time100?fixed(launch.time100,3)+" s":"—")+"    /    SPIN   "+pct(launch.spin),13,ink,Face::mono,523);
        } else {
            name(b,x+20,482,manual?"FIRST GEAR":hint.tag,400,manual?teal:hint.colour);
            b.label(x+20,509,manual?"Wait for the lights to go out, then feed in power.":hint.tip,14,ink,Face::bold,526);
        }
    }
    b.rect({51,580,1177,91},field);
    if (!live) button({"grid-formation",parade?"SKIP WARM-UP":"RUN WARM-UP",0,Style::soft},{67,603,197,44},[this]{plan.formation=!plan.formation;});
    else b.title(81,612,w.forming()?"WARMING TYRES":w.countdown()?"START LIGHTS":"RACING",20,ink,183);
    name(b,300,604,parade?"FORMATION LAP ON":"FORMATION LAP OFF",355,teal);
    b.label(300,634,parade?"The cars weave to heat their tyres and use fuel before the lights.":"The cars will start from their boxes with cold tyres.",
            14,ink,Face::bold,888);
    auto done=[this,main]{
        if (main) commitEvent(false);
        auto dest=backPage;go(dest);if(dest=="wall-hardware")selection=9;
    };
    button({"close-grid","ESC   RETURN",VK_ESCAPE},{51,706,182,34},done);
    b.label(260,716,enabled?"Changes apply to both drivers.":"The start is locked for the last quarter second.",12,dim);
    button({"grid-ready","CONTINUE    ENTER",VK_RETURN,Style::selected},{954,706,272,34},done);
}
} // namespace df::ui
