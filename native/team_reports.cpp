#include "gl.hpp"
#include "team_reports.hpp"
#include "pit_desk.hpp"
#include <bit>
#include <cmath>
#include <tuple>

namespace df::ui {
namespace {
using namespace pit;
constexpr std::array pages{"wall-chassis","wall-combustion","wall-ignition"};
constexpr std::array keys{VK_BACK,VK_F9,VK_F12};
constexpr std::array captions{"CHASSIS   BACKSPACE","FUEL + SPARK   F9","IGNITION   F12"};
constexpr std::array materialNames{"Riveted alloy","Aluminium honeycomb","Glass fibre","Carbon fibre"};
constexpr std::array zones{"FRONT BULKHEAD","COCKPIT","REAR BULKHEAD"};

struct Reports {
    std::string origin;
    int selection=0,offset=0,seat=0;
    std::array<int,2> cylinder{-1,-1};
};
Reports& reports(Front& f) {return f.state<Reports>("team reports");}

std::string signedValue(double n,int decimals) {return (n>0?"+":"")+fixed(n,decimals);}

void stat(Board& b,Box row,std::string_view label,std::string value,Colour colour=ink) {
    name(b,row.x,row.y,label,row.w,colour==card?line:dim);
    b.label(row.x,row.y+23,value,17,colour,Face::mono,row.w);
}

Colour severity(double value,double amber=.35,double critical=.75) {
    return value>=critical?0xff795d:value>=amber?gold:mint;
}

void driverCard(Front& f,const Weekend& w,int i,Box col,std::string label) {
    f.b.panel(col);
    f.b.rect({col.x,col.y,col.w,44},teal);
    f.b.label(col.x+15,col.y+12,digits(7+i),19,gold,Face::mono,37);
    f.b.label(col.x+63,col.y+15,upper(w.spec().grid[i].name),15,card,Face::bold,261);
    f.b.label(col.right()-15,col.y+16,upper(label),12,card,Face::mono,242,Align::right);
}

std::string flexAdvice(const Flex& flex) {
    const auto peak=std::ranges::max_element(flex.maxima);
    if (flex.remaining()<300) return "Below the service limit. Replace the tub after the race.";
    if (flex.remaining()<600) return std::string(zones[peak-flex.maxima.begin()])+" / Ease off and inspect the tub.";
    if (*peak>=1 || flex.peak>.65) return "Heavy load at the mounts. Stay off the high kerbs.";
    if (std::abs(flex.fore)>1.3) return flex.fore<0?"Movement under braking.":"Rear bulkhead moving on power.";
    if (std::abs(flex.side)>1.5) return "The chassis is moving through the corners.";
    return "Stable platform.";
}

void strainRig(Board& b,Box area,const std::optional<Flex>& flex) {
    const float twist=flex?std::clamp(float(flex->twist()*21),-33.f,33.f):0.f;
    b.lattice(area,16,line,.12f);
    const Point rearLeft{area.x+17,area.bottom()-20},rearRight{area.right()-17,area.bottom()-20};
    const Point noseLeft{area.x+60,area.y+30-twist},noseRight{area.right()-60,area.y+30+twist};
    b.polygon({rearLeft,noseLeft,noseRight,rearRight},0x154b4d);
    for (int j=0;j<=8;++j) {
        const float t=j/8.f;
        b.rule(rearLeft+(noseLeft-rearLeft)*t,rearRight+(noseRight-rearRight)*t,line,1.f);
        b.rule(rearLeft+(rearRight-rearLeft)*t,noseLeft+(noseRight-noseLeft)*t,line,1.f);
    }
    for (int j=0;j<3;++j) {
        const float t=.15f+(2-j)*.35f;
        b.rule(rearLeft+(noseLeft-rearLeft)*t,rearRight+(noseRight-rearRight)*t,
               flex?severity(flex->maxima[j],.8,1):line,3);
    }
}

void chassis(Front& f,const Weekend& w) {
    for (int i=0;i<2;++i) {
        const auto col=Box{51,157,1178,516}.column(i,2,18);
        const auto& flex=w.race().vehicle(i).flex;
        driverCard(f,w,i,col,flex?materialNames[flex->shell.material]:"Standard chassis");
        const float x=col.x;
        auto& b=f.b;
        b.rect({x,201,col.w,177},dark);
        strainRig(b,{x+18,216,331,146},flex);
        name(b,x+19,218,"TWIST MAGNIFIED",184,line);
        name(b,x+373,214,"PEAK SHARE OF PROOF LOAD",192,line);
        for (int j=0;j<3;++j) {
            const float y=239.f+j*42;
            const double value=flex?flex->maxima[j]:0.;
            const auto colour=flex?severity(value,.8,1):line;
            name(b,x+374,y,zones[j],143,line);
            b.label(col.right()-17,y,flex?pct(value):"—",12,colour,Face::mono,45,Align::right);
            b.meter({x+374,y+17,col.w-391,5},value,colour,0x3a5a5c);
        }
        if (flex) {
            const std::array<std::pair<std::string_view,std::string>,8> readings{{
                {"TWIST",signedValue(flex->twist(),3)+"°"},{"PEAK TWIST",fixed(flex->peak,3)+"°"},
                {"TORQUE",signedValue(flex->torque,0)+" Nm"},{"STIFFNESS",fixed(flex->stiffness(),0)+" Nm/°"},
                {"FORE / AFT",signedValue(flex->fore,2)+" mm"},{"LATERAL",signedValue(flex->side,2)+" mm"},
                {"IMPACT LOSS",pct(flex->shock/1000,2)},{"FATIGUE",pct(flex->fatigue/1000,3)}
            }};
            for (int j=0;j<8;++j) {
                auto area=Box{x+18,396,col.w-36,126}.column(j%2,2,21).row(j/2,4,4);
                name(b,area.x,area.y,readings[j].first,136);
                b.label(area.right(),area.y-1,readings[j].second,13,teal,Face::mono,135,Align::right);
                b.rule({area.x,area.bottom()-3},{area.right(),area.bottom()-3},line);
            }
            name(b,x+18,548,"TUB LIFE",101);
            b.meter({x+125,549,col.w-251,7},flex->remaining()/1000,flex->remaining()<300?red:teal,tint);
            b.label(col.right()-18,542,pct(flex->remaining()/1000,1),18,ink,Face::mono,92,Align::right);
        } else {
            b.title(col.cx(),442,"STANDARD CHASSIS",26,teal,col.w-36,Align::centre);
            b.label(col.cx(),490,"No strain gauges fitted",15,dim,Face::bold,col.w-36,Align::centre);
        }
        b.rect({x,589,col.w,84},dark);
        name(b,x+18,607,"ENGINEER",col.w-36,gold);
        b.label(x+18,634,flex?flexAdvice(*flex):"Fit a built tub in the Materials Lab.",15,card,Face::bold,col.w-36);
    }
}

void combustion(Front& f,const Weekend& w,bool live,bool review) {
    const bool pitDraft=reports(f).origin=="race-plan" && !live;
    const auto next=pitDraft?Run::race:f.plan.run;
    const auto role=factory::SessionRole(next);
    const bool timed=live?w.report().run!=Run::race:next!=Run::race;
    auto& b=f.b;
    for (int i=0;i<2;++i) {
        const auto col=Box{51,157,1178,474}.column(i,2,18);
        const Powertrain* engine=live || review?&w.race().vehicle(i).engine:nullptr;
        const auto fitted=factory::fit(w.fitted(),i,role);
        const auto& spec=engine?engine->spec:fitted.spec;
        const auto& setup=engine?engine->setup():fitted.engine;
        const auto tune=setup.tune;
        const auto trims=engine?std::array{setup.mixtureTrim,setup.ignitionTrim}:w.combustionTrims(i);
        const int map=engine?setup.fuelMap:timed?1:pitDraft?room(f).draft.mixtures[i]:f.plan.strategy.mixtures[i];
        const double fuel=engine?engine->state.fuel:1.;
        const double rpm=engine?std::max(0.,w.race().cars[i].rpm):.9*spec.redlineRpm;
        const double load=engine?rpm>0 && fuel>0?engine->state.throttle:0.:1.;
        const double boost=engine?engine->boost():spec.turbo?spec.turbo->boost*(map==0?.65:1.):0.;
        auto point=solveCombustion(rpm,spec.redlineRpm,load,boost,engine?engine->state.cooling.coolant:90.,
                                  map,tune.mixture+trims[0],tune.ignition+trims[1],tune.compression);
        if (engine) {
            const double starvation=engine->state.delivery.starvation;
            const double supplied=1.-starvation;
            if (supplied>0.) point.afr/=supplied;
            point.knock=std::max(point.knock,engine->state.ignition.knock);
            point.fuel*=supplied;
            point.power*=supplied;
            point.heat*=supplied*(1.+1.48*starvation);
        }
        driverCard(f,w,i,col,std::string(spec.engine.name));
        const float x=col.x;
        b.rect({x,201,col.w,153},dark);
        b.label(x+17,215,std::to_string(point.rpm)+" RPM     LOAD "+pct(point.load)+"     BOOST "+fixed(point.boost,2)+" BAR",
                13,mint,Face::mono,col.w-34);
        b.rule({x+17,240},{col.right()-17,240},line);
        auto fields=Box{x+17,254,col.w-34,87};
        auto cell=fields.column(0,3,17);
        stat(b,cell,"AIR / FUEL",point.fuel>0 && fuel>0?fixed(point.afr,2)+":1":"NO FUEL",card);
        b.meter({cell.x,316,cell.w,4},(point.afr-9)/10,gold,0x3a5a5c);
        const float reference=cell.x+cell.w*.57f;
        b.rule({reference,322},{reference,326},line);
        b.label(cell.x,329,"RICH",10,line,Face::mono,45);
        b.label(reference,329,"14.7",10,line,Face::mono,45,Align::centre);
        b.label(cell.right(),329,"LEAN",10,line,Face::mono,45,Align::right);
        cell=fields.column(1,3,17);
        stat(b,cell,"IGNITION  /  BTDC",fixed(point.advance,1)+"°",card);
        b.label(cell.x,315,"TARGET  "+fixed(point.target,1)+"°",13,gold,Face::mono,cell.w);
        cell=fields.column(2,3,17);
        const auto knock=severity(point.knock,.15,.30);
        b.label(cell.x,254,"EFFICIENCY",11,line,Face::mono,99);
        b.label(cell.right(),254,pct(point.efficiency),12,card,Face::mono,51,Align::right);
        b.meter({cell.x,275,cell.w,5},point.efficiency,mint,0x3a5a5c);
        b.label(cell.x,297,"KNOCK INDEX",11,line,Face::mono,105);
        b.label(cell.right(),297,fixed(point.knock*100,0)+"/100",12,knock,Face::mono,57,Align::right);
        b.meter({cell.x,318,cell.w,5},point.knock,knock,0x3a5a5c);

        const std::array effects{point.power,point.fuel,point.heat,point.wear};
        constexpr std::array effectNames{"POWER","FUEL BURN","HEAT LOAD","ENGINE WEAR"};
        for (int j=0;j<4;++j) {
            cell=Box{x+17,375,col.w-34,56}.column(j,4,13);
            const double delta=100*(effects[j]-1.);
            stat(b,cell,effectNames[j],signedValue(delta,1)+"%",std::abs(delta)<.05?ink:(j==0?delta>0:delta<0)?teal:red);
        }
        const auto id=std::to_string(i);
        const bool editable=!review && w.combustionTrimAvailable(i);
        name(b,x+17,458,"FUEL MAP",112);
        for (int j=0;j<3;++j) f.button({"comb-map-"+id+"-"+std::to_string(j),std::string(blend[j]),0,
                                       j==map?Style::selected:editable && !timed?Style::soft:Style::inactive},
            Box{x+120,446,col.w-137,36}.column(j,3,6),[&f,i,j,live,pitDraft,editable,timed,trims] {
                if (!editable || timed) return;
                if (live) f.recording->order(i,OrderField::mixture,j);
                else if (pitDraft) {
                    room(f).draft.mixtures[i]=j;
                    room(f).changed[i]=true;
                    return;
                } else {
                    f.plan.strategy.mixtures[i]=j;
                    f.recording->act(C::combustionTrim,i,Json::array({trims[0],trims[1]}));
                }
                f.commitEvent(false);
            });
        const std::array<float,3> centres{x+190,x+344,x+507};
        for (int j=0;j<3;++j) b.label(centres[j],504,std::array{"SPEC","WEEKEND TRIM","TOTAL"}[j],11,dim,Face::mono,147,Align::centre);
        for (int j=0;j<2;++j) {
            const float y=527.f+j*46;
            const int step=j?2:3;
            const int drawing=j?tune.ignition:tune.mixture;
            const std::string unit=j?"°":"%";
            name(b,x+17,y+13,j?"IGNITION":"MIXTURE",116);
            for (int k=0;k<3;++k) {
                const int n=std::array{drawing,trims[j],drawing+trims[j]}[k];
                b.label(centres[k],y+11,signedValue(n*step,0)+unit,16,k==1?teal:ink,Face::mono,61,Align::centre);
            }
            for (int d:{-1,1}) {
                const int value=trims[j]+d;
                const auto name=std::string("comb-")+(j?"ignition-":"mixture-")+id+(d<0?"-down":"-up");
                f.button({name,signedValue(d*step,0)+unit,0,editable && value>=-2 && value<=2?Style::soft:Style::inactive},
                         {x+(d<0?247.f:394.f),y,49,36},[&f,i,j,value,trims] {
                             auto newTrims=trims;
                             newTrims[j]=value;
                             f.recording->act(C::combustionTrim,i,Json::array({newTrims[0],newTrims[1]}));
                             f.commitEvent(false);
                         });
            }
        }
    }
    b.rect({51,645,1178,32},dark);
    b.label(70,655,"CHANGES FROM EACH CAR'S SELECTED FUEL MAP",11,line,Face::mono,480);
    b.label(1210,655,"CUSTOM FILL TARGETS CAN BE RESIZED ON THE STRATEGY SHEET",11,mint,Face::mono,631,Align::right);
}

void bookIgnitionWork(Front& f,int i,Work work) {
    f.openWall("race-plan");
    f.seat=i;
    auto& desk=room(f);
    if (desk.draft.plans[i].empty()) {
        f.addStop(true);
        auto& first=desk.draft.plans[i].front();
        first.compound.reset();
        first.fuel=0;
    }
    auto& jobs=desk.draft.plans[i].at(desk.stop(i)).repairs;
    if (!jobs.test(unsigned(Work::engine))) jobs.set(unsigned(work));
    desk.changed[i]=true;
}

int preferredPlug(const IgnitionState& unit,int count) {
    auto rank=[&](int i) {
        const auto& plug=unit.plugs[i];
        return std::tuple{bool(unit.cutMask&(1u<<i)),std::max({plug.wear,plug.fouling,plug.damage}),plug.misses};
    };
    int selected=0;
    for (int i=1;i<count;++i) if (rank(i)>rank(selected)) selected=i;
    return selected;
}

void garageIgnitionControls(Front& f,int seat,Box col,const factory::IgnitionWorkshop& workshop) {
    constexpr std::array ids{"cold","standard","hot","plugs","electrics"};
    constexpr std::array labels{"COLD","STD","HOT","FIT PLUGS","RENEW ELECTRICS"};
    const auto row=Box{col.x+17,606,col.w-34,35};
    for (int j=0;j<5;++j) {
        auto area=j<3?Box{row.x,row.y,216,row.h}.column(j,3,4):
            Box{row.x+226,row.y,row.w-226,row.h}.column(j-3,2,7);
        const auto style=j<3 && workshop.engine.plugGrade==j?Style::selected:
            workshop.allowed[j]?Style::soft:Style::inactive;
        f.button({"spark-"+std::string(ids[j])+"-"+std::to_string(seat),labels[j],0,style},area,[&f,seat,j,allowed=workshop.allowed[j]] {
            if (!allowed) return;
            f.recording->act(C::ignitionWorkshop,seat,j);
            f.commitEvent(false);
        });
    }
    name(f.b,row.x,648,"GRADE OR PLUGS £300 / 10 MIN",216);
    name(f.b,row.x+226,648,"£300 / 10 MIN",128);
    name(f.b,row.x+390,648,"£900 / 20 MIN",150);
}

void retireCarOrder(Front& f,int seat) {
    f.confirm("Retire car "+digits(seat+7)+" from this race?","RETIRE CAR",[&f,seat] {
        auto& record=*f.recording;
        if (!record.act(C::retireTeamCar,seat)) return;
        if (record.view.focus==seat) {
            const auto& cars=record.weekend().race().cars;
            auto next=std::ranges::find_if(cars,[](const Car& car){return !car.retired && !car.finished;});
            if (next!=cars.end()) record.view.focus=int(next-cars.begin());
        }
        f.commitEvent(false);
        f.notify("Car "+digits(seat+7)+" retired by the team.");
    });
}

void ignition(Front& f,const Weekend& w,bool live,bool review) {
    auto& b=f.b;
    const auto role=factory::SessionRole(f.plan.run);
    auto& picked=reports(f).cylinder;
    for (int i=0;i<2;++i) {
        const auto col=Box{51,157,1178,516}.column(i,2,18);
        const Powertrain* engine=live || review?&w.race().vehicle(i).engine:nullptr;
        const auto fitted=factory::fit(w.fitted(),i,role);
        const auto reserve=factory::startingEngine(w.fitted(),i,role);
        const auto workshop=engine?std::nullopt:factory::inspectIgnitionWorkshop(w.fitted(),i,w.started()?&w.race():nullptr);
        const auto& spec=engine?engine->spec:fitted.spec;
        const int count=spec.engine.cylinders;
        const auto stored=workshop?&workshop->engine:reserve?&*reserve:nullptr;
        const bool compatible=stored && stored->cylinders==count;
        const auto unit=engine?engine->state.ignition:compatible?stored->ignition:IgnitionState{};
        const auto grade=engine?engine->setup().plugGrade:compatible?stored->plugGrade:1;
        const int selected=picked[i]>=0 && picked[i]<count?picked[i]:preferredPlug(unit,count);
        const auto& plug=unit.plugs[selected];
        const bool cut=unit.cutMask&(1u<<selected);
        driverCard(f,w,i,col,std::string(spec.engine.name));
        const float x=col.x;
        b.rect({x,201,col.w,85},dark);
        constexpr std::array warnings{"FIRING","MISFIRE","DETONATION","PRE-IGNITION"};
        const bool retired=engine && w.race().cars[i].retired;
        const auto signal=std::array{mint,gold,0xff795du,0xff795du}[unit.warning];
        b.label(x+17,224,retired?"RETIRED":workshop?workshop->serial:warnings[unit.warning],18,
                retired?gold:signal,Face::mono,179);
        b.label(x+17,255,std::string(std::array{"COLD","STANDARD","HOT"}[grade])+" PLUGS",12,line,Face::mono,201);
        if (workshop) {
            b.label(col.right()-17,226,"SHARED WORKSHOP",13,card,Face::mono,265,Align::right);
            b.label(col.right()-17,255,"£"+std::to_string(workshop->funds)+"   /   "+std::to_string(workshop->minutes)+" MIN",
                    12,mint,Face::mono,265,Align::right);
        } else if (retired) {
            b.label(col.right()-17,226,upper(w.race().live()->entries[i].reason),13,card,Face::mono,265,Align::right);
        } else {
            b.label(col.right()-17,226,std::to_string(count-std::popcount(unit.cutMask))+" / "+std::to_string(count)+" CYLINDERS FIRING",
                    13,card,Face::mono,259,Align::right);
            b.meter({col.right()-251,255,234,5},unit.power,mint,0x3a5a5c);
        }
        const int columns=count<=8?count:(count+1)/2;
        const int rows=count<=8?1:2;
        for (int j=0;j<count;++j) {
            auto cell=Box{x+16,313,col.w-32,73}.column(j%columns,columns,5).row(j/columns,rows,5);
            const auto id="spark-cylinder-"+std::to_string(i)+"-"+std::to_string(j+1);
            const bool hot=b.link(id,cell,0,"Inspect cylinder "+std::to_string(j+1));
            f.actions[id]=[&picked,i,j]{picked[i]=j;};
            const auto& spark=unit.plugs[j];
            const bool missing=unit.cutMask&(1u<<j);
            const auto colour=missing?0xff795d:severity(std::max({spark.wear,spark.fouling,spark.damage}));
            b.rect(cell,j==selected || hot?0x275053:dark);
            b.border(cell,hot?card:j==selected?colour:dim);
            b.label(cell.cx(),cell.cy()-9,digits(j+1),15,colour,Face::mono,cell.w-9,Align::centre);
            b.rect({cell.x+3,cell.bottom()-5,cell.w-6,2},colour);
        }
        name(b,x+17,297,"SELECT A CYLINDER",col.w-34);
        b.label(x+17,413,"CYLINDER "+digits(selected+1)+(cut?"  /  MISSED STROKE":""),18,cut?red:ink,Face::bold,col.w-34);
        const auto temperature=engine?plug.temperature:280.;
        const std::array<std::pair<std::string_view,std::string>,5> fields{{{"TIP TEMP",fixed(temperature,0)+" °C"},{"WEAR",pct(plug.wear,1)},
                                {"CARBON",pct(plug.fouling,1)},{"MISSED FIRINGS",std::to_string(plug.misses)},
                                {"BORE DAMAGE",pct(plug.damage,1)}}};
        for (int j=0;j<5;++j) stat(b,Box{x+17,457,col.w-34,65}.column(j,5,10),fields[j].first,fields[j].second);
        b.rule({x+17,518},{col.right()-17,518},line);
        for (int j=0;j<3;++j) {
            const auto wear=std::array{unit.coil,unit.distributor,unit.wiring}[j];
            stat(b,Box{x+17,538,col.w-34,60}.column(j,3,16),std::array{"COIL WEAR","DISTRIBUTOR WEAR","WIRING WEAR"}[j],pct(wear,1),wear>=.75?red:ink);
        }
        if (workshop) garageIgnitionControls(f,i,col,*workshop);
        else if (live && w.report().run==Run::race) {
            const bool failures=w.race().vehicle(i).engine.setup().failures;
            const bool enabled=failures && w.combustionTrimAvailable(i) && !w.report().winner && !w.pits().visits[i] &&
                w.pits().nextLap(i)+(w.pits().mapped() && w.pits().eta(w.race(),i)<=0)<w.spec().laps;
            for (int j=0;j<2;++j) {
                f.button({std::string(j?"spark-electrics-":"spark-plugs-")+std::to_string(i),
                          j?"BOOK ELECTRICS   +10 S":"BOOK PLUGS   +6 S",0,enabled?Style::soft:Style::inactive},
                         Box{x+17,613,col.w-34,40}.column(j,3,9),[&f,i,j]{bookIgnitionWork(f,i,j?Work::electrics:Work::plugs);});
            }
            f.button({"spark-retire-"+std::to_string(i),"RETIRE CAR",0,w.canRetireCar(i)?Style::soft:Style::inactive},
                     Box{x+17,613,col.w-34,40}.column(2,3,9),[&f,i]{retireCarOrder(f,i);});
        }
    }
}
} // namespace

bool hasStrainGauges(const Weekend& w) {
    return w.started() && (w.race().vehicle(0).flex || w.race().vehicle(1).flex);
}
std::string chassisCaption(const Weekend& w,int focus) {
    const auto& flex=w.race().vehicle(focus).flex;
    return flex?"FLEX "+signedValue(flex->twist(),2)+"°   BACKSPACE":"CHASSIS   BACKSPACE";
}
void openTeamReport(Front& f,TeamReport report) {
    if (std::ranges::find(pages,f.page)==pages.end()) {
        auto& state=reports(f);
        state.origin=f.page;state.selection=f.selection;state.offset=f.offset;state.seat=f.seat;
    }
    f.held.fill(false);
    f.go(pages[int(report)]);
}
void teamReportLink(Front& f,TeamReport report,Box bounds,std::string caption) {
    const int i=int(report);
    if (report==TeamReport::chassis && !hasStrainGauges(f.recording->weekend())) return;
    auto call=[&f,report]{openTeamReport(f,report);};
    const auto id="report-"+std::string(pages[i]);
    if (bounds.w>0) f.button({id,caption.empty()?captions[i]:std::move(caption),keys[i],Style::soft},bounds,std::move(call));
    else {f.b.link(id,{},keys[i]);f.actions[id]=std::move(call);}
}
bool teamReportPage(Front& f) {
    const auto page=std::ranges::find(pages,f.page);
    if (page==pages.end()) return false;
    const auto report=TeamReport(page-pages.begin());
    const auto& w=f.recording->weekend();
    const bool live=w.started() && !w.done(),review=reports(f).origin=="result";
    const auto title=std::array{"CHASSIS FLEX","FUEL + SPARK","IGNITION"}[int(report)];
    const std::string phase=live?"PAUSED   /   "+clockText(w.race().elapsed):review?"CLASSIFIED":
        report==TeamReport::combustion?"90% REDLINE   /   FULL LOAD":"FITTED ENGINE";
    top(f.b,w,title,phase);
    f.b.title(51,106,title,36,ink,591);
    if (live || review) f.b.label(1228,120,upper(runNames[int(w.report().run)]),13,teal,Face::mono,415,Align::right);
    else f.b.label(1228,120,upper(runNames[int(reports(f).origin=="race-plan"?Run::race:f.plan.run)]),13,teal,Face::mono,415,Align::right);

    switch (report) {
        case TeamReport::chassis: chassis(f,w);break;
        case TeamReport::combustion: combustion(f,w,live,review);break;
        case TeamReport::ignition: ignition(f,w,live,review);break;
    }
    auto back=[&f]{
        const auto& state=reports(f);
        f.held.fill(false);
        f.go(state.origin);
        f.selection=state.selection;f.offset=state.offset;f.seat=state.seat;
    };
    f.button({"close-report","BACK   ESC",VK_ESCAPE,Style::soft},{51,707,182,33},back);
    f.b.link("toggle-report",{},keys[int(report)]);f.actions["toggle-report"]=std::move(back);
    if (report!=TeamReport::combustion) teamReportLink(f,TeamReport::combustion,{686,707,170,33});
    if (report!=TeamReport::ignition) teamReportLink(f,TeamReport::ignition,{866,707,149,33});
    if (report!=TeamReport::chassis && (live || review)) teamReportLink(f,TeamReport::chassis,{1025,707,202,33});
    return true;
}
} // namespace df::ui
