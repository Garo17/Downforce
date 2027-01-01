#include "gl.hpp"
#include "pit_desk.hpp"
#include "team_reports.hpp"
#include <cmath>

namespace df::ui {
using namespace pit;
namespace {
void managed(Front& f) {
    if (f.recording->weekend().pits().delegate && f.recording->weekend().report().run==Run::race)
        f.recording->act(C::crewAuto,0,false);
}
void submit(Front& f,int seat,OrderField field,int value,bool loan=false) {
    if (f.recording->order(seat,field,value,loan)) {
        managed(f);
        auto& w=f.recording->weekend();
        f.notify(w.boardPending(seat)?"Pit board ready for car "+digits(seat+7)+".":
                 !w.teamRadio() && !w.countdown() && !w.forming()?"Pit-board order cleared.":
                 "Order received by car "+digits(seat+7)+".");
    } else f.notify("Car "+digits(seat+7)+" declined the order.");
}
void stat(Board& b,float x,float y,std::string caption,std::string value,float width=128,Colour col=ink) {
    name(b,x,y,caption,width);
    b.label(x,y+24,value,15,col,Face::bold,width);
}
void strip(Board& b,float x,float y,float width,std::string_view label,double v,bool danger=false) {
    name(b,x,y,label,192);
    b.label(x+width,y,pct(v),12,danger?red:teal,Face::mono,75,Align::right);
    b.meter({x,y+23,width,6},v,danger?red:teal);
}
void choiceButton(Front& f,Box box,std::string id,std::string title,int key,bool selected,bool enabled,Action apply) {
    f.button({id,title,key,enabled?(selected?Style::selected:Style::soft):Style::inactive},box,std::move(apply));
}
}
void Front::adviseStop() {
    auto& d=room(*this);
    if (recording->act(C::accept,seat)) {
        d.plan(*this);notify("Strategist's call accepted.");commitEvent(false);
    } else notify("No change to the plan.");
}
void Front::wall() {
    auto& w=recording->weekend();
    auto& r=w.race();auto& lane=w.pits();
    auto& d=room(*this);
    const bool race=w.report().run==Run::race;
    int i=seat;
    const auto& car=r.cars[i];
    const auto& v=r.vehicle(i);
    auto& e=v.engine;
    const auto order=w.requestedOrder(i);
    auto& visit=lane.visits[i];auto& prep=lane.staging[i];
    bool manual=w.choice().seat==i;
    bool waiting=visit && visit->jam.pending;
    bool mismatch=lane.mismatch[i]>=0;
    bool available=d.available(w,i);
    bool running=!car.finished && !car.retired;
    top(b,w,"PIT WALL",clockText(r.elapsed)+"   /   PAUSED");
    b.rect({748,78,1,620},ink);
    d.drivers(*this,{51,101,666,49},'7');
    b.rect({51,166,666,130},dark);
    b.title(68,185,digits(car.number),39,gold);
    b.label(153,190,upper(w.spec().grid[i].name),16,card,Face::bold,240);
    b.label(153,220,!running?car.finished?"FINISHED":"OUT":visit?"PIT LANE":manual?"MANUAL DRIVE":"ON TRACK",12,mint);
    b.label(694,191,"P"+std::to_string(car.position)+"    /    LAP "+std::to_string(car.lap),15,card,Face::mono,266,Align::right);
    b.label(694,222,"BEST    "+clockText(car.best),13,mint,Face::mono,230,Align::right);
    auto id=w.stock().fitted[i];
    b.label(69,262,(id<0?"—":std::string(setCodes[id]))+"   "+fixed(v.wheels.life())+" LAPS LEFT    /    FUEL   "+fixed(e.state.fuel,2)+
        " LAPS   /   "+fixed(e.state.cooling.coolant,0)+" °C",12,card,Face::mono,622);
    name(b,51,315,"PACE");
    name(b,395,315,"MIXTURE");
    for (int k=0;k<3;++k) {
        choiceButton(*this,Box{51,337,318,39}.column(k,3),"pace"+std::to_string(k),std::string(pace[k]),0,
            order.pace==k,running,[this,i,k]{submit(*this,i,OrderField::pace,k);});
        choiceButton(*this,Box{395,337,322,39}.column(k,3),"mixture"+std::to_string(k),std::string(blend[k]),0,
            order.mixture==k,race && running,[this,i,k]{submit(*this,i,OrderField::mixture,k);});
    }
    name(b,51,399,"TEAM ORDERS");
    for (int k=0;k<4;++k) {
        choiceButton(*this,Box{51,423,666,40}.column(k,4),"order"+std::to_string(k),std::string(tactics[k]),0,
            int(order.tactic)==k,race && running && !manual,
            [this,i,k]{submit(*this,i,OrderField::tactic,k);});
    }
    name(b,51,488,"RUNNING CONDITION");
    if (w.boardPending(i)) b.label(711,488,"ORDER ON PIT BOARD",12,teal,Face::mono,208,Align::right);
    stat(b,51,517,"TYRE",upper(type[int(v.wheels.setup.tyres.compound)]),141);
    if (w.liveTelemetry()) {
        stat(b,214,517,"OIL",fixed(e.state.oil.pressure)+" bar",148,e.state.oil.warning?red:ink);
        stat(b,554,517,"COOLANT",fixed(e.state.cooling.coolant)+" °C",151,e.state.cooling.warning?red:ink);
    }
    stat(b,380,517,"FATIGUE",pct(w.condition(i).fatigue));
    select("oil-save",{51,589,209,42},"CONSERVE OIL",0,order.saveOil,[this,i,order]{submit(*this,i,OrderField::oil,!order.saveOil);});
    button({"wall-people","DRIVER    INS",VK_INSERT,Style::soft},{271,589,211,42});
    button({"wall-hardware","TELEMETRY   F8",VK_F8,Style::soft},{493,589,224,42},[this]{go("wall-hardware");selection=1;});
    teamReportLink(*this,TeamReport::combustion,{51,645,209,36});
    teamReportLink(*this,TeamReport::ignition,{271,645,211,36});
    teamReportLink(*this,TeamReport::chassis,{493,645,224,36},chassisCaption(w,i));
    hardwareReportKeys(*this);
    b.title(776,105,race?"PIT STRATEGY":"TIMED RUN",29,ink,258);
    if (race) select("auto-crew",{1042,101,184,43},lane.delegate?"AUTO   A":"MANUAL   A",'A',lane.delegate,
        [this]{recording->act(C::crewAuto,0,!recording->weekend().pits().delegate);});
    auto hint=w.advice(i);
    auto plans=lane.plans[i];
    std::string call=waiting?"WHEEL JAM":mismatch?"WRONG SET":visit?"IN SERVICE":!race?"RUN PROGRAMME":
        hint?upper(hint->call):plans.empty()?"NO STOPS PLANNED":"BOX ON LAP "+std::to_string(plans.front().lap);
    b.rect({776,166,450,132},waiting||mismatch?red:teal);
    b.title(795,185,call,24,card,411);
    std::string details;
    if (waiting) details="The "+std::string(corner.at(visit->jam.corner))+" wheel is stuck. Wait for the backup crew or leave on the current set.";
    else if (mismatch) details="The crew fitted a different set. Box again for "+std::string(setCodes.at(lane.mismatch[i]))+" or stay out.";
    else if (visit) details="Service time "+fixed(visit->service)+" s. Queue "+fixed(visit->wait)+" s. Tyre delivery "+fixed(visit->tyreWait)+" s.";
    else if (hint) details=hint->reason;
    else if (!race) details=std::to_string(w.report().timing[i].valid())+" valid laps. "+std::to_string(w.choice().laps)+" flying laps requested.";
    else details=plans.empty()?"No stop booked. The pit lane is available before the final lap.":
        "Next call on lap "+std::to_string(plans[0].lap)+". Target "+std::to_string(plans[0].fuel)+" laps of fuel.";
    b.body({796,229,405,61},details,13,card,Face::body,18);
    if (waiting || mismatch) {
        for (int j=0;j<2;++j) button({"resolve"+std::to_string(j),waiting?(j?"WAIT FOR CREW":"RELEASE"):(j?"BOX AGAIN":"STAY OUT"),
            0,j?Style::selected:Style::normal},Box{776,311,450,45}.column(j,2),[this,i,j,waiting,&d]{
                bool ok=recording->act(waiting?C::jam:C::mismatch,i,bool(j));
                if (!ok) notify("The crew cannot safely release this car.");
                d.plan(*this);commitEvent(false);
            });
    } else if (race) {
        button({"accept",hint&&hint->actionable?upper(hint->button):"NO CALL",0,hint&&hint->actionable&&available?Style::selected:Style::inactive},
            {776,311,209,45},[this]{adviseStop();});
        button({"edit-stops","EDIT PLAN    B",'B',available?Style::normal:Style::inactive},{993,311,233,45},[this,&d]{d.plan(*this);go("race-plan");});
    } else {
        button({"drink-now","DRINK    V",'V'},{776,311,209,45},[this,i]{if (!recording->act(C::drink,i)) notify("Drink unavailable.");});
        button({"run-comms","TEAM RADIO    R",'R'},{993,311,233,45},[this]{channel();notify(std::string(raceAudio.radio().label()));});
    }
    if (hint) {
        stat(b,776,384,"WINDOW",std::to_string(hint->early)+" – "+std::to_string(hint->latest));
        stat(b,938,384,"LOSS",fixed(hint->loss)+" s");
        stat(b,1092,384,"REJOIN","P"+std::to_string(hint->rejoin));
    } else {
        auto& env=*r.environment();
        stat(b,776,384,"ROAD",fixed(env.road)+" °C");stat(b,938,384,"RAIN",pct(env.rain));stat(b,1092,384,"WATER",pct(env.water));
    }
    b.rect({776,451,450,1},line);
    name(b,776,473,"PIT LOG");
    if (prep && !prep->moves.empty()) {
        double remaining=std::max(0.,prep->ready()-r.elapsed);
        b.label(776,500,remaining>0?"Crew bringing tyres   /   "+fixed(remaining)+" s":"Crew ready",13,teal,Face::bold,443);
    } else b.label(776,500,lane.history[i].empty()?"No services yet.":std::to_string(lane.history[i].size())+" services complete",13,teal,Face::bold);
    int n=0;
    for (auto it=lane.history[i].rbegin();it!=lane.history[i].rend() && n<3;++it,++n) {
        auto& stop=it->stop;
        auto code=stop.set<0?"KEEP":std::string(setCodes.at(stop.set));
        b.label(776,531.f+24*n,"L"+digits(stop.lap)+"   "+code+"   "+fixed(it->loss)+" s    +"+fixed(it->added)+" fuel"+
            (it->wrongCar?"   WRONG CAR":""),11,it->wrongCar?red:ink,Face::mono,448);
    }
    button({"wall-track","TRACK    G",'G',Style::soft},{776,622,212,43});
    if (w.teamRadio()) button({"pilot-radio","RADIO   R",race?'R':0,Style::soft},{997,622,229,43},[this]{channel();notify(std::string(raceAudio.radio().label()));});
    button({"to-track","ESC   RETURN",VK_ESCAPE},{51,706,172,34},[this,waiting,mismatch]{
        if (waiting || mismatch) {notify("Resolve the crew's question to resume.");return;}
        for (int j=0;j<2;++j) {
            auto& pending=recording->weekend().pits();
            if (pending.mismatch[j]>=0 || (pending.visits[j] && pending.visits[j]->jam.pending)) {seat=j;return;}
        }
        held.fill(false);go("live");
    });
    b.label(249,716,"7 / 8   Change driver    /    The session clock is stopped.",12,ink,Face::mono,647);
    button({"save-stop","SAVE AND EXIT",0,Style::selected},{995,706,231,34},[this]{suspend();});
}
void Front::wallRepairs() {
    auto& w=recording->weekend();
    auto& d=room(*this);
    int i=seat;
    auto& stop=d.draft.plans[i].at(d.stop(i));
    auto setup=factory::fit(w.spec(),i);
    auto& jobs=stop.repairs;
    auto& spec=d.power[i];
    auto recommended=d.live?repairList(w.race().vehicle(i),w.race().live()->entries[i].health,
                                      w.spec().laps-stop.lap):Repairs{};
    top(b,w,"WORKSHOP",carName(w,i));
    b.title(51,111,"WORK ORDER",32,ink,390);
    b.label(470,120,"LAP  "+digits(stop.lap)+"    /    "+std::to_string(jobs.count())+" JOBS",14,dim,Face::mono,375);
    b.label(1225,117,"SERVICE   +"+std::to_string(repairTime(jobs))+" S",17,red,Face::mono,373,Align::right);
    b.rect({51,169,1175,1},line);
    for (int j=0;j<int(Work::count);++j) {
        auto part=Work(j);
        auto box=Box{51,187,1176,447}.column(j/10,3,20).row(j%10,10,4);
        bool usable=(part!=Work::servo || spec.year>=1991) && (part!=Work::hydraulicPump || spec.year>=1986) &&
            (part!=Work::frontWing || setup.wing.front) && (part!=Work::rearWing || setup.wing.rear);
        auto id="work"+std::to_string(j);
        bool hot=usable&&b.link(id,box);
        if (usable) actions[id]=[&jobs,&d,j,i] {
            auto list=jobs;list.flip(j);
            if (list[j]) {
                if (Work(j)==Work::engine) for (int k=int(Work::pistons);k<=int(Work::electrics);++k) list.reset(k);
                if (j>=int(Work::pistons) && j<=int(Work::electrics)) list.reset(0);
                if (Work(j)==Work::hydraulicFluid) {list.reset(int(Work::hydraulicLines));list.reset(int(Work::hydraulicPump));}
                if (Work(j)==Work::hydraulicLines || Work(j)==Work::hydraulicPump) list.reset(int(Work::hydraulicFluid));
            }
            repairTime(list);jobs=list;d.changed[i]=true;
        };
        b.rect(box,jobs[j]?teal:hot?tint:usable?field:paper);
        if (usable && recommended[j]) b.rect({box.x,box.y,5,box.h},gold);
        auto text=jobs[j]?card:usable?ink:line;
        b.label(box.x+13,box.y+13,upper(workNames[j]),12,text,Face::mono,193);
        if (d.live && j<int(Health::components) && usable)
            b.label(box.x+276,box.y+13,pct(w.race().live()->entries[i].health.damage[j]),11,text,Face::mono,68,Align::right);
        b.label(box.right()-14,box.y+13,usable?std::to_string(workTime[j])+" s":"N/A",12,text,Face::mono,65,Align::right);
    }
    b.label(51,655,"Times include the selected repairs. A complete engine replaces all internal parts.",13,dim,Face::body,728);
    button({"clear-work","CLEAR   C",'C',Style::soft},{853,644,130,38},[&jobs,&d,i]{jobs.reset();d.changed[i]=true;});
    if (d.live) button({"recommended","CREW ADVICE   A",'A',Style::soft},{994,644,232,38},[&jobs,&d,i,recommended]{
        jobs=recommended;d.changed[i]=true;});
    button({"race-plan","ESC    PIT PLAN",VK_ESCAPE},{51,706,187,34},[this]{go("race-plan");});
    b.label(277,716,"Only applied plans are sent to the crew.",12,teal);
    button({"work-done","KEEP WORK    ENTER",VK_RETURN,Style::selected},{943,706,282,34},[this]{go("race-plan");});
}
void Front::wallPeople() {
    auto& w=recording->weekend();
    auto& d=room(*this);
    auto& team=w.team();
    int i=seat;
    auto& mind=team.mind(i);auto& body=w.condition(i);
    bool race=w.report().run==Run::race,active=team.enabled();
    top(b,w,"TEAM RADIO",race?"GRAND PRIX":upper(runNames[int(w.report().run)]));
    d.drivers(*this,{51,102,581,50},'7');
    b.rect({654,78,1,620},ink);
    b.title(51,185,active?upper(mind.mood()):"DRIVER FITNESS",33,ink,565);
    if (active) {
        strip(b,51,264,268,"CONFIDENCE",mind.confidence);
        strip(b,361,264,271,"MORALE",mind.morale);
        strip(b,51,320,268,"PRESSURE",mind.pressure,mind.pressure>.65);
        strip(b,361,320,271,"FRUSTRATION",mind.frustration,mind.frustration>.65);
        name(b,51,381,"RADIO MESSAGE");
        if (mind.cooldown>0) b.label(631,381,"WAIT  "+fixed(mind.cooldown)+" s",11,red,Face::mono,210,Align::right);
        for (int k=0;k<6;++k) {
            auto at=Box{51,410,581,92}.row(k/3,2).column(k%3,3);
            choiceButton(*this,at,"speak"+std::to_string(k),std::array{"QUIET","ENCOURAGE","CALM","PRESS","FOCUS","BRING HOME"}[k],
                '0'+k,int(mind.call)==k,k==0 || !mind.cooldown,[this,i,k]{recording->act(C::radio,i,k);});
        }
        stat(b,51,532,"TRUST",pct(team.trust(i)));
        auto& bond=team.bond(0,1);
        stat(b,235,532,"RESPECT",pct(bond.respect));
        stat(b,417,532,"RIVALRY",pct(bond.rivalry));
        if (race) {
            button({"clear-air","CLEAR THE AIR",0,Style::soft},{51,605,199,46},[this,i]{recording->act(C::talk,i);});
            button({"loan","LEND POSITION",0,Style::soft},{257,605,188,46},[this,i] {
                submit(*this,i,OrderField::tactic,int(drivers::Tactic::yield),true);});
            button({"promise","UPGRADE",0,Style::soft},{452,605,180,46},[this,i]{recording->act(C::meet,i,int(office::Meeting::upgrade));});
        }
    } else {
        b.body({51,259,524,118},"Driver confidence, politics and personal radio instructions become available with a team in career mode.",15,dim);
        carPlan(b,{355,486},101,{i+7});
    }
    b.title(681,107,"STINT REPORT",32,ink,525);
    stat(b,681,199,"HEART RATE",fixed(body.heart,0)+" bpm",141);
    stat(b,862,199,"CORE",fixed(body.core)+" °C");
    stat(b,1044,199,"COCKPIT",fixed(body.cockpit)+" °C");
    for (int k=0;k<4;++k) {
        auto v=std::array{body.arms,body.legs,body.neck,body.fatigue}[k];
        strip(b,681,285.f+53*k,535,std::array{"ARMS","LEGS","NECK","FATIGUE"}[k],v,v>.7);
    }
    stat(b,681,516,"DRINK",fixed(body.bottle(),2)+" L");
    stat(b,864,516,"DEFICIT",fixed(body.deficit,2)+" L");
    stat(b,1044,516,"CONSUMED",fixed(body.swallowed,2)+" L");
    select("auto-drink",{681,600,261,45},"AUTO DRINK",0,body.automatic,[this,i,&body]{recording->act(C::bottle,i,Json::array({body.size,!body.automatic}));});
    button({"drink-now","DRINK    V",'V',Style::soft},{951,600,265,45},[this,i]{
        bool taken=recording->act(C::drink,i);notify(taken?"Drink taken.":"Drink unavailable.");
    });
    b.label(681,665,body.warning,12,red,Face::mono,550);
    button({"back-wall","ESC   PIT WALL",VK_ESCAPE},{51,706,183,34},[this]{go("wall");});
    b.label(276,716,"7 / 8    Change driver",12,dim);
    if (active) b.label(1224,716,upper(team.signal(i)),12,teal,Face::mono,523,Align::right);
}
} // namespace df::ui
