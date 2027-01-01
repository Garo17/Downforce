#include "gl.hpp"
#include "works_ui_internal.hpp"
#include "inspection.hpp"

namespace df::ui::works {
namespace {
constexpr std::array<std::string_view,4> fittedNames{"WINGLESS","HIGH REAR WING","FRONT WINGLETS","LOW WINGS"};
constexpr std::array<std::string_view,3> heightNames{"LOW","STANDARD","HIGH"};
constexpr std::array speedStations{100,125,150,175,200,225,250,275,300};
constexpr std::array stationAxis{100.,125.,150.,175.,200.,225.,250.,275.,300.};
constexpr double sweepSeconds=4.5;
constexpr std::array resolution{25,10,5,2,1};
constexpr std::array<std::string_view,13> eraNotes{
    "The 1.5 L turbo debuts at Silverstone. Early hardware has substantial lag.",
    "Boost response improves as the first turbo packages develop.",
    "A turbo wins its first Grand Prix at Dijon.",
    "Long straights reward a sustained throttle and boost.",
    "The minimum ride height is 60 mm at rest.",
    "A second rival adds a turbo. Compare the inline four and V6.",
    "Flat bottoms replace underfloor tunnels. This is the final refuelling season until 1994.",
    "Refuelling ends. Each engine type starts with a 220 L limit.",
    "Boost climbs while the fuel allowance stays fixed.",
    "All cars run 1.5 L turbos. The fuel allowance falls to 195 L.",
    "Turbo manifold pressure is capped at 4 bar. The 3.5 L atmospheric alternative returns.",
    "The final turbos have 150 L and a 2.5 bar manifold pressure cap.",
    "Turbo engines are banned. The atmospheric grid includes a 3.5 L V10."
};
struct EraDesk {
    int y=1977,speed=180;
    bool turbo=true,tunnels=true,changed=false;
    std::array<int,2> ride{1,1};
};
struct AeroDesk {
    enum class View { bench, sweep, results, log };
    int car=0,phase=2,speed=4,circuit=0;
    bool draft=false,rig=false,drag=false;
    View view=View::bench;
    double starts=0;
    std::array<Wings,2> wing{Wings{2,2,2},Wings{2,0,0}};
    std::array<Wings,2> model{Wings{2,2,1},Wings{2,0,1}};
    std::string tunnelParent="wings";
    Json::Array demo;
    int run=-1;
    std::optional<factory::Trial> report;
};

Wings alternate(Wings wing) {
    if (wing.stage) wing.rear+=wing.rear>=2?-1:1;
    return wing;
}

void clearSpec(Exhibition& x,std::array<bool,2> resetRide={true,true}) {
    if (auto susp=x.setup.find("suspension");susp && susp->is_array())
        for (int i=0;i<2;++i) if (!susp->at(i).is_null()) {
            const auto floor=Floor{x.year,x.tunnels,x.tunnels?x.ride[i]:1};
            if (resetRide[i] && (floor.active || x.year==1981)) {
                const auto mm=floor.active?floor.height():60;
                susp->at(i)["front"]["height"]=mm;susp->at(i)["rear"]["height"]=mm;
            }
        }
    if (auto gears=x.setup.find("gear_setup");gears && gears->is_array())
        for (auto& gear:gears->as_array()) if (gear.is_object()) {
            if (x.year<1989) gear["paddles"]=false;
            if (x.year<1977 && gear["ratios"].size()>5)
                gear["ratios"]=Json::array({379,268,204,164,134});
        }
}
void activate(Exhibition& x,const EraDesk& e) {
    const bool changed=x.year!=e.y || x.tunnels!=e.tunnels;
    std::array<bool,2> reset{changed || e.ride[0]!=x.ride[0],changed || e.ride[1]!=x.ride[1]};
    x.eraYear=x.year=e.y;x.eraTurbo=x.turbo=e.turbo;
    x.tunnels=e.tunnels;x.ride=e.ride;x.aeroActive=false;
    clearSpec(x,reset);
}
void aeroActivate(Front& f,const AeroDesk& a) {
    auto& x=exhibition(f);
    x.year=a.phase==3?1969:1968;
    x.turbo=false;x.tunnels=false;
    x.wings=a.wing;x.aeroActive=true;
    clearSpec(x);
    if (a.circuit!=int(f.circuitIndex)) f.loadTrack(size_t(a.circuit));
}
void eraChange(EraDesk& e,int target) {
    const auto before=engineRules(e.y);
    const auto after=engineRules(target);
    e.turbo=after.turboMandatory || (after.turboAllowed && (e.turbo || !before.turboAllowed));
    if (target<1977 || target>1982) {e.tunnels=false;e.ride={1,1};}
    else if (e.y<1977 || e.y>1982) e.tunnels=true;
    e.y=target;e.changed=true;
}
void floorDiagram(Board& b,Box box,const Floor& floor,int speed) {
    const auto read=floor.sample(speed/3.6);
    b.panel(box,dark);
    b.lattice(box.inset(1),20,tint,.12f);
    label(b,box.x+14,box.y+15,"SIDE SECTION    /    MOVING BELT",box.w-28,white);
    const float groundY=box.bottom()-84;
    const float lift=floor.active ? float(read.gap)*.75f : 39.f;
    const float x=box.x+45,y=groundY-lift-25,w=box.w-90;
    b.rect({box.x+12,groundY,box.w-24,2},line);
    b.polygon({{x,y-6},{x+w*.21f,y-13},{x+w*.34f,y-33},{x+w*.64f,y-33},
               {x+w*.82f,y-23},{x+w,y-34},{x+w,y-8},{x+w*.72f,y+9},
               {x+w*.45f,y+19},{x+w*.23f,y+8},{x,y+4}},teal);
    b.rule({x,y+7},{x+w*.23f,y+8},white,1);
    b.rule({x+w*.23f,y+8},{x+w*.45f,y+19},white,1);
    b.rule({x+w*.45f,y+19},{x+w*.72f,y+9},white,1);
    b.rule({x+w*.72f,y+9},{x+w,y-8},white,1);
    for (float position:{.19f,.81f}) {
        const Point centre{x+w*position,groundY-27};
        b.ellipse(centre,27,27,black);b.ellipse(centre,17,17,line);b.ellipse(centre,10,10,dim);
    }
    for (int j=0;j<4;++j) {
        const float start=box.x+27,end=box.right()-28;
        const float level=groundY+11+j*9;
        b.rule({start,level},{end,level},0x83d8b0,1,.6f);
        b.triangle({end,level},{end-9,level-3},{end-9,level+3},0x83d8b0,.6f);
    }
    if (floor.active) {
        const float at=x+w*.52f;
        b.rule({at,y-129},{at,y-51},gold,6);
        b.triangle({at,y-42},{at-13,y-58},{at+13,y-58},gold);
        b.label(at,y-149,fixed(read.load,0)+" N",17,gold,Face::bold,141,Align::centre);
    }
}
void engineDiagram(Board& b,Box box,const VehicleSetup& car) {
    b.panel(box,dark);
    b.lattice(box.inset(1),23,tint,.12f);
    label(b,box.x+14,box.y+15,"POWER UNIT    /    SECTION",box.w-28,white);
    const Point hub{box.cx()-18,box.cy()+20};
    if (car.spec.turbo) {
        for (int j=0;j<5;++j) b.ellipse(hub,112.f-j*11,112.f-j*11,j%2?dark:teal);
        b.rule({hub.x+80,hub.y-75},{box.right()-32,box.y+58},0x70a49c,22);
        for (int i=0;i<12;++i) {
            const auto angle=i*std::numbers::pi/6;
            const auto outer=angle+.4;
            b.rule({hub.x+float(std::cos(angle))*23,hub.y+float(std::sin(angle))*23},
                   {hub.x+float(std::cos(outer))*67,hub.y+float(std::sin(outer))*67},white,3);
        }
        b.ellipse(hub,18,18,line);
    } else {
        const int cylinders=std::min(8,car.spec.engine.cylinders/2);
        for (int i=0;i<cylinders;++i) for (float side:{-1.f,1.f}) {
            float x=box.cx()+(i-(cylinders-1)*.5f)*48;
            b.rule({x-10*side,hub.y+10*side},{x+28*side,hub.y+88*side},teal,17);
            b.ellipse({x+28*side,hub.y+88*side},15,12,line);
            b.ellipse({x+28*side,hub.y+88*side},10,7,dark);
        }
        b.rule({hub.x-190,hub.y},{hub.x+218,hub.y},white,3);
    }
    label(b,box.x+15,box.bottom()-22,upper(car.spec.engine.name),box.w-30,white);
}

void eraPage(Front& f) {
    auto& e=f.state<EraDesk>("works era");
    auto c=career(f);
    auto& x=exhibition(f);
    const auto& v=visit(f);
    if (v.last.empty()) {
        e=EraDesk{};
        if (c) {
            e.y=c->rules().year;
            e.turbo=c->document().value("turbo",false);
            const auto& floor=child(c->document(),"ground");
            e.tunnels=floor.value("tunnels",false);
            if (e.tunnels) for (int i=0;i<2;++i) e.ride[i]=floor["ride"][i].get<int>();
        } else {
            e.y=x.eraYear;e.turbo=x.eraTurbo;
            e.tunnels=x.year==e.y?x.tunnels:e.y>=1977&&e.y<=1982;e.ride=x.ride;
        }
    }
    const bool floorPage=f.page=="ground";
    const auto law=engineRules(e.y);
    const auto formula=career::periodRules(e.y);
    auto car=VehicleSetup::grandPrix(e.y,0,e.turbo,e.tunnels);
    base(f,floorPage?"GROUND EFFECT":"TURBO ERA","TECHNICAL REGULATIONS",e.y);
    section(f,"era",{713,29,84,38},"POWER Y",'Y');
    section(f,"ground",{803,29,93,38},"FLOOR F",'F');
    const std::array<std::string_view,3> names{"suspension","brakes","gears"};
    for (int i=0;i<3;++i) {
        const std::string target(names[i]);
        action(f,"era-"+target,{497.f+72*i,29,66,38},std::array{"RIDE S","F2","F3"}[i],[&f,&x,&e,target,c]{
            if (!c) activate(x,e);
            worksEnter(f,target);
        },std::array<int,3>{'S',VK_F2,VK_F3}[i],!locked(f));
    }
    if (!c) {
        for (int i=0;i<13;++i)
            f.select("year-"+std::to_string(1977+i),Box{51,100,1176,44}.column(i,13,6),
                 std::to_string(1977+i),0,e.y==1977+i,[&e,i]{eraChange(e,1977+i);});
        shortcut(f,"year-prev",VK_LEFT,[&e]{eraChange(e,1977+choice(e.y-1977,-1,13));});
        shortcut(f,"year-next",VK_RIGHT,[&e]{eraChange(e,1977+choice(e.y-1977,1,13));});
    }
    const Box left{51,161,637,471},right{709,161,518,471};
    if (!floorPage) {
        engineDiagram(f.b,left,car);
        cardTitle(f.b,right,"ENGINE FORMULA",law.turboMandatory?"TURBOS ONLY":law.turboAllowed?"TURBO & ATMOSPHERIC":"ATMOSPHERIC");
        stat(f.b,727,256,"DISPLACEMENT",fixed(e.turbo?1.5:law.naturalLitres)+" L");
        const int fuel=law.tank(e.turbo);
        stat(f.b,894,256,"FUEL",fuel?std::to_string(fuel)+" L":"NO CAP");
        stat(f.b,1054,256,"REFUELLING",law.refuelling?"PERMITTED":"CLOSED");
        stat(f.b,727,328,"MANIFOLD LIMIT",law.boostCap?fixed(*law.boostCap+1)+" bar abs":"UNRESTRICTED",219);
        stat(f.b,1001,328,"GRID POWER",fixed(car.spec.peakHorsepower(),0)+" hp");
        const auto& supplier=c?row(child(c->document(),"suppliers"),0):empty;
        const auto& lab=c?child(c->document(),"engine_lab"):empty;
        const bool fixedInduction=!supplier.is_null() || lab.contains("build") || !child(lab,"proofs").empty();
        action(f,"induction",{727,401,232,44},"1.5 L TURBO    T",[&e]{e.turbo=true;e.changed=true;},'T',
               !locked(f) && !fixedInduction && law.turboAllowed && !e.turbo);
        action(f,"atmospheric",{975,401,234,44},fixedInduction?"CONTRACTED INDUCTION":"ATMOSPHERIC    N",[&e]{e.turbo=false;e.changed=true;},'N',
               !locked(f) && !fixedInduction && !law.turboMandatory && e.turbo);
        if (e.y>=1977 && e.y<=1989) note(f.b,eraNotes[e.y-1977],{728,474,467,90});
    } else {
        const int seat=visit(f).car;
        car.floor.ride=e.tunnels?e.ride[seat]:1;
        floorDiagram(f.b,left,car.floor,e.speed);
        cardTitle(f.b,right,"UNDERFLOOR & CLEARANCE",e.tunnels?"VENTURI TUNNELS":"FLAT FLOOR");
        cars(f,{729,246,478,38});
        const auto load=car.floor.sample(e.speed/3.6);
        stat(f.b,729,299,"STATIC HEIGHT",e.tunnels?std::to_string(car.floor.height())+" mm":
             formula.minimumRideMm?std::to_string(formula.minimumRideMm)+" mm minimum":"STANDARD",154);
        stat(f.b,901,299,"DYNAMIC GAP",fixed(load.gap)+" mm");
        stat(f.b,1058,299,"SKIRT",car.floor.skirt(),149);
        stat(f.b,729,357,"DOWNFORCE",fixed(load.load,0)+" N");
        stat(f.b,902,357,"DRAG",fixed(load.drag,0)+" N");
        stat(f.b,1058,357,"SEAL",percent(100*load.seal));
        f.arrows("floor-speed",{730,415,476,37},std::to_string(e.speed)+" km/h",
            [&e]{e.speed=std::max(20,e.speed-20);},[&e]{e.speed=std::min(340,e.speed+20);},VK_OEM_MINUS,VK_OEM_PLUS);
        action(f,"floor-venturi",{730,467,232,39},"VENTURI   V",[&e]{e.tunnels=true;e.changed=true;},'V',
               formula.tunnelsAllowed && !e.tunnels && !locked(f));
        action(f,"floor-flat",{975,467,232,39},"PLAIN FLOOR   B",[&e]{e.tunnels=false;e.ride={1,1};e.changed=true;},'B',
               e.tunnels && !locked(f));
        if (e.tunnels) for (int j=0;j<3;++j) f.select("floor-ride"+std::to_string(j),Box{730,524,478,39}.column(j,3),
            std::string(heightNames[j]),0,e.ride[seat]==j,[&e,j,seat,&f]{if (!locked(f)) {e.ride[seat]=j;e.changed=true;}});
        else note(f.b,e.y>=1983?"Regulations require a flat floor from 1983.":"Venturi floors appear in 1977.",
                        {731,534,467,57});
    }
    leave(f);
    action(f,"inspect-floor",{229,688,240,43},"3D INSPECTION    J",[&f,&e,&x,c] {
        auto draft=inspectPair(f,c!=nullptr);
        draft.year=e.y;draft.speed=e.speed;
        auto staged=x;
        if (!c) activate(staged,e);
        for(int i=0;i<2;++i) {
            auto& unit=draft.cars[i];
            if (!c) {
                unit=VehicleSetup::grandPrix(e.y,0,e.turbo,e.tunnels);
                unit.spec.carNumber=7+i;
            }
            if (e.y>=1977 && (!c || unit.wing.stage==0)) unit.wing={3,2,2};
            unit.floor={e.y,e.tunnels,e.ride[i]};
            if (unit.floor.active && (!c || !draft.suspended[i]))
                unit.wheels.suspension.front.height=unit.wheels.suspension.rear.height=unit.floor.height();
            if (!c) factory::detail::applyGarage(unit,staged.setup,i);
        }
        openInspection(f,std::move(draft));
    },'J');
    if (!c) {
        action(f,"era-season",{480,688,246,43},"CHAMPIONSHIP   C",[&f,&e,&x]{
            auto staged=x;
            activate(staged,e);
            f.openChampionship({e.y,e.turbo,e.tunnels,e.ride,std::move(staged.setup)});
        },'C');
        action(f,"era-quick",{737,688,156,43},"DRY RACE   3",[&f,&e,&x]{activate(x,e);f.issue("dry");},'3');
        f.primary("era-weekend",{905,684,322,51},"RACE WEEKEND",[&f,&e,&x]{activate(x,e);f.issue("grand-prix");});
    } else if (e.changed && !locked(f)) f.primary("fit-formula",{729,682,309,52},"FIT BOTH CARS",[&f,&e]{
        f.edit([&e](Book& book){
            if (book.document().value("turbo",false)!=e.turbo) book.setTurbo(e.turbo);
            if (e.y>=1977 && e.y<=1983) book.setGround(e.tunnels,e.ride);
        },"Both cars entered with the selected specification.");
        f.go(visit(f).origin);
    });
}

void wingsOptions(Front& f,Box box,Wings wing,std::string id,std::function<void(Wings)> change,bool editing) {
    constexpr std::array<std::string_view,4> trim{"OFF","LOW","MEDIUM","HIGH"};
    for (int i=0;i<2;++i) {
        const bool front=i==0;
        label(f.b,box.x,box.y+64*i,front?"FRONT WING":"REAR WING",box.w);
        for (int j=0;j<4;++j) {
            auto bounds=Box{box.x,box.y+18+64*i,box.w,35}.column(j,4,5);
            const auto key=id+std::to_string(i)+std::to_string(j);
            const auto selected=j==(front?wing.front:wing.rear);
            if (editing && (front?wing.stage>=2:wing.stage>0))
                f.select(key,bounds,std::string(trim[j]),0,selected,[wing,front,j,change]{
                    auto result=wing;
                    (front?result.front:result.rear)=j;
                    change(result);
                });
            else f.button({key,std::string(trim[j]),0,selected?Style::selected:Style::inactive},bounds);
        }
    }
}
std::optional<Floor> floorAt(Front& f,int seat) {
    if (auto c=career(f)) {
        const auto& floor=child(c->document(),"ground");
        if (floor.value("tunnels",false)) return Floor{c->rules().year,true,floor["ride"][seat].get<int>()};
    }
    return {};
}
std::string targetTrack(Front& f,const AeroDesk& a) {
    if (auto c=career(f)) return c->calendar().at(size_t(a.circuit));
    return f.circuits.at(size_t(a.circuit)).stem().string();
}
int circuits(Front& f) {
    auto c=career(f);
    return c?int(c->calendar().size()):int(f.circuits.size());
}
void openAero(Front& f,AeroDesk& a) {
    const auto& v=visit(f);
    if (!v.last.empty()) return;
    a.report.reset();
    a.draft=false;
    a.drag=false;
    a.view=AeroDesk::View::bench;
    a.tunnelParent=f.page=="tunnel"?v.origin:"wings";
    a.car=v.car;
    if (auto c=career(f)) {
        for (int i=0;i<2;++i) a.wing[i]=factory::detail::readWing(c->document()["aero"]["wings"][i]);
        a.circuit=std::max(0,std::min(c->rounds(),circuits(f)-1));
    } else {
        auto& x=exhibition(f);
        if (x.aeroActive) a.wing=x.wings;
        else a.wing={Wings{2,2,2},Wings{2,0,0}};
        a.phase=a.wing[0].stage;
        a.circuit=int(f.circuitIndex);
    }
    for (int i=0;i<2;++i) a.model[i]=alternate(a.wing[i]);
}
void validateDemo(Front& f,AeroDesk& a,Wings reference,Wings candidate,int seat,int index) {
    career::SessionSpec spec;
    spec.year=a.phase==3?1969:1968;spec.rules=career::periodRules(spec.year);
    spec.track=targetTrack(f,a);
    spec.path=f.circuits.at(size_t(a.circuit));
    spec.seed=1968;
    auto base=VehicleSetup::grandPrix(spec.year,0,false,false);
    base.wing=reference;
    auto alternative=base;alternative.wing=candidate;
    const auto assets=f.root, home=f.home;
    const auto model=f.ground.drivers();
    f.run("A/B track validation",[&f,&a,assets,home,model,spec,seat,base,alternative,index](std::stop_token stop)->Action {
        factory::Trial report;
        try {report=factory::trackTrials(assets,home,model,stop)(spec,size_t(seat),base,alternative);}
        catch (...) {if (stop.stop_requested()) return {};throw;}
        if (stop.stop_requested()) return {};
        return [&a,&f,report,index]{
            a.report=report;
            if (index>=0) a.demo.at(size_t(index))["laps"]=Json::array({report.reference.seconds,report.candidate.seconds});
            f.notify("Flying laps complete.");
        };
    });
}
void wingsPage(Front& f,AeroDesk& a) {
    auto c=career(f);
    const int seat=visit(f).car;
    const auto wing=a.wing[seat];
    const int showYear=c?c->year():a.phase==3?1969:1968;
    base(f,"WING DEVELOPMENT","AERODYNAMICS",showYear);
    action(f,"inspect-wings",{755,30,129,38},"VIEW    J",[&f,&a,c,showYear,seat] {
        auto draft=inspectPair(f,c!=nullptr);
        draft.year=showYear;draft.speed=speedStations[a.speed];draft.selection=seat;
        for (int i=0;i<2;++i) draft.cars[i].wing=a.wing[i];
        openInspection(f,std::move(draft));
    },'J');
    action(f,"open-wind-tunnel",{532,30,214,38},"WIND TUNNEL   N",[&f,&a]{
        a.view=AeroDesk::View::bench;a.report.reset();a.tunnelParent="wings";
        for (int i=0;i<2;++i) a.model[i]=alternate(a.wing[i]);
        worksEnter(f,"tunnel");
    },'N',wing.stage>0);
    cars(f,{782,100,446,45},'1');
    const Box left{51,158,706,392},right{778,158,450,450};
    f.b.panel(left,dark);f.b.lattice(left.inset(1),23,tint,.13f);
    label(f.b,68,174,"CAR "+carNumber(seat)+"    /    "+std::string(fittedNames[wing.stage]),650,white);
    Plate plate{7+seat,mix(teal,line,.2f),wing.front>0,wing.rear>0};
    plate.yaw=0;
    carPlan(f.b,{403,373},132,plate);
    const auto loads=factory::measure(wing,speedStations[a.speed],floorAt(f,seat));
    cardTitle(f.b,right,"AERODYNAMIC BALANCE",fittedNames[wing.stage]);
    stat(f.b,796,253,"FRONT",std::to_string(loads.front)+" N",114);
    stat(f.b,926,253,"REAR",std::to_string(loads.rear)+" N",114);
    stat(f.b,1055,253,"DRAG",std::to_string(loads.drag)+" N",149);
    f.arrows("wing-speed",{797,308,413,37},std::to_string(speedStations[a.speed])+" km/h",
        [&a]{a.speed=choice(a.speed,-1,int(speedStations.size()));},
        [&a]{a.speed=choice(a.speed,1,int(speedStations.size()));});
    if (wing.stage) {
        wingsOptions(f,{797,364,413,124},wing,"wing", [&a,seat](Wings update){a.wing[seat]=update;a.draft=true;},!locked(f));
        action(f,"copy-wing",{797,505,413,38},"COPY TO CAR "+carNumber(1-seat)+"   C",
               [&a,seat]{a.wing[1-seat]=a.wing[seat];a.draft=true;},'C',!locked(f));
    } else note(f.b,showYear<1968?"Wing development opens in the winter of 1968.":"Commission a wing package before trimming it.",
                {796,377,402,75});
    if (!c) {
        for (int i=0;i<3;++i) f.select("wing-stage"+std::to_string(i),Box{51,100,706,45}.column(i,3),
            std::string(fittedNames[i+1]),0,i+1==a.phase,[&a,i]{
                a.phase=i+1;a.wing={Wings{i+1,i?2:0,2},Wings{i+1,0,0}};
                a.model=a.wing;
                for (auto& wing:a.model) wing.rear=1;
                a.report.reset();a.draft=true;
            });
    } else {
        const auto pending=std::max(factory::readyRound(*c,"aero"),factory::readyRound(*c,"aero-rig"));
        const std::array<std::string_view,2> builds{"WORKSHOP","RIG DEVELOPMENT"};
        for (int i=0;i<2;++i) f.select("wing-method"+std::to_string(i),Box{51,100,410,45}.column(i,2),
            std::string(builds[i]),0,int(a.rig)==i,[&a,i]{a.rig=i!=0;});
        const auto target= c->rules().lowWingMounts?3:std::min(2,wing.stage+1);
        const int price=(target==wing.stage?32:std::array{0,42,34,56}[target])+(a.rig?24:0);
        action(f,"commission-wings",{471,100,286,45},pending?"READY R"+digits(pending):"COMMISSION   "+money(price),
            [&f,&a,price]{
                const bool rig=a.rig;
                f.confirm("Commission both cars' new aero package for "+money(price)+"?","COMMISSION",[&f,&a,rig]{
                    f.edit([rig](Book& book){factory::commissionWings(book,rig);},"Aero order entered.");
                    for (int i=0;i<2;++i) {
                        a.wing[i]=factory::detail::readWing(f.book->document()["aero"]["wings"][i]);
                        a.model[i]=alternate(a.wing[i]);
                    }
                });
            },'R',showYear>=1968 && !pending && !locked(f));
    }
    f.arrows("aero-course",{51,572,706,37},readable(targetTrack(f,a)),
        [&f,&a]{a.circuit=choice(a.circuit,-1,circuits(f));},[&f,&a]{a.circuit=choice(a.circuit,1,circuits(f));},VK_LEFT,VK_RIGHT);
    if (a.report) {
        const auto time="REFERENCE   "+clockText(a.report->reference.seconds)+"    CANDIDATE   "+clockText(a.report->candidate.seconds);
        note(f.b,time);
    } else note(f.b,"Balance is calculated from the selected wing trim at the indicated airspeed.");
    leave(f);
    if (c) {
        if (wing.stage && a.draft && !locked(f))
            f.primary("apply-wings",{722,682,312,52},"APPLY BOTH CARS",[&f,&a]{
                f.edit([&a](Book& book){
                    for (int i=0;i<2;++i) factory::trimWings(book,size_t(i),a.wing[i].front,a.wing[i].rear);
                },"Both cars' wing trims saved.");
                f.go(visit(f).origin);
            });
    } else {
        action(f,"wing-laps",{228,688,184,43},"TRACK TEST T",[&f,&a,seat,wing]{
            validateDemo(f,a,Wings{wing.stage,0,0,wing.quality},wing,seat,-1);
        },'T');
        action(f,"wing-dry",{423,688,179,43},"DRY RACE   3",[&f,&a]{aeroActivate(f,a);f.issue("dry");},'3');
        f.primary("wing-weekend",{719,682,300,51},"RACE WEEKEND",[&f,&a]{aeroActivate(f,a);f.issue("grand-prix");});
    }
}
void tunnelPage(Front& f,AeroDesk& a) {
    using View=AeroDesk::View;
    auto c=career(f);
    const int seat=visit(f).car;
    const auto& log=c?c->document()["tunnel"].as_array():a.demo;
    if (a.run>=int(log.size())) a.run=int(log.size())-1;
    base(f,"WIND TUNNEL","AERODYNAMICS",c?c->year():a.phase==3?1969:1968);
    leave(f,a.tunnelParent);
    a.car=seat;
    if (c) f.b.label(1225,112,std::to_string(factory::tunnelSlots(*c))+" TUNNEL SLOTS LEFT",12,teal,Face::mono,300,Align::right);
    action(f,"tunnel-bench",{51,100,148,41},"BENCH",[&a]{a.view=View::bench;a.report.reset();},'B');
    action(f,"tunnel-log",{205,100,148,41},"RUN LOG   L",[&a,&log]{a.view=View::log;a.run=int(log.size())-1;a.report.reset();},'L');
    if (a.view==View::log) {
        panel(f.b,{51,159,1177,469},"RUN REGISTER     /     CHOOSE A COMPARISON");
        const int newest=int(log.size())-1;
        const int first=a.run<0?newest:std::min(newest,a.run+7);
        for (int i=first;i>=0 && i>first-10;--i) {
            const auto& saved=log[size_t(i)];
            f.select("tunnel-log"+std::to_string(i),{68,201.f+38*(first-i),1143,34},
                   saved["year"].dump()+"    R"+digits(saved["round_no"].get<int>())+"    CAR "+
                   carNumber(saved["car"].get<int>())+"    "+upper(readable(saved["track"].as_string()))+
                   (saved["laps"].is_null()?"":"    VALIDATED"),0,a.run==i,[&a,i]{a.run=i;a.view=View::results;});
        }
        if (!log.empty()) {
            keyList(f,"log-run",a.run,int(log.size()));
            f.primary("tunnel-read",{823,683,209,52},"OPEN RUN",[&a]{a.view=View::results;});
        } else note(f.b,"No recorded sweeps.",{69,208,700,30});
        return;
    }
    if (a.view==View::results && a.run>=0) {
        const auto record=log.at(size_t(a.run));
        const auto reference=factory::detail::readWing(record["reference"]);
        const auto candidate=factory::detail::readWing(record["candidate"]);
        const auto floor=record["ride"].is_null()?std::nullopt:
            std::optional(Floor{std::min(1999,record["year"].get<int>()),true,record["ride"].get<int>()});
        const auto res=c?resolution.at(record["level"].get<size_t>()):1;
        std::array<double,speedStations.size()> baseline{},altered{};
        for (int i=0;i<int(speedStations.size());++i) {
            const auto before=factory::measure(reference,speedStations[i],floor,res);
            const auto after=factory::measure(candidate,speedStations[i],floor,res);
            baseline[i]=a.drag?before.drag:before.load();altered[i]=a.drag?after.drag:after.load();
        }
        chart(f.b,{51,158,706,320},a.drag?"DRAG FORCE   /   N AT KM/H":"DOWNFORCE   /   N AT KM/H",baseline,altered,0,
              "MODEL A","MODEL B",stationAxis);
        const int car=record["car"].get<int>();
        f.b.panel({777,158,450,333},dark);
        f.b.rect({796,172,412,36},card);
        const int speed=speedStations[a.speed];
        f.arrows("tunnel-read-speed",{796,172,412,36},std::to_string(speed)+" km/h",
            [&a]{a.speed=choice(a.speed,-1,int(speedStations.size()));},
            [&a]{a.speed=choice(a.speed,1,int(speedStations.size()));},VK_LEFT,VK_RIGHT);
        label(f.b,796,222,"BALANCE",180,white);
        f.b.label(1007,222,"A",11,white,Face::mono,86,Align::right);
        f.b.label(1097,222,"B",11,white,Face::mono,86,Align::right);
        f.b.label(1209,222,"CHANGE",11,white,Face::mono,109,Align::right);
        const auto before=factory::measure(reference,speed,floor,res),after=factory::measure(candidate,speed,floor,res);
        struct Readout {std::string_view name;std::optional<double> prior,next;int precision=0;};
        const std::array balance{Readout{"Front N",before.front,after.front},Readout{"Rear N",before.rear,after.rear},
            Readout{"Load N",before.load(),after.load()},Readout{"Drag N",before.drag,after.drag},
            Readout{"Front %",before.bias(),after.bias(),1},Readout{"Load / drag",before.efficiency(),after.efficiency(),2}};
        for (int i=0;i<int(balance.size());++i) {
            const auto& item=balance[i];
            const float y=250.f+i*33;
            f.b.label(796,y,item.name,13,white,Face::bold,135);
            f.b.label(1007,y,item.prior?fixed(*item.prior,item.precision):"—",12,0x83d8b0,Face::mono,92,Align::right);
            f.b.label(1097,y,item.next?fixed(*item.next,item.precision):"—",12,gold,Face::mono,92,Align::right);
            f.b.label(1209,y,item.prior&&item.next?signedValue(*item.next-*item.prior,item.precision):"—",
                      12,white,Face::mono,110,Align::right);
            f.b.rect({796,y+22,412,1},line,.55f);
        }
        stat(f.b,271,488,"MODEL A","F"+std::to_string(reference.front)+" / R"+std::to_string(reference.rear),146);
        stat(f.b,439,488,"MODEL B","F"+std::to_string(candidate.front)+" / R"+std::to_string(candidate.rear),146);
        stat(f.b,595,488,"RESOLUTION",std::to_string(res)+" N",149);
        action(f,"tunnel-plot",{51,488,199,37},a.drag?"PLOT LOAD":"PLOT DRAG",[&a]{a.drag=!a.drag;});
        if (a.report) trialReport(f.b,{51,530,706,131},*a.report);
        else if (!record["laps"].is_null()) {
            stat(f.b,53,554,"REFERENCE LAP",clockText(record["laps"][0].as_number()));
            stat(f.b,243,554,"CANDIDATE LAP",clockText(record["laps"][1].as_number()));
        }
        const bool sameCar=(!c || (record["year"].get<int>()==c->year() && record["round_no"].get<int>()==c->rounds()+1))
            && a.wing[car].stage==candidate.stage && a.wing[car].quality==candidate.quality;
        action(f,"tunnel-validate",{778,503,450,43},"TRACK VALIDATION    T",[&f,&a,c,car,record,reference,candidate]{
            if (c) trial(f,"Wind tunnel track validation",[run=a.run](Book& book,const factory::Stopwatch& drive){
                return factory::testTunnel(book,size_t(run),drive);
            },[&a](factory::Trial report){a.report=report;});
            else {
                auto selected=std::ranges::find_if(f.circuits,[&](const fs::path& path){return path.stem().string()==record["track"].as_string();});
                if (selected!=f.circuits.end()) a.circuit=int(selected-f.circuits.begin());
                validateDemo(f,a,reference,candidate,car,a.run);
            }
        },'T',sameCar && record["laps"].is_null() && !locked(f));
        if (sameCar && !locked(f)) f.primary("tunnel-use",{828,684,231,50},"USE MODEL B",[&f,&a,car,candidate]{
            a.wing[car]=candidate;visit(f).car=car;a.draft=true;f.go("wings");
        });
        return;
    }
    if (!a.wing[seat].stage) {
        note(f.b,"A released wing package is required before the tunnel can run.",{51,173,700,54});
        return;
    }
    const bool sweeping=a.view==View::sweep;
    auto finish=[&f,&a,c,seat] {
        const auto baseline=a.wing[seat],candidate=a.model[seat];
        if (c) {
            std::size_t index=0;
            f.edit([&](Book& book){
                index=factory::recordTunnel(book,seat,targetTrack(f,a),baseline.front,baseline.rear,candidate.front,candidate.rear);
            },"Sweep entered in the tunnel log.");
            a.run=int(index);
        } else {
            const auto run=Json::object({{"year",a.phase==3?1969:1968},{"round_no",1},{"track",targetTrack(f,a)},{"car",seat},
                {"reference",factory::detail::wingJson(baseline)},{"candidate",factory::detail::wingJson(candidate)},
                {"level",0},{"ride",nullptr},{"laps",nullptr}});
            if (a.demo.size()==24) a.demo.erase(a.demo.begin());
            a.demo.push_back(run);a.run=int(a.demo.size())-1;
        }
        a.view=View::results;a.report.reset();
    };
    const int station=sweeping?std::min(int(speedStations.size())-1,
        int((f.seconds-a.starts)*speedStations.size()/sweepSeconds)):a.speed;
    const int speed=speedStations[station];
    if (!sweeping) cars(f,{374,100,383,41},'1');
    f.b.panel({51,159,706,437},dark);f.b.lattice({52,160,704,435},19,tint,.13f);
    label(f.b,67,176,sweeping?"LIVE SPEED SWEEP":"MODEL ROOM",660,white);
    for (int i=0;i<2;++i) {
        auto wing=i?a.model[seat]:a.wing[seat];
        const float y=315.f+175*i;
        Plate plate{7+seat,i?gold:teal,wing.front>0,wing.rear>0};
        plate.yaw=0;
        carPlan(f.b,{417,y},84,plate);
        const auto balance=factory::measure(wing,speed,floorAt(f,seat),c?resolution.at(c->document()["factory"]["levels"][4].get<size_t>()):1);
        label(f.b,68,y-55,i?"MODEL B":"MODEL A",244,i?gold:white);
        f.b.label(68,y-27,std::to_string(balance.load())+" N",17,white,Face::bold,142);
        for (int j=0;j<5;++j) f.b.rule({543,y-31.f+15*j},{726,y-31.f+15*j},0x83d8b0,1,.7f);
    }
    cardTitle(f.b,{777,159,450,437},"AIRSPEED",std::to_string(speed)+" KM/H");
    if (!sweeping) {
        f.arrows("tunnel-speed",{795,253,412,37},std::to_string(speed)+" km/h",
            [&a]{a.speed=choice(a.speed,-1,int(speedStations.size()));},
            [&a]{a.speed=choice(a.speed,1,int(speedStations.size()));},VK_LEFT,VK_RIGHT);
        wingsOptions(f,{795,313,414,128},a.model[seat],"model", [&a,seat](Wings wing){a.model[seat]=wing;},!locked(f));
        f.arrows("tunnel-course",{795,490,414,37},readable(targetTrack(f,a)),
            [&f,&a]{a.circuit=choice(a.circuit,-1,circuits(f));},[&f,&a]{a.circuit=choice(a.circuit,1,circuits(f));});
        const auto& candidate=a.model[seat];
        const auto& reference=a.wing[seat];
        const bool changed=candidate.stage==reference.stage && candidate.stage>0 &&
            (candidate.front!=reference.front || candidate.rear!=reference.rear);
        const auto cost=c?std::array{6,4,3,2,1}.at(c->document()["factory"]["levels"][4].get<size_t>()):0;
        if (changed && !locked(f) && (!c || (factory::tunnelSlots(*c)>0 && c->available()>=cost))) {
            auto begin=[&a,&f]{a.starts=f.seconds;a.view=View::sweep;};
            f.primary("tunnel-sweep",{770,684,277,50},"RUN SPEED SWEEP",[&f,begin,cost]{
                if (cost) f.confirm("Book one wind tunnel slot for "+money(cost)+"?","START SWEEP",begin);
                else begin();
            });
        }
        note(f.b,"Measure model A against the alternative trim on model B.",{52,616,704,35});
    } else {
        f.b.meter({795,273,412,8},std::min(1.,(f.seconds-a.starts)/sweepSeconds),teal,tint);
        note(f.b,"Hold each test point until the loads settle.",{797,300,407,58});
        if (f.seconds-a.starts>=sweepSeconds) f.primary("tunnel-finish",{771,684,276,50},"RECORD RESULTS",finish);
        action(f,"tunnel-skip",{549,688,211,43},"FINISH SWEEP   SPACE",finish,VK_SPACE);
    }
}
}

bool aeroPage(Front& f) {
    if (f.page=="era" || f.page=="ground") eraPage(f);
    else if (f.page=="wings" || f.page=="tunnel") {
        auto& a=f.state<AeroDesk>("works aero");
        openAero(f,a);
        if (f.page=="wings") wingsPage(f,a);
        else tunnelPage(f,a);
    } else return false;
    return true;
}

void aeroUpdate(Front& f) {
    if (f.page!="tunnel") return;
    auto& state=f.state<AeroDesk>("works aero");
    if (state.view!=AeroDesk::View::sweep || f.seconds-state.starts<sweepSeconds) return;
    const auto ready=f.actions.find("tunnel-skip");
    if (ready!=f.actions.end()) {
        // Use the same validated transaction as the player's finish control.
        f.issue("tunnel-skip");
        if (!f.error.empty()) state.view=AeroDesk::View::bench;
    }
}
}
