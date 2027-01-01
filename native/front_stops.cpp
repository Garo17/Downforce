#include "gl.hpp"
#include "pit_desk.hpp"
#include "team_reports.hpp"
#include <cmath>

namespace df::ui {
using namespace pit;
namespace {
int slotEnd(const Strategy& rows,size_t j,int laps) {
    return j+1<rows.size()?rows[j+1].lap:laps;
}
int endOfRun(const Strategy& rows,int j,int laps) {
    for (++j;j<int(rows.size());++j) if (rows[j].compound) return rows[j].lap;
    return laps;
}
double boostOf(const PowertrainSpec& unit) {return unit.turbo?unit.turbo->boost:0.;}
double fuelFactor(const Weekend& w,bool live,int driver) {
    if (live) return fuelCalibration(w.race().vehicle(driver).engine.setup());
    auto setup=factory::fit(w.fitted(),driver,factory::SessionRole::race).engine;
    setup.mixtureTrim=w.combustionTrims(driver)[0];
    return fuelCalibration(setup);
}
void sizeFuel(Strategy& rows,int laps,const PowertrainSpec& power,int map,double factor) {
    for (std::size_t j=0;j<rows.size();++j)
        rows[j].fuel=fuelLoad(slotEnd(rows,j,laps)-rows[j].lap,boostOf(power),map,factor);
}
int earliest(const Weekend& w,int driver,bool live) {
    if (!live) return 1;
    auto& lane=w.pits();
    return lane.nextLap(driver)+(lane.mapped() && lane.eta(w.race(),driver)<=0);
}
bool canAdvanceWork(const Strategy& rows,int index,int lap,int distance) {
    if (rows.empty() || lap>=distance) return false;
    const auto& selected=rows.at(index);
    return selected.lap>lap && selected.repairs.any() && (rows.size()<4 ||
        std::ranges::find(rows,lap,&PitStop::lap)!=rows.end() || (!selected.compound && !selected.fuel));
}
void advanceWork(ControlRoom& desk,int driver,int index,int lap) {
    auto staged=desk.draft.plans[driver];
    auto& selected=staged.at(index);
    const auto repairs=selected.repairs;
    selected.repairs.reset();
    if (!selected.compound && !selected.fuel) staged.erase(staged.begin()+index);
    auto destination=std::ranges::lower_bound(staged,lap,{},&PitStop::lap);
    if (destination==staged.end() || destination->lap!=lap)
        destination=staged.insert(destination,{lap,{},0});
    auto& combined=destination->repairs;
    combined|=repairs;
    if (combined.test(unsigned(Work::engine)))
        for (unsigned j=unsigned(Work::pistons);j<=unsigned(Work::electrics);++j) combined.reset(j);
    if (combined.test(unsigned(Work::hydraulicLines)) || combined.test(unsigned(Work::hydraulicPump)))
        combined.reset(unsigned(Work::hydraulicFluid));
    repairTime(combined);
    desk.chosen[driver]=int(destination-staged.begin());
    desk.draft.plans[driver]=std::move(staged);
    desk.changed[driver]=true;
}
}
void ControlRoom::drivers(Front& f,Box row,int key) {
    auto& w=f.recording->weekend();
    for (int i=0;i<2;++i) f.select("car"+std::to_string(i),row.column(i,2,11),carName(w,i),key?key+i:0,f.seat==i,
        [&f,i]{f.seat=i;f.selection=f.offset=0;});
}
void ControlRoom::pressures(Front& f,Box box,Pressure& target) {
    int car=f.seat;
    Box topRow{box.x,box.y,box.w,36};
    for (int i=0;i<3;++i) {
        f.select("pressure"+std::to_string(i),topRow.column(i,3),std::string(preset[i]),0,
            target==pressurePresets[i],[this,&target,i,car] {target=pressurePresets[i];changed[car]=true;});
    }
    for (int i=0;i<4;++i) {
        Box at=Box{box.x,box.y+42,box.w,45}.column(i,4,5);
        auto inc=[this,&target,i,car](double d){
            target[i]=std::clamp(target[i]+d,13.,24.);changed[car]=true;
        };
        const auto id="psi"+std::to_string(i);
        f.button({id+"-","-",0,Style::soft},{at.x,at.y,24,at.h},[inc]{inc(-.5);});
        f.button({id+"+","+",0,Style::soft},{at.right()-24,at.y,24,at.h},[inc]{inc(.5);});
        f.b.rect({at.x+24,at.y,at.w-48,at.h},field);
        f.b.label(at.cx(),at.y+6,corner[i],10,dim,Face::mono,at.w-49,Align::centre);
        f.b.label(at.cx(),at.y+23,fixed(target[i]),13,ink,Face::mono,at.w-49,Align::centre);
    }
}
void ControlRoom::plan(Front& f) {
    auto& w=f.recording->weekend();
    auto& s=w.spec();
    auto sky=std::ranges::find(weatherNames,s.weather);
    forecast=Forecast(f.plan.sky.value_or(sky==weatherNames.end()?Sky::dry:Sky(sky-weatherNames.begin())),s.seed,s.laps,w.venue().nominal);
    draft=f.plan.strategy;chosen={};changed={};
    if (live) forecast=w.race().environment()->forecast();
    for (int i=0;i<2;++i) {
        auto& rows=draft.plans[i];
        if (live) {
            auto& car=w.race().vehicle(i);
            power[i]=car.engine.spec;rows=w.pits().plans[i];
            draft.mixtures[i]=w.requestedOrder(i).mixture;
        } else {
            power[i]=factory::fit(w.fitted(),i,factory::SessionRole::race).spec;
            if (rows.empty()) {
                rows=suggestion(s.laps,forecast,i,power[i]);
                if (power[i].rules.refuelling)
                    sizeFuel(rows,s.laps,power[i],draft.mixtures[i],fuelFactor(w,false,i));
            }
        }
    }
    wet=live?w.race().environment()->wet:forecast.wetStart;
}
void Front::openWall(std::string to) {
    if (!recording) throw std::logic_error("Open a race weekend first.");
    auto& w=recording->weekend();
    auto& d=room(*this);
    d.live=w.started() && !w.done();
    if (d.live) seat=recording->view.focus==1?1:0;
    else seat=std::clamp(seat,0,1);
    d.plan(*this);
    if (to=="run-tyres") {d.prepareStore(*this,"weekend");return;}
    if (to=="race-plan" && d.live && w.report().run!=Run::race) to="wall";
    go(std::move(to));
}
void Front::serviceDesk() {
    if (page=="wall") wall();
    else if (page=="run-tyres") storeTyres();
    else if (page=="race-plan") pitPlan();
    else if (page=="run-setup") runSetup();
    else if (page=="wall-repairs") wallRepairs();
    else if (page=="wall-people") wallPeople();
    else if (page=="wall-track") wallTrack();
    else wallHardware();
}
void ControlRoom::confirmPlan(Front& f) {
    auto& w=f.recording->weekend();
    if (live) {
        // Both drivers must have legal pit calls before either receives an order.
        for (int i=0;i<2;++i) if (changed[i])
            w.pits().validateStops(w.race(),w.stock(),i,draft.plans[i]);
        bool workBooked=false;
        for (int i=0;i<2;++i) if (changed[i]) {
            f.recording->act(C::pitPlan,i,journal::stops(draft.plans[i]));
            workBooked|=std::ranges::any_of(draft.plans[i],[](const PitStop& stop){return stop.repairs.any();});
            if (w.requestedOrder(i).mixture!=draft.mixtures[i])
                f.recording->order(i,OrderField::mixture,draft.mixtures[i]);
        }
        if (workBooked && w.pits().delegate) f.recording->act(C::crewAuto,0,false);
    } else {
        for (int i=0;i<2;++i) {
            const auto& rows=draft.plans[i];
            if (rows.empty() || rows.size()>5 || rows.front().lap!=0 || !rows.front().compound)
                throw std::invalid_argument("Select a set of starting tyres for each car.");
            int last=-1;
            for (auto& row:rows) {
                if (row.lap<=last || row.lap>=w.spec().laps || !validPressure(row.pressure))
                    throw std::invalid_argument("Stops need different laps before the end of the race.");
                last=row.lap;
            }
            resolveSets(w.stock(),i,rows,w.spec().laps,true);
        }
        f.plan.strategy=draft;
    }
    changed={};
}
void Front::acceptStops() {
    auto& d=room(*this);
    d.confirmPlan(*this);
    if (d.live) {commitEvent(false);go("wall");}
    else go("weekend");
    notify("Pit plan confirmed.");
}
void Front::addStop(bool immediate) {
    auto& w=recording->weekend();
    auto& d=room(*this);
    if (!d.available(w,seat)) throw std::invalid_argument("Wait until the car has rejoined.");
    auto& rows=d.draft.plans[seat];
    int laps=w.spec().laps;
    int best=0,at=-1;
    int begin=earliest(w,seat,d.live);
    if (immediate && !rows.empty() && begin==rows.front().lap) {d.chosen[seat]=0;return;}
    if (begin>=laps) throw std::invalid_argument("The car has passed the last pit entry.");
    if (int(rows.size())>=4+!d.live) throw std::invalid_argument("The sheet already has four stops.");
    for (int i=0;i<=int(rows.size());++i) {
        int end=i<int(rows.size())?rows[i].lap:laps;
        if (end-begin>best) {
            best=end-begin;at=immediate?begin:(begin+end-1)/2;
            if (immediate) break;
        }
        begin=std::max(begin,end+1);
    }
    if (at<0) throw std::invalid_argument("There is no unused lap left for a stop.");
    const auto nextStop=std::ranges::lower_bound(rows,at,{},&PitStop::lap);
    int index=int(nextStop-rows.begin()),distance=(nextStop==rows.end()?laps:nextStop->lap)-at;
    auto& unit=d.power[seat];
    bool rain=d.wet;
    if (d.live && immediate) rain=w.race().environment()->water>.3;
    auto compound=rain?TyreCompound::wet:distance<=10?TyreCompound::supersoft:distance<=20?TyreCompound::soft:TyreCompound::hard;
    const auto factor=fuelFactor(w,d.live,seat);
    PitStop call{at,compound,unit.rules.refuelling?fuelLoad(distance,boostOf(unit),d.draft.mixtures[seat],factor):0};
    if (index && !immediate && unit.rules.refuelling)
        rows[index-1].fuel=fuelLoad(at-rows[index-1].lap,boostOf(unit),d.draft.mixtures[seat],factor);
    rows.insert(nextStop,call);
    d.chosen[seat]=index;d.changed[seat]=true;
}
void Front::pitPlan() {
    auto& d=room(*this);
    auto& w=recording->weekend();
    auto& spec=w.spec();
    int laps=spec.laps,car=seat;
    auto& unit=d.power[seat];
    auto& rows=d.draft.plans[seat];
    int chosen=d.stop(seat),size=int(rows.size());
    bool live=d.live,locked=live&&!d.available(w,seat);
    const bool owesStop=live && w.pits().owesStop(car);
    top(b,w,"PIT STRATEGY",live?"PAUSED":"PRE-RACE");
    b.rect({753,78,1,620},ink);
    d.drivers(*this,{51,101,671,51});
    if (!live) {
        for (int i=0;i<4;++i) button({"scheme"+std::to_string(i),std::array{"ENDURANCE","BALANCED","ATTACK","FORECAST"}[i]},
            Box{51,173,671,43}.column(i,4),[this,&d,&w,i,laps,car]{
                auto& spec=d.power[car];
                auto& plan=d.draft.plans[car];
                plan=i==3 ? rainStrategy(laps,d.forecast,car,boostOf(spec)):basicStrategy(laps,i,boostOf(spec));
                if (!spec.rules.refuelling) for (auto& stop:plan) stop.fuel=stop.lap?0:30;
                else sizeFuel(plan,laps,spec,d.draft.mixtures[car],fuelFactor(w,false,car));
                d.changed[car]=true;d.chosen[car]=0;
            });
    } else {
        button({"now","BOX THIS LAP",'B',locked || earliest(w,seat,true)>=laps?Style::inactive:Style::normal},
            {51,173,218,43},[this]{addStop(true);});
        button({"stay","STAY OUT",0,rows.empty()||owesStop?Style::inactive:Style::normal},{277,173,181,43},[&d,car]{
            d.draft.plans[car].clear();d.chosen[car]=0;d.changed[car]=true;});
        if (auto hint=w.advice(seat)) b.label(721,189,hint->call,12,teal,Face::mono,249,Align::right);
    }
    auto sets=resolveSets(w.stock(),seat,rows,laps,false);
    auto strip=[&](int begin,int end,std::optional<TyreCompound> tyre) {
        float start=51+670.f*begin/laps,width=670.f*(end-begin)/laps;
        b.rect({start,237,width,33},tyre?stripe[int(*tyre)]:dim);
        if (width>31) b.label(start+width*.5f,247,(tyre?std::string(shortType[int(*tyre)]):"—")+"   "+std::to_string(end-begin)+"L",
                               11,card,Face::mono,width-10,Align::centre);
    };
    if (live) strip(0,size?rows[0].lap:laps,w.race().vehicle(seat).wheels.setup.tyres.compound);
    for (int j=0;j<size;++j) strip(rows[j].lap,slotEnd(rows,j,laps),rows[j].compound);
    for (int i=0;i<112;++i) {
        float level=float(d.forecast.expectedWater((i+.5)/112*laps*w.venue().nominal));
        if (level>.002f) b.rect({52.f+i*5.98f,282-9*level,4,9*level},0x076da4);
    }
    for (auto [px,caption]:{std::pair{62,"ACTION"},{206,"TYRE SET"},{395,"PRESSURE"},{519,"FUEL TO"},{645,"LAPS"}})
        name(b,float(px),291,caption);
    if (live) {
        auto& v=w.race().vehicle(seat);
        b.rect({51,317,671,43},field);name(b,63,332,"ON CAR");
        badge(b,{222,338},v.wheels.setup.tyres.compound);
        int id=w.stock().fitted[seat];
        b.label(248,331,(id>=0?std::string(setCodes[id]):"—")+"   "+fixed(v.wheels.life(),1)+" LAPS",12,ink,Face::mono,139);
        b.label(395,331,setupName(v.wheels.setup.tyres.coldPressure),11,ink);
        b.label(546,331,fixed(v.engine.state.fuel),12,ink,Face::mono,80,Align::centre);
        b.label(668,331,std::to_string(std::max(0,(size?rows.front().lap:laps)-w.pits().nextLap(seat)+1)),12,ink);
    }
    for (int j=0;j<size;++j) {
        auto& row=rows[j];
        float y=317.f+45*(j+int(live));
        auto id="stint"+std::to_string(j);
        bool hot=b.link(id,{51,y,670,43});
        actions[id]=[&d,j,car]{d.chosen[car]=j;};
        b.rect({51,y,670,43},hot?tint:chosen==j?field:paper);
        if (j==chosen) b.rect({51,y,5,43},teal);
        b.label(63,y+15,row.lap?"LAP  "+digits(row.lap)+(row.repairs.any()?"  +":""):"GRID",12,teal);
        if (!row.compound) b.label(214,y+15,"NO CHANGE",12,dim);
        else {
            badge(b,{222,y+21},*row.compound);
            std::string label=sets[j]<0?"NONE LEFT":std::string(setCodes[sets[j]])+(row.set<0?"   AUTO":"   HELD");
            b.label(248,y+15,label,12,sets[j]<0?red:ink,Face::mono,139);
            b.label(395,y+15,setupName(row.pressure),11,ink);
        }
        b.label(546,y+15,row.fuel?std::to_string(row.fuel):"—",12,ink,Face::mono,83,Align::centre);
        b.label(667,y+15,std::to_string(slotEnd(rows,j,laps)-row.lap),12,ink);
        b.rect({51,y+42,670,1},line);
    }
    bool canAdd=!locked && size<4+!live && size<laps-int(live);
    button({"add-stop","+   ADD STOP",VK_INSERT,canAdd?Style::normal:Style::inactive},{51,562,202,41},[this]{addStop();});
    if (size && rows[chosen].lap) button({"remove-stop","REMOVE   DEL",VK_DELETE,owesStop && size==1?Style::inactive:Style::normal},{262,562,211,41},
        [&d,car,chosen]{auto& stops=d.draft.plans[car];stops.erase(stops.begin()+chosen);d.changed[car]=true;});
    if (unit.rules.refuelling && size) button({"fuel-size","SIZE FUEL LOADS"},{483,562,238,41},[&d,&w,car,laps]{
        sizeFuel(d.draft.plans[car],laps,d.power[car],d.draft.mixtures[car],fuelFactor(w,d.live,car));
        d.changed[car]=true;
    });
    name(b,51,625,std::to_string(laps)+(laps==1?" LAP":" LAPS")+"     /     "+std::to_string(size-!live)+
         (size-!live==1?" STOP":" STOPS")+"     /     "+
        (unit.rules.refuelling?"REFUELLING ALLOWED":"ONE TANK"),660);
    bool shortage=false;
    for (int j=0;j<size;++j) if (rows[j].compound && sets[j]<0) shortage=true;
    b.label(51,659,locked?"This car is unavailable.":shortage?"Select a serviceable set. Sets cannot be booked twice.":
        owesStop?"One pit stop is mandatory. Use the arrows to change the lap.":
        "Select a row to change its setup. Fuel is measured in laps.",14,locked||shortage?red:teal,Face::bold,665);
    auto* row=size?&rows[chosen]:nullptr;
    bool grid=row && row->lap==0;
    b.title(785,109,grid?"STARTING SETUP":row?"PIT STOP":"CURRENT STINT",29,ink,262);
    button({"choose-stock","TYRE STORE  I",'I'},{1060,101,162,44},[this,&d]{d.prepareStore(*this,"race-plan");});
    if (row) {
        if (grid) b.label(785,185,"Fitted before the start.",14,dim,Face::bold);
        else {
            auto move=[&d,car,chosen,lo=chosen?rows[chosen-1].lap+1:earliest(w,seat,live),hi=slotEnd(rows,chosen,laps)-1](int delta){
                auto& call=d.draft.plans[car][chosen];
                if (lo<=hi) {call.lap=std::clamp(call.lap+delta,lo,hi);d.changed[car]=true;}
            };
            arrows("lap",{785,164,225,43},"Lap "+std::to_string(row->lap),[move]{move(-1);},[move]{move(1);},VK_LEFT,VK_RIGHT);
            button({"wall-repairs",row->repairs.none()?"WORKSHOP":"WORK   "+std::to_string(repairTime(row->repairs))+" s",
                'W',row->repairs.any()?Style::selected:Style::soft},{1018,164,204,43});
        }
        name(b,785,225,"TYRE LIFE    /    H 25    S 20    SS 10    W 22",437);
        for (int k=0;k<4+!grid;++k) {
            select("tyre"+std::to_string(k),Box{785,248,437,36}.column(k,4+!grid,5),k<4?std::string(type[k]):"KEEP",0,
                k==4?!row->compound:row->compound==TyreCompound(k),[&d,car,chosen,k]{
                    auto& item=d.draft.plans[car][chosen];item.set=-1;
                    if (k==4) item.compound.reset();else item.compound=TyreCompound(k);
                    d.changed[car]=true;
                });
        }
        if (row->compound) {
            name(b,785,295,"COLD PSI   /   "+setupName(row->pressure));
            d.pressures(*this,{785,316,437,85},row->pressure);
        }
        if (unit.rules.refuelling) {
            name(b,785,412,grid?"START FUEL   /   30 LAP TANK":"REFUEL TO   /   30 LAP TANK",435);
            for (int i=0;i<4;++i) {
                auto delta=std::array{-5,-1,1,5}[i];
                button({"fuel"+std::to_string(i),(delta>0?"+":"")+std::to_string(delta)},{785.f+i*74+(i>=2?149:0),435,66,40},
                    [&d,car,chosen,delta,grid]{auto& fuel=d.draft.plans[car][chosen].fuel;
                        fuel=std::clamp(fuel+delta,int(grid),30);d.changed[car]=true;});
            }
            b.title(1003,447,row->fuel?std::to_string(row->fuel)+(row->fuel==1?" LAP":" LAPS"):"NO FUEL",17,ink,125,Align::centre);
        } else b.label(786,429,"No refuelling under these regulations.",14,dim,Face::bold,433);
    } else {
        auto& v=w.race().vehicle(seat);
        auto& wh=v.wheels;
        name(b,785,195,"ON CAR");
        b.label(785,222,std::string(type[int(wh.setup.tyres.compound)])+"  /  "+pct(wh.life())+" LEFT",17,ink,Face::bold,430);
        name(b,785,275,"LIVE PSI     /     FL     FR     RL     RR",435);
        for (int i=0;i<4;++i) b.label(785.f+109*i,303,fixed(wh.state.tyres[i].pressure),16,ink,Face::mono,91);
        name(b,785,372,"FUEL IN TANK");b.label(785,400,fixed(v.engine.state.fuel)+" laps",17,ink,Face::bold);
    }
    name(b,785,512,"MIXTURE    /    ALL STINTS");
    for (int i=0;i<3;++i) select("mix"+std::to_string(i),Box{785,536,437,40}.column(i,3),std::string(blend[i]),0,
        d.draft.mixtures[seat]==i,[&d,car,i]{d.draft.mixtures[car]=i;d.changed[car]=true;});
    if (live && !locked) {
        const int lap=earliest(w,car,true);
        if (canAdvanceWork(rows,chosen,lap,laps))
            button({"repair-this-lap","REPAIR THIS LAP",0,Style::soft,"Move repairs while keeping the planned tyre and fuel stop"},
                   {1000,580,222,27},[&d,car,chosen,lap]{advanceWork(d,car,chosen,lap);});
    }
    button({"cancel-plan","CANCEL",VK_ESCAPE},{785,611,138,59},[this,&d]{
        d.plan(*this);go(d.live?"wall":"weekend");
    });
    primary("apply-stops",{936,611,286,59},"APPLY PLAN",[this]{acceptStops();});
    b.label(51,716,"ESC  Cancel       1 / 2  Driver       ENTER  Apply both plans",12,ink,Face::mono,667);
    if (!live) teamReportLink(*this,TeamReport::combustion,{681,704,158,33});
    b.label(1221,716,upper(d.forecast.outlook(live?std::optional<double>(w.race().elapsed):std::nullopt)),11,teal,Face::mono,500,Align::right);
}
} // namespace df::ui
