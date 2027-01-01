#include "gl.hpp"
#include "equipment.hpp"
#include "equipment_ui.hpp"
#include "pit_desk.hpp"
#include "team_reports.hpp"
#include "works_ui.hpp"
#include <cmath>

namespace df::ui {
using namespace pit;
namespace {
bool timed(const ControlRoom& d,const Front& f) {
    return !d.live && d.from!="race-plan" && f.plan.run!=Run::race;
}
int plannedSet(const ControlRoom& d,const Front& f,int driver) {
    auto& w=f.recording->weekend();
    auto& sheet=d.draft.plans[driver];
    if (timed(d,f)) {
        int compound=f.plan.tyre[driver];
        if (compound<0) compound=f.timedRain?3:f.plan.run==Run::qualifying?2:1;
        return w.stock().choose(driver,TyreCompound(compound),f.plan.run,f.plan.set[driver],{},
                                f.plan.run==Run::qualifying?4:f.plan.laps+1);
    }
    if (sheet.empty()) return -1;
    return resolveSets(w.stock(),driver,sheet,w.spec().laps,false).at(d.stop(driver));
}
void tread(Board& b,Box box,const WheelTyreState& wheel,bool wet,bool rear) {
    float half=rear?39.f:34.f;
    float mid=box.cx();
    for (int j=-18;j<=18;++j) {
        float f=j/18.f,crown=std::sqrt(std::max(0.f,1-f*f));
        float rounding=11.f*(1-crown);
        float width=2*half/37.f;
        b.rect({mid+width*(j-.5f),box.y+rounding,width+.3f,box.h-2*rounding},
               mix(0x0a0d11,0x505656,crown*(.35f+.19f*(1-f))));
    }
    for (int j=0;j<3;++j) {
        float lane=mid+(j-1)*half*.54f;
        auto& patch=wheel.tread[j];
        if (patch.wear>.001) b.rect({lane-half*.255f,box.y+6,half*.51f,box.h-12},patch.wear>.7?red:line,float(std::min(.7,patch.wear)));
        if (j!=0) for (float y=box.y+7;y<box.bottom()-5;y+=6)
            b.rect({lane-half*.27f,y,1.1f,2},line);
    }
    if (wet) for (float y=box.y+10;y<box.bottom()-5;y+=10)
        for (float s:{-1.f,1.f}) b.rule({mid+3*s,y},{mid+s*(half-5),y-6},dark,2.3f);
    if (wheel.punctured || wheel.leak>0) {
        b.rule({mid-18,box.cy()-15},{mid+18,box.cy()+15},red,4);
        b.rule({mid+18,box.cy()-15},{mid-18,box.cy()+15},red,4);
    }
}

constexpr std::array equipmentLabels{"FUEL   F1","COOLING   F6","OIL   F7","ELECTRICS   F10","HYDRAULICS   F11"};
constexpr std::array equipmentKeys{VK_F1,VK_F6,VK_F7,VK_F10,VK_F11};

void openEquipment(Front& f,int page) {
    if (!f.selection || f.page!="run-setup") f.backPage=f.page;
    if (f.page!="run-setup") f.openWall("run-setup");
    f.selection=page;
}

void equipmentBoard(Front& f) {
    using equipment::Setting;
    const auto& w=f.recording->weekend();
    const bool editable=w.canEditSetup();
    const bool modes=(!w.started() || w.done()) && !w.complete();
    const int tab=f.selection-1;
    top(f.b,w,"GARAGE EQUIPMENT",upper(runNames[int(f.plan.run)]));
    for (int n=0;n<int(equipmentLabels.size());++n)
        f.select("equipment-tab"+std::to_string(n),Box{51,101,1175,49}.column(n,5,7),equipmentLabels[n],
                 equipmentKeys[n],tab==n,[&f,n]{f.selection=n+1;});
    constexpr std::array sizeNames{"SMALL","STANDARD","LARGE"};
    for (int i=0;i<2;++i) {
        const float x=51.f+594*i;
        const auto car=factory::fit(w.fitted(),i,factory::SessionRole(f.plan.run));
        const auto& setup=car.engine;
        f.b.panel({x,174,581,490});
        f.b.rect({x,174,581,68},dark);
        f.b.title(x+17,194,digits(w.spec().grid[i].carNumber),28,gold,71);
        f.b.label(x+83,199,upper(w.spec().grid[i].name),16,card,Face::bold,461);
        auto set=[&f,i](Setting setting,int value) {
            f.recording->act(C::equipment,i,Json::array({int(setting),value}));
            f.commitEvent(false);
        };
        auto options=[&](std::string_view key,std::string_view title,float y,const auto& labels,
                         Setting setting,int current,bool available) {
            name(f.b,x+17,y,title,541);
            for (int k=0;k<int(labels.size());++k)
                f.button({"equipment-"+std::string(key)+"-"+std::to_string(i)+"-"+std::to_string(k),labels[k],0,
                          available?(k==current?Style::selected:Style::soft):Style::inactive},
                         Box{x+17,y+23,547,41}.column(k,int(labels.size()),5),[set,setting,k]{set(setting,k);});
            if (!available) f.b.label(x+565,y,labels.at(current),12,teal,Face::bold,202,Align::right);
        };
        auto range=[&](std::string key,std::string_view title,float y,Setting setting,int value,
                       int low,int high,int step,std::string_view unit) {
            name(f.b,x+17,y,title,335);
            const Box row{x+17,y+23,547,41};
            for (int direction:{-1,1}) {
                const auto next=value+direction*step;
                f.button({key+std::to_string(i)+(direction>0?"+":"-"),direction>0?"+":"−",0,
                          editable && next>=low && next<=high?Style::soft:Style::inactive},
                         {direction<0?row.x:row.right()-68,row.y,68,row.h},[set,setting,next]{set(setting,next);});
            }
            f.b.label(row.cx(),row.y+10,std::to_string(value)+std::string(unit),17,ink,Face::bold,249,Align::centre);
        };
        auto reading=[&](int lane,float y,std::string_view label,std::string value) {
            const auto box=Box{x+17,y,547,69}.column(lane,3,7);
            f.b.rect(box,field);
            name(f.b,box.x+11,box.y+10,label,box.w-21);
            f.b.label(box.x+11,box.y+34,value,16,ink,Face::bold,box.w-21);
        };
        const int year=car.spec.year;
        auto state=[&](std::string_view key) {
            const auto* row=equipment::row(w.fitted().setup,key,i);
            return row?*row:equipment::stock(key,year);
        };
        if (tab==0) {
            options("tank","TANK PICKUP",273,std::array{"PLAIN","BAFFLED","COLLECTOR"},Setting::tank,setup.tank,editable);
            options("pump","PUMP SELECTION",361,std::array{"MAIN","AUTO","RESERVE"},Setting::pumpMode,setup.pumpMode,modes);
            const auto fuel=state("fuel_setup");
            reading(0,477,"MAIN PUMP WEAR",pct(fuel.at(2).as_number(),1));
            reading(1,477,"RESERVE PUMP WEAR",pct(fuel.at(3).as_number(),1));
        } else if (tab==1) {
            options("radiator","RADIATOR",273,sizeNames,Setting::radiator,setup.cooling.radiator,editable);
            range("equipment-opening-","DUCT OPENING",361,Setting::opening,setup.cooling.opening,40,100,5,"%");
            options("cooler","OIL COOLER",449,sizeNames,Setting::oilCooler,setup.cooling.oil,editable);
        } else if (tab==2) {
            options("oil-grade","OIL GRADE",264,std::array{"LIGHT","MEDIUM","HEAVY"},Setting::oilGrade,setup.oil.grade,editable);
            range("equipment-oil-capacity-","RESERVOIR FILL",346,Setting::oilCapacity,setup.oil.capacity,8,12,1," L");
            options("feed","FEED PUMP",428,sizeNames,Setting::oilPump,setup.oil.pump,editable);
            options("scavenge","SCAVENGE PUMP",510,std::array{"BASIC","STANDARD","HIGH FLOW"},Setting::scavenge,setup.oil.scavenge,editable);
        } else if (tab==3) {
            options("battery","BATTERY",273,std::array{"LIGHT","STANDARD","ENDURANCE"},Setting::battery,setup.batterySize,editable);
            options("electrical","CHARGING MODE",361,std::array{"NORMAL","SAVE","ISOLATE"},Setting::electrical,setup.electricalMode,modes);
            const auto electrical=state("electrical_setup");
            reading(0,477,"BATTERY CAPACITY",std::to_string(std::array{8,14,20}.at(setup.batterySize))+" Ah");
            reading(1,477,"BATTERY HEALTH",pct(electrical.at(2).as_number(),1));
            reading(2,477,"ALTERNATOR WEAR",pct(electrical.at(3).as_number(),1));
        } else {
            if (year>=1986)
                options("hydraulic","SUPPLY MODE",273,std::array{"NORMAL","CONSERVE","ISOLATE"},Setting::hydraulics,setup.hydraulicMode,modes);
            else options("hydraulic","CIRCUIT MODE",273,std::array{"NORMAL","CONSERVE"},Setting::hydraulics,setup.hydraulicMode,modes);
            const auto hydraulic=state("hydraulic_setup");
            reading(0,381,"SUPPLY FLUID",pct(hydraulic.at(1).as_number(),1));
            reading(1,381,"FRONT BRAKE FLUID",pct(hydraulic.at(6).as_number(),1));
            reading(2,381,"REAR BRAKE FLUID",pct(hydraulic.at(7).as_number(),1));
            reading(0,471,"CONTAMINATION",pct(hydraulic.at(5).as_number(),1));
            reading(1,471,"SUPPLY LEAK",pct(hydraulic.at(2).as_number(),1));
            if (year>=1986) reading(2,471,"PUMP WEAR",pct(hydraulic.at(3).as_number(),1));
        }
    }
    const std::array<std::string_view,5> notes{
        "Baffles and collectors improve fuel pickup through long corners.",
        "Larger cores and wider ducts shed more heat and add aerodynamic drag.",
        "Oil fill and pump sizes affect pressure and help control oil surge.",
        "Batteries recharge between runs. Changing size installs a fresh pack.",
        "The front and rear brake circuits operate independently of the supply."
    };
    f.b.label(51,675,notes.at(tab),13,dim,Face::body,1100);
    if (!editable) f.b.label(254,713,"QUALIFYING COMPLETE   /   HARDWARE LOCKED",12,teal,Face::mono,697);
    f.button({"equipment-back",f.backPage=="weekend"?"ESC   WEEKEND":"ESC   RUN SETUP",VK_ESCAPE,Style::soft},
             {51,699,186,42},[&f]{f.go(f.backPage=="weekend"?"weekend":"run-setup");});
}
} // namespace

void equipmentGarageKeys(Front& f) {
    if (!f.recording || f.recording->weekend().spec().kind!=career::SessionKind::Championship) return;
    for (int index=0;index<int(equipmentKeys.size());++index) {
        const auto id="equipment-shortcut"+std::to_string(index);
        f.b.link(id,{},equipmentKeys[index]);
        f.actions[id]=[&f,index]{openEquipment(f,index+1);};
    }
}

void ControlRoom::prepareStore(Front& f,std::string parent) {
    from=std::move(parent);
    for (int i=0;i<2;++i) store[i]=std::max(0,plannedSet(*this,f,i));
    f.go("run-tyres");
}
void ControlRoom::chooseSet(Front& f,int id) {
    int car=f.seat;
    auto& w=f.recording->weekend();
    if (timed(*this,f)) {
        if (id>=0) {
            if (!w.stock().sets[car].at(id).available(f.plan.run)) throw std::invalid_argument("Free the set for this session first.");
            f.plan.tyre[car]=int(compoundOf(id));
        }
        f.plan.set[car]=id;
    } else {
        auto& rows=draft.plans[car];
        if (rows.empty()) throw std::invalid_argument("Add a stop before choosing a set.");
        auto before=rows;
        auto& row=rows.at(stop(car));
        row.set=id;
        if (id>=0) row.compound=compoundOf(id);
        try {resolveSets(w.stock(),car,rows,w.spec().laps,true);}
        catch (...) {rows=std::move(before);throw;}
        changed[car]=true;
        if (from=="weekend") f.plan.strategy.plans[car]=rows;
    }
    f.go(from);
}
void Front::storeTyres() {
    auto& d=room(*this);
    auto& w=recording->weekend();
    auto& stock=w.stock();
    bool run=timed(d,*this);
    auto driver=seat;
    auto tyre=d.store[seat];
    auto compound=compoundOf(tyre);
    bool fitted=stock.fitted[seat]==tyre;
    auto current=fitted&&w.started()?stock.current(seat,w.race().vehicle(seat).wheels):stock.sets[seat][tyre];
    auto booked=plannedSet(d,*this,seat);
    bool usable=!fitted && current.available(run?plan.run:Run::race) && (run || !d.draft.plans[seat].empty());
    b.header(upper(w.spec().grid[0].teamName)+"    /    WEEKEND ALLOCATION",w.spec().year,upper(readable(w.spec().track)),false);
    b.title(51,103,"TYRE STORE",38,ink,284);
    d.drivers(*this,{354,99,513,49},'7');
    b.label(1221,117,run?upper(runNames[int(plan.run)]):d.live?"PIT STOCK":"STARTING GRID",14,red,Face::mono,319,Align::right);
    b.rect({51,164,677,37},ink);
    for (auto [x,title]:{std::pair{68,"SET"},{130,"COMPOUND"},{276,"LAPS"},{352,"LIFE LEFT"},{499,"CYCLES"},{582,"STATUS"}})
        name(b,float(x),177,title,136,paper);
    for (int i=0;i<13;++i) {
        auto& unit=stock.sets[seat][i];auto kind=compoundOf(i);
        bool on=stock.fitted[seat]==i;
        auto stored=on && w.started()?stock.current(seat,w.race().vehicle(seat).wheels):unit;
        auto status=on?"ON CAR":!stored.damage().empty()?upper(stored.damage()):booked==i?"PLANNED":
            unit.reserve==Run::race?"RACE HOLD":unit.reserve==Run::qualifying?"QUALIFY":upper(unit.status());
        auto id="serial"+std::to_string(i);
        float y=201.f+i*34;
        bool hot=b.link(id,{51,y,677,34});
        actions[id]=[&d,i,driver]{d.store[driver]=i;};
        b.rect({51,y,677,34},i==tyre?field:hot?tint:paper);
        if (i==tyre) b.rect({51,y,4,34},teal);
        b.label(68,y+10,setCodes[i],13,ink);
        badge(b,{142,y+16},kind);
        b.label(163,y+10,compoundNames[int(kind)],12,ink,Face::bold,104);
        b.label(321,y+10,fixed(stored.age),12,ink,Face::mono,61,Align::right);
        b.meter({351,y+13,73,8},stored.life(),stored.life()>.25?teal:red,tint);
        b.label(477,y+10,pct(stored.life()),12,ink,Face::mono,50,Align::right);
        b.label(528,y+10,std::to_string(stored.cycles),12,dim,Face::mono,63,Align::centre);
        b.label(582,y+11,status,11,unit.damage().empty()?i==booked?teal:dim:red,Face::mono,140);
        b.rect({51,y+33,677,1},line);
    }
    for (int sign:{-1,1}) {
        std::string id=sign<0?"prev-tyre":"next-tyre";
        b.link(id,{},sign<0?VK_UP:VK_DOWN);
        actions[id]=[&d,driver,sign] {auto& i=d.store[driver];i=(i+13+sign)%13;};
    }
    b.rect({758,164,478,423},dark);b.rect({758,164,478,51},teal);
    b.title(776,177,setCodes[tyre],24,card,90);
    b.label(870,185,type[int(compound)],12,mint);
    b.label(1217,184,upper(current.status()),12,gold,Face::mono,165,Align::right);
    b.title(775,241,fixed(current.km),23,card,87);
    name(b,775,277,"KM RUN",84,line);
    for (int i=0;i<4;++i) {
        auto& unit=current.tyres[i];
        float x=913.f+87*i;
        tread(b,{x-42,224,84,97},unit,compound==TyreCompound::wet,i>=2);
        b.label(x,335,corner[i],11,mint,Face::mono,73,Align::centre);
        for (int j=0;j<3;++j) b.label(x,361.f+j*24,pct(unit.tread[j].wear,1),11,card,Face::mono,81,Align::centre);
        b.label(x,438,fixed(unit.cold),12,mint,Face::mono,76,Align::centre);
    }
    for (auto [y,heading]:{std::pair{335,"WEAR"},{361,"INNER"},{385,"MIDDLE"},{409,"OUTER"},{438,"COLD PSI"}})
        name(b,775,float(y),heading,92,0xacbfba);
    for (float y:{353.f,429.f,462.f,520.f}) b.rect({775,y,444,1},dim);
    double grain=0,blister=0,spot=0,risk=0;
    for (auto& tire:current.tyres) {
        spot=std::max(spot,tire.spot);risk=std::max(risk,tire.risk);
        for (auto& t:tire.tread) {grain=std::max(grain,t.grain);blister=std::max(blister,t.blister);}
    }
    float x=775;
    for (auto [tag,v]:{std::pair{"GRAIN",grain},{"BLISTER",blister},{"FLAT SPOT",spot},{"CASING",risk}}) {
        name(b,x,475,tag,108,0xacbfba);b.label(x,497,pct(v),12,card);x+=113;
    }
    b.label(775,537,current.history.empty()?"UNUSED SET":"LAST RUN   /   "+upper(runNames[int(current.history.back())]),12,mint);
    b.label(775,559,current.damage().empty()?"Life is limited by the most worn tread section.":"Remove this set from the running plan.",13,card,Face::body,439);
    if (!d.live) for (int j=0;j<3;++j) select("reserve"+std::to_string(j),Box{774,600,448,38}.column(j,3,6),
        std::array{"FREE   F","QUALIFY   Q","RACE   R"}[j],std::array{'F','Q','R'}[j],current.reserve==Run(j),
        [this,j,driver,tyre]{recording->act(C::reserve,driver,Json::array({tyre,j}));});
    else b.label(775,612,"Sets in use cannot be booked for another stop.",12,dim,Face::mono,455);
    b.rect({22,655,1236,1},ink);
    button({"close-store","CLOSE    ESC",VK_ESCAPE},{51,671,166,52},[this,&d]{go(d.from);});
    button({"auto-set","AUTO    A",'A',run||!d.draft.plans[seat].empty()?Style::soft:Style::inactive},
           {228,671,161,52},[this,&d]{d.chooseSet(*this,-1);});
    name(b,410,677,"7 / 8   CAR     UP / DOWN   SET     PLAN   "+(booked<0?std::string("—"):std::string(setCodes[booked])),491);
    b.label(410,705,d.live?"Select a set for the highlighted stop.":"Holds apply immediately. Enter picks a set.",12,teal,Face::bold,481);
    if (usable) primary("use-set",{912,667,310,59},"USE "+std::string(setCodes[tyre]),[this,&d,tyre]{d.chooseSet(*this,tyre);});
    else button({"unavailable","UNAVAILABLE",0,Style::inactive},{912,667,310,59});
}
void Front::runSetup() {
    auto& w=recording->weekend();
    if (selection>0) {equipmentBoard(*this);return;}
    auto& d=room(*this);
    auto& s=w.spec();
    int car=seat;
    bool racing=plan.run==Run::race;
    bool qualifying=plan.run==Run::qualifying;
    auto& body=w.condition(car);
    auto unit=factory::fit(w.fitted(),car,factory::SessionRole(plan.run));
    auto& spec=unit.spec;
    top(b,w,"RUN SETUP",upper(runNames[int(plan.run)]));
    d.drivers(*this,{51,101,672,51},'7');
    b.rect({750,78,1,620},ink);
    b.panel({51,168,672,214});b.lattice({51,168,672,214});
    auto& entry=s.grid[car];
    Colour paint=(entry.paint[0]<<16)|(entry.paint[1]<<8)|entry.paint[2];
    Plate plate{7+car,paint?paint:teal};
    plate.front=unit.wing.front;plate.rear=unit.wing.rear;
    plate.yaw=0;
    carPlan(b,{395,267},91,plate);
    b.label(73,186,"DF-01    /    "+upper(s.grid[car].teamName),12,teal,Face::mono,433,Align::left,1);
    b.label(701,186,upper(spec.engine.name),12,teal,Face::mono,176,Align::right);
    b.label(73,350,std::to_string(spec.gears)+" SPEED    /    "+fixed(spec.massKg,0)+" KG    /    "+
            fixed(spec.peakHorsepower(),0)+" HP",11,dim,Face::mono,612,Align::left,1);
    auto three=[&](std::string key,std::string label,float y,const auto& labels,int selected,auto action) {
        name(b,51,y,label);
        for (int n=0;n<3;++n) select(key+std::to_string(n),Box{51,y+20,672,40}.column(n,3),std::string(labels[n]),0,
            n==selected,[n,action]{action(n);});
    };
    if (racing) {
        three("mixture","FUEL MAP",410,blend,plan.strategy.mixtures[car],[this,car](int n){plan.strategy.mixtures[car]=n;});
    } else three("run-pace","PACE",410,pace,plan.pace[car]<0?1+qualifying:plan.pace[car],[this,car](int n){plan.pace[car]=n;});
    if (qualifying) three("departure","RELEASE WINDOW",493,departure,plan.release[car],[this,car](int n){plan.release[car]=n;});
    else {
        name(b,51,493,"DRIVING SEAT");
        for (int i=-1;i<2;++i) select("take"+std::to_string(i+1),Box{51,513,672,40}.column(i+1,3),i<0?"WATCH":carName(w,i),
            0,(!plan.seat&&i<0)||(i>=0&&plan.seat==size_t(i)),[this,i]{if (i<0) plan.seat.reset();else plan.seat=i;});
    }
    three("bottle","DRINKS BOTTLE",577,std::array{"SMALL","STANDARD","LARGE"},body.size,
        [this,car,automatic=body.automatic](int size){recording->act(C::bottle,car,Json::array({size,automatic}));});
    b.title(782,107,"RUN SHEET",31,ink,412);
    if (s.kind==career::SessionKind::Championship) {
        button({"garage-equipment","EQUIPMENT   F1",0,Style::soft},{1013,100,211,43},
               [this]{openEquipment(*this,1);});
        equipmentGarageKeys(*this);
    }
    name(b,783,177,"STARTING TYRES");
    if (!racing) {
        auto compound=plan.tyre[car]<0?(timedRain?3:qualifying?2:1):plan.tyre[car];
        for (int k=0;k<4;++k) select("compound"+std::to_string(k),Box{783,204,442,42}.column(k,4,6),
            std::string(type[k]),0,compound==k,[this,k,car]{plan.tyre[car]=k;plan.set[car]=-1;});
        name(b,783,274,"COLD PRESSURES   /   PSI");
        d.pressures(*this,{783,298,442,87},plan.pressure[car]);
        auto index=plan.set[car];
        b.label(784,414,index<0?"Automatic set selection":"Requested set   "+std::string(setCodes[index]),15,ink,Face::bold,434);
        button({"set-run","TYRE STORE   I",'I',Style::soft},{783,455,441,46},[this,&d]{d.prepareStore(*this,"run-setup");});
    } else {
        auto& stops=d.draft.plans[car];
        auto& first=stops.front();
        badge(b,{798,227},*first.compound,15);
        b.label(835,217,std::string(type[int(*first.compound)])+"    /    "+setupName(first.pressure),15,ink,Face::bold);
        name(b,783,276,"TANK   /   LAP EQUIVALENT");
        b.title(783,312,std::to_string(first.fuel)+"   /   30",30,ink);
        b.label(783,377,std::to_string(stops.size()-1)+(stops.size()==2?" planned stop":" planned stops"),15,dim,Face::bold);
        button({"race-plan","PIT STRATEGY   B",'B',Style::soft},{783,455,441,46});
        button({"starts","START PROCEDURE   F5",VK_F5,Style::normal},{783,399,441,43},
            [this]{backPage="run-setup";go("starts");});
    }
    name(b,783,534,"HYDRATION");
    for (int i=0;i<2;++i) select("water"+std::to_string(i),Box{783,565,441,44}.column(i,2),i?"AUTOMATIC":"MANUAL  /  V",
        0,int(body.automatic)==i,[this,car,i,size=body.size]{recording->act(C::bottle,car,Json::array({size,bool(i)}));});
    weekendEngineering(*this,true);
    button({"weekend","ESC   WEEKEND",VK_ESCAPE},{51,706,182,34});
    b.label(264,716,"7 / 8   Change car",12,teal);
    teamReportLink(*this,TeamReport::combustion,{483,706,206,34});
    teamReportLink(*this,TeamReport::ignition,{701,706,206,34});
    button({"return-run","CONFIRM SETUP   ENTER",VK_RETURN,Style::selected},{919,705,305,36},[this]{go("weekend");});
}
} // namespace df::ui
