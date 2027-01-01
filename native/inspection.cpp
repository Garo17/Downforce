#include "gl.hpp"
#include "inspection.hpp"
#include "works_ui_internal.hpp"
#include "exhibition.hpp"
#include "office.hpp"
#include <algorithm>
#include <cmath>

namespace df::ui {
namespace {
using namespace works;
struct Angle {float yaw,tilt;};
constexpr std::array shots{Angle{159,21},Angle{180,5},Angle{270,9},Angle{180,90},Angle{90,5}};
constexpr std::array studies{"WING HISTORY","1968   HIGH REAR","1968   PAIR","1969   LOW"};
Inspection& detail(Front& f) {return f.state<Inspection>("inspection");}
void orient(Inspection& s,int n) {
    auto shot=shots.at(n);
    s.under=false;s.angle=shot.yaw;s.tilt=shot.tilt;s.pan={};
}
void pan(Inspection& s,float x,float y) {
    const auto factor=.5f*std::max(0.f,s.zoom-1);
    auto w=inspectionStage.w*factor,h=inspectionStage.h*factor;
    s.pan={std::clamp(s.pan.x+x,-w,w),std::clamp(s.pan.y+y,-h,h)};
}
void rotate(Inspection& s,float x,float y) {
    s.angle=std::fmod(s.angle+x+720.f,360.f);
    s.tilt=std::clamp(s.tilt+y,4.f,90.f);
}
void zoom(Inspection& s,float change) {
    s.zoom=std::clamp(s.zoom*std::pow(1.12f,change),.72f,2.4f);
    pan(s,0,0);
}
void cycle(Inspection& s) {
    for(int i=0;i<int(shots.size());++i) if (s.angle==shots[i].yaw && s.tilt==shots[i].tilt) {
        orient(s,(i+1)%(s.aligned?5:4));
        return;
    }
    orient(s,0);
}
void study(Inspection& s) {
    s.study=(s.study+1)%4;s.year=std::array{1967,1968,1968,1969}[s.study];
    s.cars[0].wing=s.study?Wings{s.study,s.study==1?0:2,2}:Wings{};
    s.cars[1].wing={};s.selection=2;
}
std::string mount(const Wings& wing) {
    if (wing.front==0 && wing.rear==0) return "WINGLESS";
    if (wing.rear==0) return "FRONT ONLY";
    return wing.stage==3?"LOW MOUNT":"HIGH MOUNT";
}
// Same straight-line platform test as the suspension bench. A fitted car
// settles on its springs before the sheet reports the floor and wing forces.
WingLoads readingsAtSpeed(const VehicleSetup& car,bool suspended,double speed) {
    auto load=car.wing.forces(speed);
    if (car.floor.active) {
        auto floor=car.floor.sample(speed);
        if (suspended) {
            Vehicle rig(car);
            WheelInput in;
            in.u=speed;
            in.aeroLoad={load.front,load.rear};
            in.slidingSkirts1981=car.floor.year==1981;
            for (int i=0;i<180;++i) {
                in.floorLoad=rig.sampleFloor(speed,0,0).load;
                (void)rig.wheels.prepare(in);
            }
            floor=rig.sampleFloor(speed,0,0);
        }
        load.front+=floor.load*(1.03/2.45);
        load.rear+=floor.load*(1.42/2.45);
        load.drag+=floor.drag;
    }
    return load;
}
void readings(Board& b,const Inspection& s) {
    std::array<std::string,3> values;
    for (int i=0;i<2;++i) {
        if (s.selection<2 && s.selection!=i) continue;
        const auto& car=s.cars[i];
        const auto wear=car.wearFactor*car.spec.supplierWear*car.spec.turboFatigue;
        const std::array row{fixed(car.spec.peakHorsepower(),0),fixed(car.spec.massKg,0),fixed(wear*100,0)};
        for (int column=0;column<3;++column) {
            if (values[column].empty()) values[column]=row[column];
            else if (values[column]!=row[column]) values[column]+=" / "+row[column];
        }
    }
    for (int k=0;k<3;++k) {
        float x=49.f+k*150;
        const auto label=k==0?(s.year<1977?"V12 ENGINE":"PEAK POWER"):k==1?"DRY MASS":(s.year<1977?"WEAR RATE":"ENGINE WEAR");
        b.label(x,615,label,10,dim,Face::mono,134,Align::left,1);
        b.label(x,640,values[k]+std::array{" hp"," kg","%"}[k],18,ink,Face::bold,133);
        for (int j=0;j<8;++j) b.rect({x+14*j,676,11,5},s.progress[k]>j?teal:0xc7c7b2);
    }
    b.rect({475,606,1,83},line);
    const bool align=s.aligned && !s.under;
    constexpr std::array<float,6> xs{498,566,757,888,1017,1130},ax{498,573,716,855,973,1103};
    const auto& col=align?ax:xs;
    auto labels=align?std::array{"CAR","CAMBER F","CAMBER R","CASTER","TOE F","TOE R"}:
                      std::array{"CAR","AERO SETUP","TRIM","LOAD","DRAG",""};
    for (int j=0;j<6;++j) b.label(col[j],613,labels[j],11,dim,Face::mono,127,Align::left,1);
    if (!align) b.label(1234,613,"AT "+std::to_string(s.speed)+" KM/H",11,red,Face::mono,129,Align::right);
    for (int i=0;i<2;++i) {
        const bool selected=s.selection==2 || s.selection==i;
        const auto& unit=s.cars[i];
        const auto& wing=unit.wing;
        const auto& chassis=unit.wheels.suspension;
        auto y=646.f+28*i;
        if (selected) b.rect({491,y-12,744,24},0xd8e5cc);
        std::array<std::string,6> row;
        row[0]=carNumber(i);
        if (align && !chassis.geometry) row[1]="STOCK";
        else if (align) {
            auto a=chassis.geometry.value_or(WheelGeometry{});
            const std::array settings{a.frontCamber,a.rearCamber,a.caster,a.frontToe,a.rearToe};
            for (int j=0;j<5;++j) row[j+1]=signedValue(settings[j]*.01,2)+"°";
        } else {
            const auto& loads=s.aero[i];
            const double lift=loads.front+loads.rear,drag=loads.drag;
            if (unit.floor.active) row[5]="RIDE "+std::to_string(unit.floor.height())+" mm";
            if (s.suspended[i])
                row[5]="F "+std::to_string(chassis.front.height)+"  R "+std::to_string(chassis.rear.height)+" mm";
            row[1]=mount(wing);
            row[2]=wing.front||wing.rear?"F"+std::to_string(wing.front)+" R"+std::to_string(wing.rear):"BARE";
            row[3]=fixed(lift,0)+" N";row[4]=fixed(drag,0)+" N";
        }
        for (int j=0;j<6;++j) b.label(col[j],y-6,row[j],11,selected?ink:dim,Face::mono,j==5?1232-col[j]:col[j+1]-col[j]-4);
    }
}
}

Inspection inspectPair(Front& f,bool careerMode) {
    Inspection sheet;
    if (careerMode && f.book) {
        const auto& book=*f.book;
        const auto& d=book.document();
        sheet.team=book.teams().front();
        const auto names=book.names();
        sheet.drivers={names.at(0),names.at(1)};
        sheet.paint=d.value("paint",0);
        if (auto levels=d.find("designs");levels && levels->is_array()) {
            const auto& design=levels->at(0);
            sheet.progress={design.value("engine",0),design.value("chassis",0),design.value("reliability",0)};
        }
        if (d.contains("campaign")) sheet.sponsors=office::sponsorPanels(book);
        const auto session=factory::detail::worksSession(book);
        auto p=session.grid[0].paint;
        if (p[0] || p[1] || p[2]) sheet.pigment=unsigned((p[0]<<16)|(p[1]<<8)|p[2]);
        for (int i=0;i<2;++i) {
            sheet.cars[i]=factory::fit(session,i);
            sheet.suspended[i]=!row(child(session.setup,"suspension"),i).is_null();
        }
    } else {
        for (int i=0;i<2;++i) {
            sheet.cars[i]=worksExhibition(f,i);
            sheet.suspended[i]=!row(child(exhibition(f).setup,"suspension"),i).is_null();
        }
    }
    sheet.year=sheet.cars[0].spec.year;
    if (f.page=="garage" && sheet.year==1967 && !sheet.cars[0].wing.stage) sheet.study=0;
    return sheet;
}

void openInspection(Front& f,Inspection draft) {
    draft.origin=f.page;
    for (const auto& car:draft.cars) {
        draft.aligned|=car.wheels.suspension.geometry.has_value();
        draft.activeFloor|=car.floor.active;
    }
    if (draft.origin=="geometry" && draft.aligned) orient(draft,4);
    detail(f)=std::move(draft);
    f.go("inspect");
}

bool inspectionMouse(Front& f,int event,Point cursor,int buttons) {
    if (f.page!="inspect" || f.busy() || !f.error.empty() || f.confirmAction) return false;
    auto& s=detail(f);
    if (event==WM_LBUTTONDOWN || event==WM_RBUTTONDOWN) {
        if (!inspectionStage.contains(cursor)) return false;
        s.dragging=event==WM_RBUTTONDOWN?2:1;s.previous=cursor;
    } else if (event==WM_MOUSEMOVE && s.dragging) {
        if (!(buttons&(s.dragging==2?MK_RBUTTON:MK_LBUTTON))) {s.dragging=0;return false;}
        const auto delta=cursor-s.previous;
        if (s.dragging==1) rotate(s,.4f*delta.x,-.35f*delta.y);
        else pan(s,delta.x,delta.y);
        s.previous=cursor;
    } else if (event==WM_LBUTTONUP || event==WM_RBUTTONUP) s.dragging=0;
    else return false;
    return true;
}

void inspectionPage(Front& f) {
    auto& b=f.b;
    auto& s=detail(f);
    const auto& unit=s.cars[s.selection%2];
    auto engine=upper(unit.spec.engine.name);
    const auto& spec=unit.spec;
    const auto motor=s.year<1977?"DF-01   /   "+engine:
        fixed(spec.engine.litres,1)+" L  "+upper(spec.engine.code)+(spec.turbo?"  TURBO":"  N/A");
    b.header(s.aligned?"ALIGNMENT":"CAR INSPECTION   /   "+upper(s.team),s.year,motor,false);
    if (!s.studio || s.study>=0)
        for (int i=0;i<2;++i) s.aero[i]=readingsAtSpeed(s.cars[i],s.suspended[i],s.speed/3.6);
    inspectionModels(f,s);
    for(int i=0;i<2;++i) if (s.selection==2 || s.selection==i) {
        const float x=s.selection==2 && i==1?660.f:43.f;
        b.rect({x,97,303,51},dark);b.rect({x,97,59,51},s.pigment.value_or(teal));
        b.title(x+14,109,carNumber(i),26,white,41);
        b.label(x+72,107,upper(s.drivers[i]),12,white,Face::mono,224,Align::left,1);
        const auto& car=s.cars[i];
        const auto subtitle=car.floor.active?upper(car.floor.skirt())+" SKIRTS":mount(car.wing);
        b.label(x+72,130,subtitle,11,gold,Face::mono,220,Align::left,1);
    }
    if(s.aligned) {
        f.select("inspect-left",{477,31,65,37},"A  <",'A',s.steer<0,[&s]{s.steer=std::max(-25.,s.steer-5);});
        f.select("inspect-centre",{548,31,129,37},"Z  "+signedValue(s.steer)+"°",'Z',s.steer==0,[&s]{s.steer=0;});
        f.select("inspect-right",{683,31,65,37},">  D",'D',s.steer>0,[&s]{s.steer=std::min(25.,s.steer+5);});
        f.select("inspect-front",{760,31,130,37},"L   FRONT",'L',s.angle==90 && s.tilt==5,[&s]{orient(s,4);});
    }
    for (int i=0;i<3;++i) {
        f.select("view-car"+std::to_string(i),{45.f+i*126,546,118,38},std::array{"1  CAR 07","2  CAR 08","3  COMPARE"}[i],
            '1'+i,s.selection==i,[&s,i]{s.selection=i;});
        auto preset=shots[i+1];
        f.select("view-angle"+std::to_string(i),{443.f+i*82,546,75,38},std::array{"SIDE","REAR","TOP"}[i],0,
            s.angle==preset.yaw && s.tilt==preset.tilt,[&s,i]{orient(s,i+1);});
    }
    for (int sign:{-1,1}) {
        const bool more=sign==1;
        auto change=[&s,sign]{zoom(s,float(sign));};
        action(f,more?"nearer":"farther",{more?825.f:703.f,546,44,38},more?"+":"-",change,more?VK_OEM_PLUS:VK_OEM_MINUS);
        shortcut(f,more?"zoom-in":"zoom-out",more?VK_ADD:VK_SUBTRACT,change);
    }
    b.label(786,558,percent(s.zoom*100),13,ink,Face::mono,74,Align::centre);
    action(f,"reset-view",{888,546,113,38},"R  RESET",[&s]{orient(s,0);s.steer=0;s.zoom=1;},'R');
    if (s.activeFloor) f.select("inspect-floor",{1020,546,216,38},"U   UNDERFLOOR",'U',s.under,[&s] {
        if (s.under) orient(s,0);
        else {s.under=true;s.angle=201;s.tilt=42;s.pan={};}
    });
    else if (s.study>=0) f.select("wing-history",{1020,546,216,38},"W   "+std::string(studies.at(s.study)),'W',s.study>0,[&s]{study(s);});
    for (int key:{VK_LEFT,VK_RIGHT,VK_UP,VK_DOWN}) shortcut(f,"orbit"+std::to_string(key),key,[&s,key]{
        rotate(s,10.f*((key==VK_RIGHT)-(key==VK_LEFT)),5.f*((key==VK_UP)-(key==VK_DOWN)));
    });
    shortcut(f,"cycle-angle",'T',[&s]{cycle(s);});
    b.rect({23,596,1234,1},ink);b.rect({23,698,1234,1},ink);
    readings(b,s);
    const auto leaveView=[&f,&s]{s.studio.reset();f.go(s.origin);};
    action(f,"inspection-close",{45,705,156,36},"ESC  BACK",leaveView,VK_ESCAPE);
    shortcut(f,"back-j",'J',leaveView);shortcut(f,"back-g",'G',leaveView);
    b.label(235,718,s.aligned?"A / D   Steer    Z   Centre    T   View    /    Drag to rotate    Wheel to zoom":
            "Drag or arrows to rotate    /    Wheel to zoom    /    Right drag to pan    /    T  View",
            10,dim,Face::mono,834);
    b.label(1230,718,"3D INSPECTION",12,teal,Face::mono,156,Align::right);
}
} // namespace df::ui
