#include "gl.hpp"
#include "works_ui_internal.hpp"
#include "exhibition.hpp"
#include "inspection.hpp"
#include "gp_driver.hpp"
#include <numbers>
#include <numeric>

namespace df::ui::works {
namespace {

struct SetupDesk {
    Json draft;
    std::string key,parent;
    int parameter=0;
    double steer=0,phase=0,last=0;
    bool sweeping=false,hold=false;
    double responseTime=0;
    int alignmentRow=0;
};
struct BrakeBench {
    Json adjustment;
    BrakeMaterial material=BrakeMaterial::iron;
    std::array<double,80> front{},rear{};
};

struct Setting {
    std::string_view key,title,unit;
    int low,high,step;
    double scale=1.;
};
constexpr std::array suspension{
    Setting{"spring","SPRING RATE","N/mm",20,160,5},
    Setting{"bump","BUMP DAMPING","N s/m",500,5000,100},
    Setting{"rebound","REBOUND DAMPING","N s/m",500,7000,100},
    Setting{"bar","ANTI-ROLL BAR","N/mm",0,100,5},
    Setting{"height","RIDE HEIGHT","mm",12,100,2}
};
constexpr std::array geometry{
    Setting{"front_camber","FRONT CAMBER","°",-500,200,10,.01},
    Setting{"rear_camber","REAR CAMBER","°",-500,200,10,.01},
    Setting{"caster","CASTER","°",0,1200,25,.01},
    Setting{"front_toe","FRONT TOE","°",-100,100,5,.01},
    Setting{"rear_toe","REAR TOE","°",-100,100,5,.01}
};
constexpr std::array brake{
    Setting{"bias","FRONT BIAS","%",48,72,1},
    Setting{"pressure","LINE PRESSURE","bar",70,120,5},
    Setting{"front","FRONT DUCT","",1,5,1},
    Setting{"rear","REAR DUCT","",1,5,1}
};
constexpr std::array gearbox{
    Setting{"final","FINAL DRIVE","",270,460,1,.01},
    Setting{"power","POWER LOCK","%",0,100,5},
    Setting{"coast","COAST LOCK","%",0,100,5},
    Setting{"preload","PRELOAD","Nm",0,200,10},
    Setting{"bite","CLUTCH BITE","%",30,70,5}
};

Json encode(const AxleSuspension& axle) {
    return Json::object({{"spring",axle.spring},{"bump",axle.bump},{"rebound",axle.rebound},
                         {"bar",axle.bar},{"height",axle.height}});
}
Json encode(const WheelGeometry& a) {
    return Json::object({{"front_camber",a.frontCamber},{"rear_camber",a.rearCamber},
                         {"caster",a.caster},{"front_toe",a.frontToe},{"rear_toe",a.rearToe}});
}
Json encode(const WheelSuspension& a) {
    auto result=Json::object({{"front",encode(a.front)},{"rear",encode(a.rear)}});
    if (a.geometry) result["geometry"]=encode(*a.geometry);
    return result;
}
Json encode(const WheelBrakeSetup& a) {
    return Json::object({{"bias",a.bias},{"pressure",a.pressure},{"front",a.frontDuct},{"rear",a.rearDuct}});
}
Json encode(const GearSetup& a) {
    auto ratios=Json::array();
    for (int i=0;i<a.count;++i) ratios.push_back(a.ratios[i]);
    return Json::object({{"ratios",std::move(ratios)},{"final",a.finalDrive},{"power",a.power},
                         {"coast",a.coast},{"preload",a.preload},{"paddles",a.paddles},{"mode",a.mode},{"bite",a.bite}});
}
VehicleSetup stock(Front& f,int car) {
    const auto withoutSetup=[car](career::SessionSpec original,factory::SessionRole role) {
        if (original.setup.is_object())
            for (auto key:{"suspension","brake_setup","gear_setup"}) original.setup.as_object().erase(key);
        return factory::fit(original,car,role);
    };
    if (auto w=meeting(f)) return withoutSetup(w->fitted(),factory::SessionRole(f.plan.run));
    const auto c=career(f);
    if (c && c->mode()==Mode::Championship)
        return withoutSetup(f.next.value(),factory::SessionRole::race);
    if (!c) {
        const auto exhibitionStock=[car](const auto& entry) {
            auto fitted=VehicleSetup::grandPrix(entry.year,0,entry.turbo,entry.tunnels);
            fitted.floor.ride=entry.ride[car];
            if (entry.tunnels)
                fitted.wheels.suspension.front.height=fitted.wheels.suspension.rear.height=fitted.floor.height();
            return fitted;
        };
        return championshipDraft(f)?exhibitionStock(f.championshipEntry()):exhibitionStock(exhibition(f));
    }
    const auto& d=c->document();
    bool turbo=d.value("turbo",false);
    const auto& floor=child(d,"ground");
    bool tunnels=floor.value("tunnels",false);
    auto fitted=VehicleSetup::grandPrix(c->rules().year,0,turbo,tunnels);
    if (tunnels) {
        fitted.floor.ride=floor["ride"][car].get<int>();
        fitted.wheels.suspension.front.height=fitted.wheels.suspension.rear.height=fitted.floor.height();
    }
    fitted.wheels.brakes.material=brakeMaterialFor(fitted.spec.year,d["designs"][0].value("reliability",0));
    return fitted;
}
Json defaults(const VehicleSetup& fitted,std::string_view key) {
    if (key=="suspension") return encode(fitted.wheels.suspension);
    if (key=="brake_setup") return encode(fitted.wheels.brakes);
    return encode(fitted.engine.gearbox.value_or(GearSetup{}));
}
void initialize(Front& f,SetupDesk& e,std::string key) {
    auto& v=visit(f);
    const bool editingGeometry=v.last=="suspension" || v.last=="geometry";
    if (v.last==f.page || (editingGeometry && key==e.key)) return;
    e.key=std::move(key);
    e.parent=v.last=="era" || v.last=="ground" ? v.last : visit(f).origin;
    e.parameter=0;
    e.steer=e.phase=0;e.sweeping=e.hold=false;e.last=f.seconds;
    e.alignmentRow=0;e.responseTime=0;
    auto c=career(f);
    const auto* w=meeting(f);
    auto fitted=w?child(w->fitted().setup,e.key):c?child(c->season(),e.key):
        child(championshipDraft(f)?f.championshipEntry().setup:exhibition(f).setup,e.key);
    e.draft=fitted.is_array() ? fitted:Json::array({nullptr,nullptr});
}
void spinner(Front& f,Box box,std::string id,const Setting& option,int value,std::function<void(int)> update,
             bool enable,int previous=0,int next=0) {
    const std::string caption=fixed(option.scale*value,option.scale==1.?0:2)
        +(option.unit.empty()?"":" "+std::string(option.unit));
    if (enable) {
        f.arrows(id,box,caption,
            [option,update,value]{update(std::max(option.low,value-option.step));},
            [option,update,value]{update(std::min(option.high,value+option.step));},previous,next);
    } else f.b.label(box.cx(),box.y+11,caption,14,dim,Face::bold,box.w,Align::centre);
}
void choices(Front& f,Box box,std::string key,std::span<const std::string_view> names,int selected,
             std::function<void(int)> update,bool enabled,int first=0) {
    for (int i=0;i<int(names.size());++i) {
        auto bounds=box.column(i,int(names.size()));
        auto id=key+std::to_string(i);
        if (enabled) f.select(std::move(id),bounds,std::string(names[i]),first?first+i:0,selected==i,[update,i]{update(i);});
        else f.button({std::move(id),std::string(names[i]),0,selected==i?Style::selected:Style::inactive},bounds);
    }
}
void commit(Front& f,SetupDesk& e) {
    const auto key=e.key;
    const auto parent=e.parent;
    auto pair=e.draft;
    if (pair[0].is_null() && pair[1].is_null()) pair={};
    else if (key!="suspension")
        for (int i=0;i<2;++i) if (pair[i].is_null()) pair[i]=defaults(stock(f,i),key);
    if (auto w=meeting(f)) {
        auto bite=[w](int i) {
            auto box=factory::fit(w->fitted(),i).engine.gearbox;
            return box ? box->bite : 50;
        };
        const std::array previous{bite(0),bite(1)};
        f.recording->act(journal::Command::setupPair,0,Json::array({key,pair}));
        if (key=="gear_setup") for (int i=0;i<2;++i) {
            if (f.plan.launch[i] && previous[i]!=bite(i)) f.plan.launch[i]->bite=bite(i);
        }
        f.seat=visit(f).car;
        f.commitEvent(false);
        f.notify("Both cars ready for the next run.");
    } else if (career(f)) f.edit([&](Book& c) {
        if (c.mode()==Mode::Championship) {
            c.mutate([&](Json& season){
                factory::applyWeekendSetup(season,Json::object({{key,pair}}),c.year());
            });
            return;
        }
        if (key=="suspension") factory::setSuspension(c,pair);
        else if (key=="brake_setup") factory::setBrakes(c,pair);
        else factory::setGearbox(c,pair);
    },"Both cars' setup saved.");
    else {
        auto& setup=championshipDraft(f)?f.championshipEntry().setup:exhibition(f).setup;
        auto staged=setup;
        if (pair.is_null()) staged.as_object().erase(key);
        else staged[key]=std::move(pair);
        factory::detail::validateGarage(staged,year(f));
        setup=std::move(staged);
        f.notify(championshipDraft(f)?"Championship setup ready.":"Garage setup saved.");
    }
    f.go(parent);
}
void controls(Front& f,SetupDesk& e,int car,bool angles) {
    leave(f,e.parent);
    if (locked(f)) return;
    action(f,"reset-setup",{240,688,170,43},angles?"CLEAR ANGLES R":"RESET CAR R",[&e,car,angles,&f] {
        if (!angles) e.draft[car]={};
        else if (e.draft[car].is_object()) e.draft[car].as_object().erase("geometry");
        f.notify("Factory settings restored in the draft.");
    },'R');
    action(f,"copy-setup",{421,688,206,43},"COPY TO "+carNumber(1-car)+"   C",[&f,&e,car,angles]{
        if (!angles) e.draft[1-car]=e.draft[car];
        else {
            if (e.draft[1-car].is_null()) e.draft[1-car]=defaults(stock(f,1-car),e.key);
            if (child(row(e.draft,car),"geometry").is_null()) e.draft[1-car].as_object().erase("geometry");
            else e.draft[1-car]["geometry"]=e.draft[car]["geometry"];
        }
    },'C');
    if (const auto* w=meeting(f)) {
        const auto* best=w->bestSheet(car,f.timedRain);
        const std::string caption=f.timedRain?"WET BEST   B":"DRY BEST   B";
        action(f,"recall-setup",{638,688,214,43},caption,[&f,&e,car,best,angles] {
            if (!best) return;
            const auto& saved=(*best)[e.key];
            if (!angles) e.draft[car]=saved;
            else {
                if (e.draft[car].is_null()) e.draft[car]=defaults(stock(f,car),e.key);
                if (auto geometryRow=saved.find("geometry")) e.draft[car]["geometry"]=*geometryRow;
                else e.draft[car].as_object().erase("geometry");
            }
            f.notify("Recalled the "+fixed((*best)["seconds"].as_number(),3)+" s practice setup for "+carNumber(car)+".");
        },'B',best!=nullptr);
    }
    f.primary("apply-setup",{918,682,308,54},"APPLY SETUP",[&f,&e]{commit(f,e);});
}

void springDrawing(Board& b,Box box,const WheelSuspension& tune,double front,double rear) {
    b.panel(box,dark);
    b.lattice(box.inset(1),19,tint,.12f);
    label(b,box.x+13,box.y+13,"KERB RESPONSE    /    LEFT AXLES",box.w-25,white);
    for (int i=0;i<2;++i) {
        const float x=box.x+box.w*(.25f+i*.5f);
        const float travel=float(i?rear:front);
        const auto spring=i?tune.rear.spring:tune.front.spring;
        const float top=box.y+46+travel*.75f;
        const float bottom=box.bottom()-42;
        const auto colour=i?gold:0x83d8b0;
        b.rule({x-87,top},{x+87,top},white,3);
        b.rule({x-68,bottom},{x+68,bottom},white,3);
        b.rule({x,top},{x,bottom},line,9);
        b.rect({x-11,(top+bottom)*.5f,22,(bottom-top)*.5f},teal);
        const int coils=std::max(4,10-spring/20);
        for (int k=0;k<coils;++k) {
            const float p=top+9+(bottom-top-19)*k/coils;
            const float q=top+9+(bottom-top-19)*(k+1)/coils;
            b.rule({x-36,p},{x+35,q},colour,3);
        }
        b.label(x,box.bottom()-23,(i?"REAR  ":"FRONT  ")+fixed(travel,1)+" mm",11,colour,Face::mono,175,Align::centre);
    }
}
void suspensionTest(Front& f,const WheelSuspension& tune,Box box,SetupDesk& e) {
    WheelSetup setup;
    setup.suspension=tune;
    WheelSystem rig(setup);
    WheelInput in;
    std::array<double,145> front{},rear{};
    auto bump=[](int tick){return tick>0 && tick<12 ? .010*(1-std::cos(std::numbers::pi*tick/6)):0.;};
    for (int i=0;i<int(front.size());++i) {
        in.road[0].bump=bump(i-17);
        in.road[2].bump=bump(i-35);
        (void)rig.prepare(in);
        front[i]=rig.state.suspension.travel[0];
        rear[i]=rig.state.suspension.travel[2];
    }
    if (!e.hold) e.responseTime+=std::max(0.,f.seconds-e.last);
    e.last=f.seconds;
    const int frame=int(std::fmod(e.responseTime*120.,double(front.size())));
    springDrawing(f.b,{box.x,box.y,box.w,200},tune,front[frame],rear[frame]);
    for (auto& value:front) value=std::abs(value);
    for (auto& value:rear) value=std::abs(value);
    chart(f.b,{box.x,box.y+207,box.w,box.h-207},"WHEEL TRAVEL   /   MM",front,rear,22,"FRONT","REAR");
}
void geometryDrawing(Front& f,Box box,const WheelSetup& setup,SetupDesk& e) {
    auto& b=f.b;
    if (e.sweeping) {
        e.phase+=std::max(0.,f.seconds-e.last);
        e.steer=25*std::sin(e.phase*std::numbers::pi/3);
    }
    e.last=f.seconds;
    WheelSystem stand(setup);
    WheelInput input;
    input.steer=e.steer*std::numbers::pi/180;
    const auto forces=stand.step(input);
    b.panel(box,dark);
    b.lattice(box.inset(1),18,tint,.13f);
    label(b,box.x+16,box.y+15,"ALIGNMENT DATUM    /    TOE & CAMBER",box.w-32,white);
    const auto y=box.cy();
    b.rule({box.cx(),box.y+42},{box.cx(),box.bottom()-25},line,1);
    for (int i=0;i<2;++i) {
        const float ay=y+(i?97.f:-106.f);
        b.rule({box.x+28,ay},{box.right()-28,ay},line,1);
        for (float side:{-1.f,1.f}) {
            const auto& contact=forces.contacts[2*i+(side>0)];
            const float x=box.cx()+side*122;
            const auto drawTyre=[&](float direction,float d,float width,float length) {
                const Point forward{std::sin(direction)*length,std::cos(direction)*length};
                const Point across{std::cos(direction)*width,-std::sin(direction)*width};
                const Point center{x,ay+d};
                b.polygon({center+forward+across,center+forward-across,center-forward-across,center-forward+across},d?teal:line);
                b.rule(center-forward,center+forward,d?0x84d4ad:paper,2);
            };
            drawTyre(-float(contact.steer),-22,14,33);
            drawTyre(side*float(contact.camber),49,12,24);
            b.label(x+(side<0?-44:44),ay+43,signedValue(contact.camber*180/std::numbers::pi,2)+"°",10,tint,
                    Face::mono,75,side<0?Align::right:Align::left);
        }
        b.label(box.cx(),ay-11,i?"REAR":"FRONT",12,paper,Face::mono,105,Align::centre);
        b.label(box.cx(),ay+42,"CAMBER",10,line,Face::mono,106,Align::centre);
    }
    const auto adjust=[&e](int step) {
        e.sweeping=false;e.phase=0;
        e.steer=step?std::clamp(5*std::nearbyint(e.steer/5)+step,-25.,25.):0.;
    };
    action(f,"turn-left",{51,618,71,39},"<  A",[adjust]{adjust(-5);},'A');
    action(f,"centre",{129,618,173,39},signedValue(e.steer)+"°   Z  ZERO",[adjust]{adjust(0);},'Z');
    action(f,"turn-right",{309,618,71,39},"D  >",[adjust]{adjust(5);},'D');
    action(f,"sweep",{387,618,170,39},e.sweeping?"SPACE  PAUSE":"SPACE  SWEEP",[&e,&f]{
        e.sweeping=!e.sweeping;e.last=f.seconds;
    },VK_SPACE);
}
void suspensionEditor(Front& f,bool angles) {
    auto& e=f.state<SetupDesk>("works suspension");
    initialize(f,e,"suspension");
    const int car=visit(f).car;
    auto model=stock(f,car);
    factory::detail::applyGarage(model,Json::object({{"suspension",e.draft}}),size_t(car));
    const bool unlocked=!locked(f);
    const auto& tune=model.wheels.suspension;
    const auto values=tune.geometry.value_or(WheelGeometry{});
    base(f,angles?"WHEEL GEOMETRY":"SUSPENSION","CHASSIS");
    section(f,"suspension",{525,30,174,39},"RATES & RIDE  S",'S');
    section(f,"geometry",{709,30,155,39},"GEOMETRY  L",'L');
    cars(f,{584,100,644,49});
    action(f,"inspect-draft",{51,100,262,49},"INSPECT BOTH CARS   J",[&f,&e,car,angles] {
        auto draft=inspectPair(f,career(f)!=nullptr);
        for (int i=0;i<2;++i) {
            if (auto w=meeting(f)) draft.cars[i]=factory::fit(w->fitted(),i,factory::SessionRole(f.plan.run));
            else if (championshipDraft(f)) {
                const auto& entry=f.championshipEntry();
                draft.cars[i]=stock(f,i);
                draft.cars[i].spec.carNumber=7+i;
                if (entry.year>=career::firstChampionshipEra) draft.cars[i].wing={3,2,2};
                factory::detail::applyGarage(draft.cars[i],entry.setup,i);
            }
            draft.cars[i].wheels.suspension=stock(f,i).wheels.suspension;
            draft.suspended[i]=!e.draft[i].is_null();
            factory::detail::applyGarage(draft.cars[i],Json::object({{"suspension",e.draft}}),i);
        }
        if (auto w=meeting(f)) {
            draft.drivers={w->spec().grid[0].name,w->spec().grid[1].name};
            draft.team=w->spec().grid[0].teamName;
        }
        draft.year=draft.cars[0].spec.year;
        draft.selection=car;draft.steer=angles?e.steer:0;
        e.sweeping=false;
        openInspection(f,std::move(draft));
    },'J');
    if (angles) geometryDrawing(f,{51,169,506,439},model.wheels,e);
    else {
        suspensionTest(f,tune,{51,169,506,439},e);
        action(f,"hold-bench",{51,618,506,39},e.hold?"SPACE   RESUME KERB TEST":"SPACE   PAUSE KERB TEST",
               [&e]{e.hold=!e.hold;},VK_SPACE);
    }
    panel(f.b,{584,169,644,439},angles?"ANGLES IN DEGREES":"DAMPERS & RIDE HEIGHT");
    const auto edit=[&e,car,&f](std::string_view axis,std::string_view key,int value){
        if (e.draft[car].is_null()) e.draft[car]=defaults(stock(f,car),e.key);
        if (axis=="geometry" && !e.draft[car].contains(axis)) e.draft[car][axis]=encode(WheelGeometry{});
        e.draft[car][axis][key]=value;
        e.responseTime=0;
    };
    if (unlocked && angles) keyList(f,"setup-field",e.alignmentRow,5);
    else if (unlocked) {
        shortcut(f,"setup-up",VK_UP,[&e]{e.parameter=choice(e.parameter,-2,10);});
        shortcut(f,"setup-down",VK_DOWN,[&e]{e.parameter=choice(e.parameter,2,10);});
        shortcut(f,"setup-axle",VK_TAB,[&e]{e.parameter^=1;});
    }
    if (angles) {
        auto encoded=encode(values);
        for (int i=0;i<5;++i) {
            const auto option=geometry[i];
            const float y=217.f+55*i;
            f.select("angle"+std::to_string(i),{600,y,231,42},std::string(option.title),0,e.alignmentRow==i,[&e,i]{e.alignmentRow=i;});
            const bool focus=e.alignmentRow==i;
            spinner(f,{849,y,358,42},std::string(option.key),option,encoded[option.key].get<int>(),
                    [edit,key=option.key](int value){edit("geometry",key,value);},unlocked,focus?VK_LEFT:0,focus?VK_RIGHT:0);
        }
        for (int i=0;i<3;++i) {
            action(f,"alignment-preset"+std::to_string(i),Box{600,502,612,38}.column(i,3),
                   std::array{"1   ENDURANCE","2   BALANCED","3   ATTACK"}[i],[&e,&f,car,i]{
                constexpr std::array profiles{WheelGeometry{-100,-80,450,0,5},WheelGeometry{-200,-130,600,-10,15},
                                              WheelGeometry{-300,-180,800,-25,20}};
                if (e.draft[car].is_null()) e.draft[car]=defaults(stock(f,car),e.key);
                e.draft[car]["geometry"]=encode(profiles[i]);
            },'1'+i,unlocked);
        }
    } else {
        label(f.b,863,212,"FRONT");
        label(f.b,1081,212,"REAR");
        for (int i=0;i<5;++i) {
            auto option=suspension[i];
            if (option.key=="height" && model.floor.year==1981) option.low=60;
            const float y=231.f+49*i;
            label(f.b,599,y+12,option.title,172);
            for (int axle=0;axle<2;++axle) {
                const Box box{774.f+221*axle,y,211,36};
                const std::string_view key=axle?"rear":"front";
                const bool focus=e.parameter==2*i+axle;
                if (focus) f.b.rect(box,tint);
                spinner(f,box,std::string(key)+std::string(option.key),option,encode(axle?tune.rear:tune.front)[option.key].get<int>(),
                    [edit,key,parameter=option.key,&e,i,axle](int v){e.parameter=2*i+axle;edit(key,parameter,v);},
                    unlocked,focus?VK_LEFT:0,focus?VK_RIGHT:0);
            }
        }
        for (int i=0;i<3;++i) {
            action(f,"spring-preset"+std::to_string(i),Box{600,502,612,38}.column(i,3),
                    std::array{"1   SOFT","2   BALANCED","3   FIRM"}[i],[&e,&f,car,i,values,tune]{
                auto result=stock(f,car).wheels.suspension;
                const int scale=i-1;
                for (auto axle:{&result.front,&result.rear}) {
                    axle->spring+=20*scale;axle->bump+=500*scale;axle->rebound+=600*scale;
                    axle->bar+=10*scale;axle->height=std::max(year(f)==1981?60:12,axle->height-6*scale);
                }
                if (tune.geometry) result.geometry=values;
                e.draft[car]=encode(result);
            },'1'+i,unlocked);
        }
    }
    note(f.b,angles?"Positive toe points in. Caster adds self-centring under steering load.":
         "Use softer spring and damper rates on bumpy circuits. Avoid running out of travel under aerodynamic load.",
         {598,554,601,45});
    controls(f,e,car,angles);
}
void rotor(Board& b,Point c,Colour paint) {
    b.ellipse(c,48,48,line);
    b.ellipse(c,45,45,paint);
    b.ellipse(c,31,31,dim);
    b.ellipse(c,24,24,dark);
    for (int i=0;i<24;++i) {
        const auto rad=i*std::numbers::pi/12;
        b.ellipse({c.x+float(std::cos(rad))*38,c.y+float(std::sin(rad))*38},2.2f,2.2f,dark);
    }
    b.rect({c.x-49,c.y-24,15,48},ink);
    b.border({c.x-49,c.y-24,15,48},white,1);
}
void brakeEditor(Front& f) {
    auto& e=f.state<SetupDesk>("works brakes");
    initialize(f,e,"brake_setup");
    const int car=visit(f).car;
    auto model=stock(f,car);
    if (!e.draft[car].is_null()) factory::detail::applyGarage(model,Json::object({{"brake_setup",e.draft}}),size_t(car));
    const auto config=model.wheels.brakes;
    auto encoded=encode(config);
    base(f,"BRAKE SETUP","WORKSHOP");
    cars(f,{584,100,644,49});
    auto& exercise=f.state<BrakeBench>("works brake bench");
    if (exercise.adjustment!=encoded || exercise.material!=config.material) {
        exercise.adjustment=encoded;
        exercise.material=config.material;
        WheelSystem bench(model.wheels);
        WheelInput in;
        in.u=40;
        for (int i=0;i<4800;++i) {
            in.brake=i%1200<240?.82:0.;
            (void)bench.step(in);
            if (i%60==59) {
                exercise.front[i/60]=bench.state.brakes[0].temperature;
                exercise.rear[i/60]=bench.state.brakes[2].temperature;
            }
        }
    }
    const auto& front=exercise.front;
    const auto& rear=exercise.rear;
    f.b.panel({51,169,506,162},dark);
    label(f.b,65,182,"FOUR STOPS    /    144 KM/H",473,white);
    rotor(f.b,{122,253},0x83d8b0);rotor(f.b,{372,253},gold);
    f.b.label(184,222,"FRONT   "+percent(config.bias),12,white);
    f.b.label(184,255,fixed(*std::ranges::max_element(front),0)+" °C",21,white,Face::bold);
    f.b.label(431,222,"REAR   "+percent(100-config.bias),12,white);
    f.b.label(431,255,fixed(*std::ranges::max_element(rear),0)+" °C",21,white,Face::bold);
    const auto times=[]{
        std::array<double,80> result{};
        for (size_t i=0;i<result.size();++i) result[i]=.5*(i+1);
        return result;
    }();
    chart(f.b,{51,339,506,269},"BRAKE TEMPERATURE   /   °C AT SECONDS",front,rear,0,"FRONT","REAR",times);
    panel(f.b,{584,169,644,439},"HYDRAULIC BALANCE & COOLING");
    keyList(f,"brake-field",e.parameter,4);
    for (int i=0;i<4;++i) {
        const auto option=brake[i];
        const float y=222.f+66*i;
        f.select("brake-field"+std::to_string(i),{600,y,240,42},std::string(option.title),0,e.parameter==i,[&e,i]{e.parameter=i;});
        const bool focus=e.parameter==i;
        spinner(f,{861,y,348,42},std::string(option.key),option,encoded[option.key].get<int>(),
            [&e,car,encoded,option](int value) mutable {encoded[option.key]=value;e.draft[car]=encoded;},
            !locked(f),focus?VK_LEFT:0,focus?VK_RIGHT:0);
    }
    const auto metal=std::array{"CAST IRON","STEEL","CARBON"}[int(config.material)];
    for (int i=0;i<3;++i) {
        action(f,"brake-preset"+std::to_string(i),Box{600,494,612,38}.column(i,3),
               std::array{"1   WET","2   SPRINT","3   LONG RUN"}[i],[&e,car,i]{
            e.draft[car]=Json::object({{"bias",i==1?61:58},{"pressure",std::array{85,110,95}[i]},
                                      {"front",i==2?5:2},{"rear",i==2?4:2}});
        },'1'+i,!locked(f));
    }
    stat(f.b,600,546,"DISC MATERIAL",metal,193);
    note(f.b,"Open the ducts to cool the discs. Close them to warm up faster.",{805,548,396,49});
    controls(f,e,car,false);
}
GearSetup suggestedGears(Front& f,GearSetup gear) {
    const auto c=career(f);
    const auto* w=meeting(f);
    const auto route=!w && c?Circuit::load(resolveCircuit(f.root/"circuits",c->currentTrack(),f.home)):f.circuit;
    const drivers::Plan track(w?w->venue().course.nodes:route.nodes(),nullptr);
    if (track.limits.empty()) return gear;
    const auto mean=std::accumulate(track.limits.begin(),track.limits.end(),0.)/track.limits.size();
    const auto tight=std::clamp((42-mean)/22.,0.,1.);
    const auto top=std::max(40.,*std::ranges::max_element(track.limits)*(1.09-.07*tight));
    const auto stock=GearSetup::factory(gear.count);
    gear.finalDrive=int(std::nearbyint(386+62*tight));
    const auto topRatio=int(std::nearbyint(2*std::numbers::pi*wheelRadius*10500./60.*10000/(top*gear.finalDrive)));
    const int spread=std::clamp(topRatio-stock.ratios[gear.count-1],65-stock.ratios[gear.count-1],66);
    for (int i=0;i<gear.count;++i)
        gear.ratios[i]=stock.ratios[i]+int(std::nearbyint(double(spread*i)/(gear.count-1)));
    gear.power=tight>.5?35:45;
    gear.coast=15;
    gear.preload=40;
    return gear;
}
void gearEditor(Front& f) {
    auto& e=f.state<SetupDesk>("works gears");
    initialize(f,e,"gear_setup");
    const int car=visit(f).car;
    auto model=stock(f,car);
    if (!e.draft[car].is_null()) factory::detail::applyGarage(model,Json::object({{"gear_setup",e.draft}}),size_t(car));
    const auto gear=model.engine.gearbox.value_or(GearSetup{});
    const auto speeds=gear.speeds();
    const auto speedLimit=3.6*speeds[gear.count];
    const auto act=[&e,car](const GearSetup& changed){e.draft[car]=encode(changed);};
    const bool unlocked=!locked(f);
    base(f,"GEARBOX SETUP","WORKSHOP");
    cars(f,{584,100,644,49});
    panel(f.b,{51,169,506,439},"ROAD SPEED BY GEAR   /   REDLINE");
    for (int i=1;i<=gear.count;++i) {
        const float y=224.f+(i-1)*37;
        f.b.title(68,y,digits(i),17,ink,45);
        f.b.meter({119,y+3,291,11},(3.6*speeds[i])/speedLimit,teal,tint);
        f.b.label(529,y,fixed(3.6*speeds[i],0)+" km/h",12,ink,Face::mono,109,Align::right);
    }
    std::array<double,25> low{},high{};
    const auto curve=runDyno(model.spec,model.engine.tune);
    for (int i=0;i<int(low.size());++i) {
        low[i]=curve.points[i].newtonMetres*gear.ratios[0]*gear.finalDrive*.0001/wheelRadius;
        high[i]=curve.points[i].newtonMetres*gear.ratios[gear.count-1]*gear.finalDrive*.0001/wheelRadius;
    }
    chart(f.b,{64,449,480,146},"DRIVEN WHEEL FORCE   /   N",low,high,0,"FIRST","TOP GEAR");
    panel(f.b,{584,169,644,439},"RATIOS & DIFFERENTIAL");
    const int maximum=model.spec.year<1977?5:6;
    const std::array<std::string_view,3> counts{"4 SPEED","5 SPEED","6 SPEED"};
    if (unlocked) {
        shortcut(f,"cycle-gears",'G',[gear,maximum,act] {
            auto value=gear;
            auto stock=GearSetup::factory(gear.count>=maximum?4:gear.count+1);
            value.count=stock.count;value.ratios=stock.ratios;act(value);
        });
        shortcut(f,"shift-style",'D',[gear,act] {
            auto value=gear;value.mode=(value.mode+1)%3;act(value);
        });
        for (int step:{-5,5}) shortcut(f,step>0?"raise-bite":"lower-bite",step>0?VK_OEM_PLUS:VK_OEM_MINUS,
            [gear,act,step] {auto value=gear;value.bite=std::clamp(value.bite+step,30,70);act(value);});
    }
    choices(f,{598,212,326,32},"gear-count",std::span(counts).first(size_t(maximum-3)),gear.count-4,
        [gear,act](int index){
            auto value=gear;auto stock=GearSetup::factory(index+4);
            value.count=stock.count;value.ratios=stock.ratios;act(value);
        },unlocked);
    if (model.spec.year>=1989)
        action(f,"paddle-type",{934,212,278,32},gear.paddles?"PADDLE SHIFT   P":"MANUAL LEVER   P",
               [gear,act]{auto value=gear;value.paddles=!value.paddles;act(value);},'P',unlocked);
    const int last=gear.count+5;
    if (e.parameter>=last) e.parameter=0;
    keyList(f,"gear-field",e.parameter,last);
    for (int i=0;i<gear.count;++i) {
        const Setting option{"ratio","RATIO","",
            i+1==gear.count?65:gear.ratios[i+1]+5,
            !i?550:gear.ratios[i-1]-5,1,.01};
        const float y=257.f+42*i;
        f.select("ratio-field"+std::to_string(i),{598,y,70,32},"GEAR "+std::to_string(i+1),0,e.parameter==i,[&e,i]{e.parameter=i;});
        const bool focus=e.parameter==i;
        spinner(f,{675,y,192,32},"ratio"+std::to_string(i),option,gear.ratios[i],
            [gear,act,i](int ratio){auto value=gear;value.ratios[i]=ratio;act(value);},unlocked,focus?VK_LEFT:0,focus?VK_RIGHT:0);
    }
    for (int i=0;i<5;++i) {
        const auto option=gearbox[i];
        const int position=gear.count+i;
        const float y=257.f+42*i;
        f.select("gear-field"+std::to_string(i),{882,y,114,32},std::string(option.title),0,e.parameter==position,[&e,position]{e.parameter=position;});
        const std::array values{gear.finalDrive,gear.power,gear.coast,gear.preload,gear.bite};
        const bool focus=e.parameter==position;
        spinner(f,{1002,y,211,32},std::string(option.key),option,values[i],[gear,act,i](int number){
            auto value=gear;
            const std::array members{&GearSetup::finalDrive,&GearSetup::power,&GearSetup::coast,&GearSetup::preload,&GearSetup::bite};
            value.*members[i]=number;act(value);
        },unlocked,focus?VK_LEFT:0,focus?VK_RIGHT:0);
    }
    const std::array<std::string_view,3> shift{"GENTLE","NORMAL","ATTACK"};
    choices(f,{599,528,613,38},"shift-mode",shift,gear.mode,[gear,act](int n){auto value=gear;value.mode=n;act(value);},unlocked);
    action(f,"circuit-gears",{599,574,613,27},"USE CIRCUIT PRESET   1",
        [&f,gear,act]{act(suggestedGears(f,gear));},'1',unlocked);
    controls(f,e,car,false);
}
void steeringBench(Front& f) {
    auto& x=exhibition(f);
    auto w=meeting(f);
    const int season=w?w->fitted().rules.year:1994;
    base(f,season>=1991?"POWER STEERING":"STEERING RACK","FRONT AXLE",season);
    const std::array<std::string_view,3> ratios{"QUICK 10:1","STANDARD 14:1","SLOW 18:1"};
    const std::array<std::string_view,3> assist{"MANUAL","LIGHT","FULL"};
    for (int i=0;i<2;++i) {
        const float left=51.f+594*i;
        const auto spec=w?factory::fit(w->fitted(),i).rack:x.racks[i];
        cardTitle(f.b,{left,102,582,533},std::to_string(season)+(w && w->qualified()?"    /    RATIO LOCKED":"    /    GARAGE"),"CAR "+carNumber(i));
        Steering rig(spec);
        SteeringInput input;
        input.speed=35;input.pressure=120;input.hydraulicTemperature=55;input.command=.65;
        std::array<double,120> travel{},effort{};
        for (int tick=0;tick<int(travel.size());++tick) {
            (void)rig.advance(input);
            travel[tick]=std::abs(rig.rim);
            effort[tick]=rig.effort;
        }
        const Point centre{left+118,275};
        f.b.ellipse(centre,76,76,teal);
        f.b.ellipse(centre,66,66,card);
        for (int k=0;k<3;++k) {
            const auto angle=(rig.rim*std::numbers::pi/180)+k*std::numbers::pi*2/3;
            f.b.rule(centre,{centre.x+float(std::cos(angle))*70,centre.y+float(std::sin(angle))*70},ink,5);
        }
        f.b.ellipse(centre,15,15,ink);
        stat(f.b,left+226,203,"RIM TRAVEL",fixed(rig.rim,1)+"°",149);
        stat(f.b,left+397,203,"EFFORT",fixed(rig.effort,1)+" Nm",149);
        stat(f.b,left+226,280,"ASSIST",percent(rig.assist*100),149);
        stat(f.b,left+397,280,"PRESSURE",fixed(rig.pressure,0)+" bar",149);
        chart(f.b,{left+17,366,548,153},"STEERING RESPONSE   /   120 HZ",travel,effort,0,"RIM °","EFFORT Nm");
        auto set=[&f,&x,w,i](int ratio,int mode) {
            if (w) {
                f.recording->act(journal::Command::steering,i,Json::array({ratio,mode}));
                f.commitEvent(false);
            } else {
                if (ratio>=0) x.racks[i].index=ratio;
                x.racks[i].mode=mode;
            }
        };
        choices(f,{left+17,530,548,42},"rack-ratio"+std::to_string(i),ratios,spec.index,
                [set,spec](int value){set(value,spec.mode);},!w || w->canEditSetup());
        if (season>=1991) choices(f,{left+17,580,548,42},"rack-assist"+std::to_string(i),assist,spec.mode,
                [set](int value){set(-1,value);},true);
        else label(f.b,left+22,594,"MANUAL STEERING   /   NO SERVO",544);
    }
    leave(f);
    if (w) {
        f.primary("steering-back",{900,684,326,52},"RETURN TO "+upper(readable(visit(f).origin)),
                  [&f]{f.go(visit(f).origin);});
        return;
    }
    f.primary("steering-race",{750,684,314,52},"1994 STEERING WEEKEND",[&f,&x]{
        x.year=1994;x.turbo=false;x.tunnels=false;x.aeroActive=false;
        f.issue("grand-prix");
    });
}
}

bool setupPage(Front& f) {
    if (f.page=="suspension" || f.page=="geometry") suspensionEditor(f,f.page=="geometry");
    else if (f.page=="brakes") brakeEditor(f);
    else if (f.page=="gears") gearEditor(f);
    else if (f.page=="steering") steeringBench(f);
    else return false;
    return true;
}
}
