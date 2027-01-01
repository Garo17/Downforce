#include "gl.hpp"
#include "tyre_review.hpp"
#include "pit_desk.hpp"
#include "team_reports.hpp"
#include <cmath>
#include <numbers>
#include <numeric>

namespace df::ui {
using namespace pit;
namespace {
std::string pressure(double n) {return fixed(n,2)+" bar";}
std::string degrees(double n) {return fixed(n)+" °C";}
std::string volume(double n) {return fixed(n,2)+" L";}
void temperature(Board& b,Box box,double value,double optimal,double hot) {
    auto c=value<optimal?mix(0x195376,0x107a5b,float(value/optimal)):mix(0x107a5b,red,float((value-optimal)/(hot-optimal)));
    b.rect(box,c);
    b.label(box.cx(),box.cy()-6,fixed(value,0)+"°",12,card,Face::mono,box.w-6,Align::centre);
}
constexpr std::string_view pages[]{"TYRES","ENGINE","COOLING","OIL","GEARBOX","FUEL","HYDRAULICS","ELECTRICS","IGNITION","STARTS","CREW","BRAKES","CLUTCH","STEERING"};
constexpr int hot[]{'Y',VK_F8,VK_F6,VK_F7,VK_F3,VK_F1,VK_F11,VK_F10,VK_F12,VK_F5,'C',VK_F2,VK_F4,VK_HOME};
static_assert(std::size(pages)==std::size(hot));
} // namespace
void hardwareReportKeys(Front& f) {
    constexpr int tabs[]{0,1,2,3,4,5,6,7,11,12,13};
    for (int tab:tabs) {
        if (tab==0 && f.page=="live") continue;
        const auto id="hardware-shortcut"+std::to_string(tab);
        f.b.link(id,{},hot[tab]);
        f.actions[id]=[&f,tab]{
            if (tab==0 && tyreReviewAvailable(f.recording->weekend())) {
                openTyreReview(f);
                return;
            }
            const int seat=f.seat;
            const bool wall=f.page=="wall";
            f.openWall("wall-hardware");
            if (wall) f.seat=seat;
            f.selection=tab;
        };
    }
}
void Front::wallHardware() {
    auto& w=recording->weekend();
    int i=seat;
    auto& race=w.race();auto& v=race.vehicle(i);auto& car=race.cars[i];
    auto& e=v.engine.state;
    auto& setup=v.engine.setup();
    auto& r=v.rack;
    bool running=!car.retired && !car.finished;
    top(b,w,"TELEMETRY",carName(w,seat));
    selection=std::clamp(selection,0,int(std::size(pages))-1);
    for (int j=0;j<int(std::size(pages));++j) {
        const auto area=Box{50,100,1178,40}.column(j,int(std::size(pages)),5);
        if (j==8) teamReportLink(*this,TeamReport::ignition,area,"IGNITION");
        else select("report"+std::to_string(j),area,std::string(pages[j]),hot[j],
            selection==j,[this,j]{selection=j;});
    }
    teamReportLink(*this,TeamReport::combustion);
    teamReportLink(*this,TeamReport::chassis);
    b.rect({51,162,1177,113},dark);
    b.title(73,185,pages[selection],32,card,364);
    b.label(74,236,upper(w.spec().grid[i].name)+"   /   "+digits(i+7),12,mint,Face::mono,389);
    float x=443;
    for (auto [heading,value]:{std::pair{"LAP",std::to_string(car.lap)},{"SPEED",fixed(car.speed*3.6,0)+" km/h"},
        {"RPM",fixed(car.rpm,0)},{"GEAR",std::to_string(car.gear)},{"FUEL",fixed(e.fuel,2)}}) {
        name(b,x,192,heading,139,line);b.label(x,224,value,17,card,Face::bold,140);x+=154;
    }
    auto values=[&](std::initializer_list<std::pair<std::string,std::string>> rows) {
        int j=0;
        for (auto& [tag,value]:rows) {
            auto area=Box{51,297,1177,218}.row(j/4,3,6).column(j%4,4,9);
            b.rect(area,field);
            name(b,area.x+14,area.y+11,tag,area.w-25);
            b.label(area.x+14,area.y+34,value,16,ink,Face::bold,area.w-25);
            ++j;
        }
    };
    auto option=[&](std::string id,Box area,std::string heading,std::initializer_list<std::string_view> labels,C cmd,
                    int set,int first=0,int step=1,bool enable=true) {
        name(b,area.x,area.y,heading,area.w);
        Box row{area.x,area.y+24,area.w,43};
        int j=0;
        for (auto label:labels) {
            int n=first+j*step;
            button({id+std::to_string(j),std::string(label),0,!enable||!running?Style::inactive:set==n?Style::selected:Style::soft},
                   row.column(j,int(labels.size()),6),[this,i,n,cmd]{recording->act(cmd,i,n);});
            ++j;
        }
    };
    Box left{51,555,559,65},right{653,555,574,65};
    const auto& wh=v.wheels.state;
    if (selection==0) {
        for (int k=0;k<4;++k) {
            auto& tyre=wh.tyres[k];auto& brake=wh.brakes[k];auto& contact=v.forces.contacts[k];
            auto col=Box{51,295,1177,372}.column(k,4,13);
            b.panel(col);b.rect({col.x,col.y,col.w,43},teal);
            b.label(col.x+14,col.y+15,corner[k],12,card);
            b.label(col.right()-14,col.y+15,tyre.punctured?"PUNCTURE":tyre.leak?"LEAK":type[int(v.wheels.setup.tyres.compound)],
                    12,tyre.punctured||tyre.leak?gold:card,Face::mono,190,Align::right);
            for (int j=0;j<3;++j) {
                auto cell=Box{col.x+13,377,col.w-26,48}.column(j,3,4);
                b.label(cell.cx(),353,std::array{"INNER","MID","OUTER"}[j],10,dim,Face::mono,74,Align::centre);
                temperature(b,cell,tyre.tread[j].temperature,90,137);
                b.label(cell.cx(),436,pct(tyre.tread[j].wear,1),11,ink,Face::mono,cell.w,Align::centre);
            }
            float y=473;
            for (auto [key,value]:{std::pair{"PSI",fixed(tyre.pressure)+" / "+fixed(tyre.cold)},
                {"LOAD",fixed(contact.load,0)+" N"},{"BRAKE DISC",degrees(brake.temperature)},
                {"PAD WEAR",pct(brake.padWear)},{"CASING",pct(tyre.risk)},{"GRIP",pct(tyre.grip)}}) {
                name(b,col.x+14,y,key,112);
                b.label(col.right()-14,y,value,12,ink,Face::mono,134,Align::right);
                y+=31;
            }
        }
    } else if (selection==1) {
        auto& life=e.life;
        values({{"DISTANCE",fixed(life.kilometres)+" km"},{"PISTONS",pct(life.wear[0],1)},{"RINGS",pct(life.wear[1],1)},
                {"RODS",pct(life.wear[2],1)},{"CRANKSHAFT",pct(life.wear[3],1)},{"VALVES",pct(life.wear[4],1)},
                {"HEAD GASKET",pct(life.wear[5],1)},{"OVERSPEEDS",std::to_string(life.overrevs)},
                {"BOOST",pressure(v.power.boost)},{"THROTTLE",pct(car.gas)},{"AIR / FUEL",e.combustion?fixed(e.combustion->afr,2):"—"},
                {"KNOCK",e.combustion?pct(e.combustion->knock):"—"}});
        option("mode",left,"ENGINE MAP",{"SAVE","NORMAL","PUSH","QUALIFY"},C::engine,setup.engineMode);
        teamReportLink(*this,TeamReport::combustion,{right.x,579,right.w,43});
    } else if (selection==2) {
        auto& c=e.cooling;
        values({{"COOLANT",degrees(c.coolant)},{"OIL",degrees(c.oil)},{"COOLANT LEVEL",pct(c.level)},{"AIRFLOW",fixed(c.airflow)},
            {"WAKE",pct(c.wake)},{"RADIATOR DAMAGE",pct(c.damage)},{"BLOCKAGE",pct(c.blockage)},{"OPENING",std::to_string(setup.cooling.opening)+"%"},
            {"EXPOSURE",fixed(c.exposure)},{"LIMITER",c.protectedMode?"On":"Off"},{"COOLING DRAG",fixed(v.power.coolingDrag,3)},{"STATUS",c.warning?"Warning":"Normal"}});
        option("mode",left,"ENGINE MAP",{"SAVE","NORMAL","PUSH","QUALIFY"},C::engine,setup.engineMode);
    } else if (selection==3) {
        auto& o=e.oil;
        values({{"OIL TEMPERATURE",degrees(e.cooling.oil)},{"SUMP",volume(o.litres)},{"PRESSURE",pressure(o.pressure)},{"REQUIRED",pressure(o.required)},
            {"STARVATION",pct(o.starvation)},{"SURGE",fixed(o.surge,3)},{"BEARINGS",pct(o.bearingWear,1)},{"PUMP",pct(o.pumpWear,1)},
            {"LEAK",fixed(o.leak,3)},{"CAPACITY",std::to_string(setup.oil.capacity)+" L"},{"LIMITER",o.protectedMode?"On":"Off"},{"STATUS",o.warning?"Warning":"Normal"}});
        const bool saveOil=w.requestedOrder(i).saveOil;
        select("conserve",{51,574,273,44},"SAVE OIL",0,saveOil,[this,i,saveOil] {
            recording->order(i,OrderField::oil,!saveOil);});
    } else if (selection==4) {
        auto box=setup.gearbox.value_or(GearSetup::factory(v.engine.gearCount()));
        auto& c=e.clutch;
        values({{"CLUTCH",degrees(c.temperature)},{"PLATE WEAR",pct(c.wear,1)},{"MISSED SHIFTS",std::to_string(c.misses)},{"GEAR WEAR",pct(e.gearWear,1)},
            {"POWER LOCK",std::to_string(box.power)+"%"},{"COAST LOCK",std::to_string(box.coast)+"%"},{"PRELOAD",std::to_string(box.preload)+" Nm"},
            {"FINAL DRIVE",fixed(box.finalDrive/100.,2)},{"SHAFT",pct(c.shaft)},{"DIFFERENTIAL",pct(c.differential)},{"SHIFT TIME",fixed(e.shift,3)+" s"},
            {"LOST GEAR",c.lost?std::to_string(c.lost):"None"}});
        option("style",left,"SHIFT MODE",{"SMOOTH","NORMAL","FAST"},C::mode,box.mode);
        name(b,653,555,"BITE POINT");
        auto move=[this,i,n=box.bite](int nudge){recording->act(C::bite,i,std::clamp(n+nudge,30,70));};
        arrows("bite",{653,579,339,43},std::to_string(box.bite)+"%",[move]{move(-5);},[move]{move(5);});
    } else if (selection==5) {
        auto& p=e.delivery;
        values({{"REMAINING",fixed(e.fuel)+" laps"},{"FUEL MASS",fixed(v.engine.fuelKg())+" kg"},{"PRESSURE",pressure(p.pressure)},{"TARGET",pressure(p.target)},
            {"FUEL TEMPERATURE",degrees(p.temperature)},{"COLLECTOR",pct(p.collector)},{"PICKUP",pct(p.pickup)},{"STARVATION",pct(p.starvation)},
            {"MAIN PUMP WEAR",pct(p.wear,1)},{"SPARE WEAR",pct(p.reserveWear,1)},{"ACTIVE PUMP",p.backup?"Reserve":"Main"},{"CAVITATION",pct(p.cavitation)}});
        option("pump",left,"FUEL PUMP",{"MAIN","AUTO","RESERVE"},C::pump,setup.pumpMode);
    } else if (selection==6) {
        auto& h=e.hydraulics;
        values({{"PRESSURE",pressure(h.pressure)},{"FLUID",pct(h.fluid)},{"TEMPERATURE",degrees(h.temperature)},{"LEAK",fixed(h.leak,3)},
            {"PUMP WEAR",pct(h.wear,1)},{"CONTAMINATION",pct(h.contamination)},{"SERVO WEAR",pct(r.servo)},{"RACK WEAR",pct(r.wear)},
            {"STEERING EFFORT",fixed(r.effort)},{"ASSIST",pct(r.assist)},{"KICKBACK",fixed(r.kick,2)},{"RIM",fixed(r.rim)+"°"}});
        if (v.engine.spec.year>=1986) option("hydraulics",left,"HYDRAULIC PUMP",{"NORMAL","CONSERVE","ISOLATE"},C::hydraulic,setup.hydraulicMode);
        else option("hydraulics",left,"HYDRAULIC CIRCUIT",{"NORMAL","CONSERVE"},C::hydraulic,setup.hydraulicMode);
    } else if (selection==7) {
        auto& a=e.electrical;
        values({{"VOLTAGE",fixed(a.voltage,2)+" V"},{"CHARGE",pct(a.charge)},{"BATTERY HEALTH",pct(a.health)},{"TEMPERATURE",degrees(a.temperature)},
            {"OUTPUT",fixed(a.output)},{"LOAD",fixed(a.load)},{"ALTERNATOR",degrees(a.alternatorTemp)},{"WEAR",pct(a.wear)},
            {"BELT",pct(a.belt)},{"REGULATOR",pct(a.regulator)},{"WIRING",pct(a.wiring)},{"SLIP",pct(a.slip)}});
        option("battery",left,"ELECTRICAL LOAD",{"NORMAL","SAVE","ISOLATE"},C::electrical,setup.electricalMode);
    } else if (selection==8) {
        auto& unit=e.ignition;
        auto& geom=v.engine.spec.engine;
        auto n=geom.cylinders;
        for (int j=0;j<n;++j) {
            auto box=Box{51,299,1177,215}.row(j/8,2,11).column(j%8,std::min(8,n),8);
            auto& plug=unit.plugs[j];
            bool cut=(unit.cutMask&(1u<<j))!=0;
            b.rect(box,cut?red:field);
            b.label(box.x+11,box.y+12,"PLUG  "+digits(j+1),11,cut?card:dim,Face::mono,box.w-17);
            b.label(box.x+11,box.y+38,degrees(plug.temperature),14,cut?card:ink,Face::bold,box.w-19);
            b.label(box.x+11,box.y+71,"WEAR  "+pct(plug.wear),11,cut?card:teal,Face::mono,box.w-19);
        }
        option("ignition",left,"IGNITION TRIM",{"–2","–1","0","+1","+2"},C::ignition,setup.ignitionTrim,-2);
        name(b,653,555,"COIL      /      DISTRIBUTOR      /      MISFIRE",552);
        b.label(653,591,pct(unit.coil)+"            "+pct(unit.distributor)+"              "+pct(unit.misfire,1),14,ink);
    } else if (selection==9) {
        auto& a=e.launch;
        values({{"STATUS",a.stalled?"Stalled":a.jump?"Jump":a.bogged?"Bogged":a.armed?"Armed":"Clear"},
            {"TARGET RPM",std::to_string(a.plan.rpm)},{"BITE",std::to_string(a.plan.bite)+"%"},{"REACTION",fixed(a.reaction,3)+" s"},
            {"GRIP",pct(a.grip)},{"SPIN",pct(a.spin)},{"NERVES",pct(a.nerves)},{"0 – 100 km/h",a.time100>0?fixed(a.time100,2)+" s":"—"}});
        button({"launch-card","RACE START    F5",0,Style::soft},{52,555,394,53},[this]{
            backPage="wall-hardware";go("starts");
        });
    } else if (selection==11) {
        const auto& fit=v.wheels.setup.brakes;
        for (int k=0;k<4;++k) {
            auto& brake=wh.brakes[k];
            auto col=Box{51,295,1177,289}.column(k,4,13);
            b.panel(col);
            b.rect({col.x,col.y,col.w,43},teal);
            b.label(col.x+13,310,corner[k],13,card);
            b.label(col.right()-13,310,std::array{"IRON","STEEL","CARBON"}[int(fit.material)],13,card,Face::mono,160,Align::right);
            temperature(b,{col.x+13,351,col.w-26,37},brake.temperature,fit.material==BrakeMaterial::carbon?580:365,
                        fit.material==BrakeMaterial::carbon?930:730);
            float y=406;
            for (auto [tag,value]:{std::pair{"RIM TEMP",degrees(brake.rim)},{"PAD WEAR",pct(brake.padWear,1)},
                    {"DISC WEAR",pct(brake.discWear,1)},{"CRACK",pct(brake.crack,1)},{"FADE",pct(brake.fade)},
                    {"EFFICIENCY",pct(brake.efficiency)}}) {
                name(b,col.x+13,y,tag,127);
                b.label(col.right()-13,y,value,13,ink,Face::mono,110,Align::right);y+=28;
            }
        }
        b.rect({51,600,1177,70},dark);
        b.label(65,628,"FRONT BIAS  "+std::to_string(fit.bias)+"%      LINE PRESSURE  "+fixed(v.forces.brake*100,1)
            +" / "+std::to_string(fit.pressure)+" bar      DUCTS  "+std::to_string(fit.frontDuct)+" F  /  "
            +std::to_string(fit.rearDuct)+" R      PEDAL  "+pct(car.brake),14,card,Face::mono,959);
        b.label(1210,628,wh.brakeFailed?"FAILURE":"MONITORING",13,wh.brakeFailed?gold:mint,Face::mono,167,Align::right);
    } else if (selection==12) {
        auto& clutch=e.clutch;
        values({{"CONDITION",clutch.stalled?"Stalled":clutch.failure!=PowertrainFault::none?"Fault":"Running"},
            {"ENGAGEMENT",pct(clutch.engagement)},{"TEMPERATURE",degrees(clutch.temperature)},{"WEAR",pct(clutch.wear,1)},
            {"SLIP",fixed(clutch.slip,1)},{"MISSED SHIFTS",std::to_string(clutch.misses)},{"SHAFT WEAR",pct(clutch.shaft,1)},
            {"DIFFERENTIAL WEAR",pct(clutch.differential,1)},{"RESTART",fixed(clutch.restart,2)+" s"},
            {"THROTTLE",pct(car.gas)},{"TARGET RPM",std::to_string(e.launch.plan.rpm)},{"BITE",std::to_string(e.launch.plan.bite)+"%"}});
        button({"launch-clutch","START SETTINGS    F5",0,Style::soft},{52,555,394,53},[this]{
            backPage="wall-hardware";go("starts");
        });
    } else if (selection==13) {
        values({{"RATIO",fixed(r.ratio(),0)+" to 1"},{"RIM",fixed(r.rim)+"°"},{"ARM EFFORT",fixed(r.effort)+" Nm"},
            {"FATIGUE",pct(r.fatigue)},{"RACK TRAVEL",fixed(r.travel,2)+" mm"},{"FREE PLAY",fixed(r.play(),2)+"°"},
            {"RACK WEAR",pct(r.wear,1)},{"DISTORTION",pct(std::abs(r.bent),1)},{"SERVO PRESSURE",pressure(r.pressure)},
            {"ASSIST",pct(r.assist)},{"SERVO WEAR",pct(r.servo,1)},{"FAULT",r.fault().empty()?"Clear":std::string(r.fault())}});
        b.label(51,558,"ROAD WHEELS",12,dim);
        for (int k=0;k<2;k++) {
            float cx=152.f+200*k,cy=620;
            float a=float(k?r.right:r.left);
            Point across{std::cos(a),std::sin(a)},along{std::sin(a),-std::cos(a)},p{cx,cy};
            b.rule({cx,586},{cx,654},line,1);
            b.rule(p-along*31,p+along*31,ink,23);
            b.rule(p-along*23+across*2,p+along*23+across*2,teal,6);
            b.label(cx+38,cy-6,fixed(a*57.2957795,2)+"°",12,teal);
        }
        if (r.year>=1991) {
            name(b,653,558,"POWER STEERING",559);
            const bool adjustable=running && w.report().run==Run::race && !race.visiting(i) && !race.waiting(i)
                                  && w.spec().kind==career::SessionKind::Championship;
            for (int m=0;m<3;++m)
                button({"assist"+std::to_string(m),std::array{"MANUAL","LIGHT","FULL"}[m],0,
                        m==r.mode?Style::selected:adjustable?Style::soft:Style::inactive},
                       Box{653,581,574,43}.column(m,3,6),[this,i,m,adjustable] {
                           if (adjustable) recording->act(C::steering,i,Json::array({-1,m}));
                       });
        } else {
            b.label(653,558,"MANUAL STEERING",12,dim);
            b.label(653,590,"This chassis has no hydraulic assistance.",15,ink,Face::bold);
        }
    } else {
        const auto& crew=w.pits().crew[0];
        if (!w.pits().staffed()) b.label(52,309,"No assigned pit crew for this session.",15,dim,Face::bold);
        else {
            int n=0;
            for (auto& member:crew.members) {
                auto row=Box{51,302,1177,354}.row(n,8,4);
                b.rect(row,n%2?paper:field);
                name(b,67,row.y+14,upper(mechanicRoles[n]),198);
                b.label(276,row.y+12,member.name,14,ink,Face::bold,290);
                b.label(578,row.y+13,"PACE  "+std::to_string(member.speed)+"     ACCURACY  "+std::to_string(member.precision)+
                    "     FATIGUE  "+std::to_string(member.fatigue)+"     ERRORS  "+std::to_string(member.errors),12,ink,Face::mono,619);
                ++n;
            }
        }
    }
    button({"back-wall","ESC    PIT WALL",VK_ESCAPE},{51,706,176,34},[this]{go("wall");});
    for (int j=0;j<2;++j) select("focus"+std::to_string(j),Box{249,706,533,34}.column(j,2),carName(w,j),'7'+j,i==j,[this,j]{seat=j;});
    if (tyreReviewAvailable(w)) button({"tyre-review","COMPARE TYRES   Y",'Y',Style::soft},{789,706,173,34},[this]{openTyreReview(*this);});
    if (room(*this).available(w,i)) button({"repair-now","WORKSHOP    W",'W',Style::selected},{970,706,256,34},[this]{
        auto& d=room(*this);
        d.plan(*this);addStop(true);go("wall-repairs");
    });
}
namespace {
struct TrackReading {
    double road=0,sunlight=0,rubber=0,marbles=0,water=0,rubberGrip=0;
};

std::vector<TrackReading> trackReadings(const Circuit& course,const Environment& env,bool thermal) {
    std::vector<TrackReading> readings(course.route.size());
    for (std::size_t i=0;i<readings.size();++i) {
        const auto p=course.route[i];
        auto& sample=readings[i];
        if (thermal) {
            sample.road=env.temperatureAt(p.x,p.y);
            sample.sunlight=env.lightAt(p.x,p.y);
        } else {
            const auto patch=env.lineSurfaceAt(i);
            sample.rubber=patch.rubber;sample.marbles=patch.marbles;sample.water=env.waterAt(p.x,p.y);
            sample.rubberGrip=SurfacePatch{patch.rubber}.grip(sample.water)-1;
        }
    }
    return readings;
}

void trackProfile(Board& b,std::span<const TrackReading> readings,bool thermal,double low,double high) {
    constexpr Box plot{112,550,1056,99};
    constexpr Colour sunlight=0xe6c667,marbles=0xb76238;
    const auto base=plot.bottom();
    b.title(51,509,thermal?"LAP TEMPERATURE PROFILE":"TRACK EVOLUTION PROFILE",20,ink,480);
    b.rule({807,521},{839,521},teal,3);
    name(b,850,515,thermal?"ASPHALT  °C":"BONDED RUBBER",148,teal);
    b.rule({1008,521},{1040,521},thermal?sunlight:marbles,3);
    name(b,1051,515,thermal?"SUNLIGHT  %":"LOOSE MARBLES",171,thermal?dim:marbles);
    b.rect(plot,card);
    for (int mark=0;mark<3;++mark) {
        const auto y=base-mark*plot.h/2;
        b.rule({plot.x,y},{plot.right(),y},line);
        const auto label=thermal?fixed(std::lerp(low,high,mark*.5),0)+"°":pct(mark*.5);
        b.label(98,y-6,label,11,teal,Face::mono,62,Align::right);
        if (thermal) b.label(1181,y-6,pct(mark*.5),11,dim);
        const float x=plot.x+mark*plot.w/3;
        b.rule({x,plot.y},{x,base},line);
        b.label(x+plot.w/6,664,"SECTOR "+std::to_string(mark+1),11,dim,Face::mono,150,Align::centre,1);
    }
    constexpr int columns=528;
    Point previousMain{},previousMarbles{};
    auto point=[&](float x,double value){return Point{x,base-plot.h*float(std::clamp(value,0.,1.))};};
    for (int n=0;n<=columns;++n) {
        const auto at=(readings.size()*n/columns)%readings.size();
        const float x=plot.x+plot.w*n/columns;
        const auto& sample=readings[at];
        const auto main=point(x,thermal?(sample.road-low)/(high-low):sample.rubber);
        const auto loose=point(x,sample.marbles);
        if (thermal && sample.sunlight>0) b.rule({x,base},point(x,sample.sunlight),sunlight,2,.48f);
        if (n) {
            if (!thermal) b.rule(previousMarbles,loose,marbles,1.65f);
            b.rule(previousMain,main,teal,1.75f);
        }
        previousMain=main;previousMarbles=loose;
    }
}

void trackReadout(Board& b,const Weekend& w,std::span<const TrackReading> readings,bool thermal) {
    const auto& race=w.race();
    const auto& env=*race.environment();
    b.panel({755,101,472,397});
    b.rect({755,101,472,47},teal);
    name(b,774,119,thermal?"SUNLIGHT AND TEMPERATURE":"TRACK EVOLUTION",432,card);
    auto average=[](std::span<const TrackReading> values,double TrackReading::*field) {
        return std::accumulate(values.begin(),values.end(),0.,
            [field](double sum,const TrackReading& sample){return sum+sample.*field;})/values.size();
    };
    const int minute=int(std::round(env.hour*60));
    if (thermal) {
        b.label(774,166,"AIR  "+degrees(env.ambient),12,teal,Face::mono,132);
        b.label(917,166,"TRACK  "+degrees(env.road),12,teal,Face::mono,154);
        b.label(1208,166,digits(minute/60)+":"+digits(minute%60)+" LOCAL",12,teal,Face::mono,140,Align::right);
        b.label(774,191,"MEAN SUNLIGHT  "+pct(average(readings,&TrackReading::sunlight)),12,dim);
    } else {
        const auto rubber=average(readings,&TrackReading::rubber);
        const auto state=rubber<.12?"GREEN":rubber<.55?"BUILDING":"RUBBERED";
        b.label(774,166,std::string(state)+"   /   "+pct(rubber)+" BONDED RUBBER",13,teal);
        b.label(774,191,"Grip change from bonded rubber at the measured water level.",12,dim,Face::body,424);
    }
    const auto columns=thermal?std::array{"SECTOR","LOW","MEAN","HIGH","SUNLIGHT"}:
                              std::array{"SECTOR","RUBBER","MARBLES","WATER","GRIP"};
    for (int i=0;i<5;++i)
        b.label(806.f+90*i,222,columns[i],10,dim,Face::mono,87,Align::centre,1);
    for (int sector=0;sector<3;++sector) {
        const auto start=readings.size()*sector/3,end=readings.size()*(sector+1)/3;
        const auto samples=readings.subspan(start,end-start);
        const float y=242.f+33*sector;
        b.rect({767,y,448,32},sector%2?card:field);
        std::array<std::string,4> values;
        if (thermal) {
            const auto [min,max]=std::ranges::minmax_element(samples,{},&TrackReading::road);
            values={degrees(min->road),degrees(average(samples,&TrackReading::road)),degrees(max->road),
                pct(average(samples,&TrackReading::sunlight))};
        } else {
            const auto grip=average(samples,&TrackReading::rubberGrip);
            values={pct(average(samples,&TrackReading::rubber)),pct(average(samples,&TrackReading::marbles)),
                pct(average(samples,&TrackReading::water)),(grip>0?"+":"")+pct(grip,1)};
        }
        b.label(806,y+9,digits(sector+1),13,ink,Face::mono,78,Align::centre);
        for (int i=0;i<4;++i)
            b.label(896.f+90*i,y+9,values[i],13,teal,Face::mono,87,Align::centre);
    }
    b.rect({767,358,448,129},dark);
    name(b,780,370,thermal?"ASPHALT AT TYRES":"TYRE PICKUP",246,mint);
    for (int j=0;j<4;++j)
        b.label(943.f+56*j,393,corner[j],10,mint,Face::mono,50,Align::centre);
    if (thermal) b.label(1172,393,"TREAD",9,gold,Face::mono,62,Align::centre);
    for (int i=0;i<2;++i) {
        const auto& car=race.cars[i];
        const float y=415.f+34*i;
        b.label(780,y-1,carName(w,i),12,card,Face::bold,128);
        const bool inPit=w.pits().visits[i].has_value() || race.waiting(i);
        if (thermal && (inPit || car.retired || car.finished)) {
            b.label(1027,y,inPit?"IN PITS":"OFF TRACK",12,card,Face::mono,173,Align::centre);
        } else if (thermal) {
            const auto temps=env.wheelTemperatures(car);
            for (int j=0;j<4;++j)
                b.label(943.f+56*j,y,fixed(temps[j],1)+"°",12,mint,Face::mono,55,Align::centre);
        } else {
            for (int j=0;j<4;++j) {
                const auto colour=car.pickup[j]>.15?gold:mint;
                b.label(943.f+56*j,y,pct(car.pickup[j]),12,colour,Face::mono,52,Align::centre);
                b.meter({925.f+56*j,y+15,36,3},car.pickup[j],colour,dim);
            }
        }
        if (thermal) {
            const auto& tyres=race.vehicle(i).wheels.state.tyres;
            double tread=0;
            for (const auto& tyre:tyres) for (const auto& band:tyre.tread) tread+=band.temperature;
            tread/=tyres.size()*tyres.front().tread.size();
            b.label(1172,y,fixed(tread,1)+"°",12,gold,Face::mono,62,Align::centre);
        }
    }
}
} // namespace

void Front::wallTrack() {
    auto& w=recording->weekend();
    auto& r=w.race();
    auto& live=*r.live();
    auto& course=*w.venue().course.physics->circuit;
    auto& env=*r.environment();auto& forecast=env.forecast();
    top(b,w,"RACE CONTROL",clockText(r.elapsed));
    for (int i=0;i<4;++i) select("sky"+std::to_string(i),Box{51,101,685,47}.column(i,4),
        std::array{"WEATHER","GRIP","ROAD TEMP","MARSHALS"}[i],'1'+i,selection==i,[this,i]{selection=i;});
    const bool thermal=selection==2;
    const bool detail=thermal || selection==1;
    const auto readings=detail?trackReadings(course,env,thermal):std::vector<TrackReading>{};
    double low=0,high=1;
    if (thermal) {
        const auto [min,max]=std::ranges::minmax_element(readings,{},&TrackReading::road);
        low=std::floor(std::min(min->road,env.road-2));
        high=std::ceil(std::max(max->road,env.road+2));
    }
    b.rect({51,165,685,332},dark);
    b.lattice({51,165,685,332},21,0xa1ded4,.09f);
    Outline map(course,{93,205,599,240});
    map.draw(b,course,11,dim,dark,false);
    int stride=std::max(1,int(course.route.size()/600));
    for (int k=0;k<int(course.route.size());k+=stride) {
        auto p=course.route[k],q=course.route[(k+stride)%course.route.size()];
        auto at=map.point(p);
        double t=thermal ? (readings[k].road-low)/(high-low) : selection==1?
            env.gripAt(p.x,p.y)-.5:env.waterAt(p.x,p.y);
        Colour shade=selection==2?mix(0x52bfb6,0xf56834,float(t)):selection==1?mix(red,0x77cf91,float(t)):
            selection==0?mix(0xccd4c3,0x3c8feb,float(t)):0xc6cebc;
        b.rule(at,map.point(q),shade,6);
    }
    if (selection==3) {
        auto& raceControl=live.director;
        for (size_t j=0;j<raceControl.posts.size();++j) {
            auto flag=raceControl.signal(j,r.elapsed);
            int k=int(std::round(raceControl.posts[j]))%int(course.route.size());
            b.ellipse(map.point(course.route[k]),4,4,flag==Flag::red?red:flag==Flag::racing?mint:gold);
        }
    }
    for (auto& car:r.cars) if (!car.retired && !r.waiting(car.number-7)) {
        auto p=map.point({car.x,car.y});b.ellipse(p,9,9,car.number<=8?gold:card);
        b.label(p.x,p.y-4,digits(car.number),9,ink,Face::mono,17,Align::centre);
    }
    b.label(76,465,upper(flagNames[int(live.director.phase)]),12,gold);
    if (detail) {
        for (int j=0;j<3;++j) {
            const auto p=map.point(course.route[course.route.size()*j/3]);
            b.ellipse(p,10,10,card);
            b.label(p.x,p.y-5,"S"+std::to_string(j+1),10,ink,Face::mono,19,Align::centre);
        }
        if (thermal) {
            const auto& sun=env.sun;
            const auto span=std::hypot(sun[0],sun[1]);
            const auto elevation=std::atan2(sun[2],span)*180/std::numbers::pi;
            constexpr Point centre{698,187};
            const Point ray=Point{float(sun[0]),float(sun[1])}*float(15/std::max(.001,span));
            b.ellipse(centre,17,17,dim);
            b.ellipse(centre,15,15,dark);
            b.rule(centre-ray,centre+ray,gold,2);
            b.ellipse(centre+ray,4,4,gold);
            b.label(672,182,"SUN HEIGHT  "+fixed(elevation,0)+"°",11,gold,Face::mono,227,Align::right);
            b.label(713,465,fixed(low,0)+"°C  TO  "+fixed(high,0)+"°C",12,card,Face::mono,269,Align::right);
        }
        trackReadout(b,w,readings,thermal);
        trackProfile(b,readings,thermal,low,high);
        button({"back-wall","ESC    PIT WALL",VK_ESCAPE},{51,706,171,34},[this]{go("wall");});
        return;
    }
    name(b,51,520,"AIR  "+degrees(env.ambient)+"     TRACK  "+degrees(env.road)+"     RAIN  "+pct(env.rain)+"     WATER  "+pct(env.water),676);
    auto duration=std::max(forecast.laps*forecast.lapSeconds,r.elapsed+1.);
    b.rect({51,552,685,82},field);
    for (int k=0;k<137;++k) {
        auto when=(k+.5)/137*duration;
        float height=73.f*float(forecast.intensity(when));
        if (height>0) b.rect({51.f+k*5,634-height,3.8f,height},0x3e86b4);
        b.rect({51.f+k*5,632-75.f*float(forecast.expectedWater(when)),5,2},teal);
    }
    b.rect({51+float(685*r.elapsed/duration),551,2,85},red);
    b.label(51,653,upper(forecast.outlook(r.elapsed)),12,teal,Face::mono,683);
    b.panel({755,101,472,575});b.rect({755,101,472,47},teal);
    b.label(774,119,"EVENT LOG",11,card,Face::mono,275,Align::left,2);
    int count=int(live.events.size());
    offset=std::clamp(offset,0,std::max(0,count-11));
    b.label(1207,119,std::to_string(count)+" EVENTS",11,card,Face::mono,141,Align::right);
    for (int j=0;j<11 && j+offset<count;++j) {
        auto& event=live.events[size_t(count-1-j-offset)];
        float y=160.f+j*41;
        b.rect({764,y,454,39},j%2?card:field);
        b.label(775,y+13,clockText(event.tick*tickSeconds),10,dim,Face::mono,89);
        b.label(864,y+13,event.driver<6?digits(int(event.driver)+7):"–",11,teal);
        b.label(900,y+12,event.text,12,ink,Face::bold,305);
    }
    button({"newer","NEWER  UP",VK_UP,offset?Style::normal:Style::inactive},{774,623,209,37},[this]{offset=std::max(0,offset-11);});
    button({"older","OLDER  DOWN",VK_DOWN,offset+11<count?Style::normal:Style::inactive},{993,623,216,37},[this]{offset+=11;});
    button({"back-wall","ESC    PIT WALL",VK_ESCAPE},{51,706,171,34},[this]{go("wall");});
    b.label(252,716,"1 – 4   Map layer        Blue   Rain        Green   Surface water        Red   Now",12,dim,Face::mono,948);
}
} // namespace df::ui
