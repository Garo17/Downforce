#include "driver_ui_internal.hpp"
#include <algorithm>

namespace df::ui::driver_desk {
namespace {
constexpr std::array modeNotes{"Prioritise consistency","Balance speed and risk","Prioritise a quick stop"};
constexpr Colour amber=0x8a5319;
constexpr Box rosterBox{48,150,720,326},modeBox{786,150,446,326};
const Mechanics* roster(Front& f,std::optional<Mechanics>& temporary) {
    const auto& w=run(f);
    if (w.started() && w.report().run==Run::race && w.pits().staffed()) return &w.pits().crew[0];
    if (f.plan.strategy.crew) return &*f.plan.strategy.crew;
    const auto* saved=w.spec().setup.find("mechanics");
    if (!saved || saved->is_null()) return nullptr;
    temporary=Mechanics::load(*saved);
    return &*temporary;
}
void crewRoster(Front& f,const Mechanics* crew) {
    auto& b=f.b;
    b.rect(rosterBox,paper);b.border(rosterBox,ink);
    b.rect({rosterBox.x,rosterBox.y,rosterBox.w,46},dark);
    b.label(67,166,"ACTIVE ROSTER",15,card,Face::mono,360,Align::left,1);
    if (!crew) {
        b.label(67,236,"No crew assigned for this session.",17,dim,Face::body);
        return;
    }
    small(b,552,170,"COHESION",mint);
    b.meter({646,170,56,6},crew->cohesion/100.,gold,cellLine);
    b.label(747,165,std::to_string(crew->cohesion),15,gold,Face::mono,41,Align::right);
    constexpr std::array titles{"ROLE","MECHANIC","ABILITY","FATIGUE","READINESS"};
    constexpr std::array x{67.f,215.f,400.f,532.f,671.f};
    for (int i=0;i<int(titles.size());++i) small(b,x[i],208,titles[i],dim);
    for (int i=0;i<6;++i) {
        const float y=225.f+37*i;
        const auto& member=crew->members[i];
        const auto ability=member.ability(i);
        const auto tone=member.fatigue>=70?red:member.fatigue>=34?amber:teal;
        if (i%2==0) b.rect({49,y,718,37},shade);
        b.rule({67,y},{750,y},line);
        b.label(x[0],y+11,mechanicRoles[i],15,teal,Face::bold,141);
        b.label(x[1],y+11,member.name,15,ink,Face::bold,181);
        b.meter({x[2],y+15,57,6},ability/100.,teal,tint);
        b.meter({x[3],y+15,57,6},member.fatigue/100.,tone,tint);
        b.label(x[2]+94,y+11,std::to_string(ability),13,teal,Face::mono,36,Align::right);
        b.label(x[3]+94,y+11,std::to_string(member.fatigue),13,tone,Face::mono,36,Align::right);
        small(b,x[4],y+13,member.fatigue>=70?"• SPENT":member.fatigue>=34?"• TIRED":"• READY",tone,79);
    }
    b.rule({67,451},{750,451},line);
    b.label(67,455,"Ability scores reflect each mechanic's assigned role.",13,dim,Face::body,681);
}
void crewModes(Front& f,const Mechanics* crew) {
    auto& b=f.b;
    b.rect(modeBox,paper);b.border(modeBox,ink);
    b.rect({modeBox.x,modeBox.y,modeBox.w,46},dark);
    b.label(805,167,"STOP PACE",15,card,Face::mono,210,Align::left,1);
    small(b,1214,169,"DRY TYRE STOP ESTIMATE",mint,271,Align::right);
    if (!crew) return;
    small(b,819,208,"ORDER");small(b,1074,208,"CLEAN TIME",dim,89,Align::right);
    small(b,1196,208,"ERROR RISK",dim,105,Align::right);
    const bool garage=preRace(f),race=liveRace(f);
    for (int n=0;n<3;++n) {
        Mechanics sample=*crew;
        sample.mode=n;
        constexpr std::array wheelJobs{1,2,3,5};
        const auto estimate=sample.estimate(serviceTime(true,0),wheelJobs,false,false);
        const Box box{804,228.f+70*n,410,62};
        const auto id="crew-mode-"+std::string(serviceModes[n]);
        const bool selected=crew->mode==n;
        const bool enabled=(garage||race)&&!selected;
        const bool hot=enabled && b.link(id,box);
        if (enabled) f.actions[id]=[&f,garage,n,sample=std::move(sample)] {
            if (garage) {
                f.plan.strategy.crew=sample;
                f.commitEvent(false);
            } else order(f,Command::crewMode,0,n);
        };
        b.rect(box,selected||hot?teal:paper);
        b.border(box,line);
        if (selected) b.rect({box.x,box.y,4,box.h},gold);
        b.label(box.x+16,box.y+13,upper(serviceModes[n]),15,selected||hot?card:ink,Face::mono,171,Align::left,1);
        b.label(box.x+16,box.y+35,modeNotes[n],12,selected||hot?mint:dim,Face::body,169);
        b.label(1074,box.y+23,fixed(estimate.clean)+"s",17,selected||hot?card:ink,Face::mono,80,Align::right);
        b.label(1196,box.y+23,fixed(estimate.risk*100)+"%",17,selected||hot?gold:red,Face::mono,100,Align::right);
    }
    b.rule({804,444},{1214,444},line);
    b.label(805,452,"Applies from the next pit entry.",14,teal,Face::body,390);
}
const StopReport* lastReport(const Mechanics* crew,int car,int lap) {
    if (crew) for (auto it=crew->history.rbegin();it!=crew->history.rend();++it)
        if (it->car==car && it->lap==lap) return &*it;
    return nullptr;
}
std::string_view tyreCode(int slot) {
    return slot>=0 && size_t(slot)<setCodes.size()?setCodes[slot]:"—";
}
void crewStop(Front& f,int i,const Mechanics* crew) {
    auto& b=f.b;const auto& w=run(f);const auto& lane=w.pits();
    const float x=48.f+602*i,l=x+18,r=x+564;
    const auto& visit=lane.visits[i];
    const auto& history=lane.history[i];
    const bool show=w.started() && w.report().run==Run::race;
    if (!show || (!visit && history.empty())) {
        sheet(f,{x,495,582,187},i,"NO STOP YET",true);
        b.label(l,595,"Service, queue and pit loss will appear here.",16,dim,Face::body,528);
        return;
    }
    const auto& race=w.race();
    const auto* receipt=history.empty()?nullptr:&history.back();
    const auto* report=lastReport(crew,i,visit?visit->stop.lap:receipt->stop.lap);
    const bool revealed=report && report->revealed;
    const bool complete=!visit || visit->phase==PitVisit::Phase::leave || visit->phase==PitVisit::Phase::merge;
    constexpr std::array statuses{"PIT ENTRY","QUEUED","IN SERVICE","PIT EXIT","WAITING TO MERGE"};
    std::string status=visit?statuses.at(size_t(visit->phase)):"LAST STOP";
    std::string detail=revealed?std::string(serviceErrors[report->error])+"  /  "+report->mechanic:
        complete?"Clean service":"Awaiting service report";
    const auto& jam=visit?visit->jam:receipt->jam;
    if (visit && visit->wrongCar) {status="WRONG CAR";detail="Returning to track";}
    else if (visit && visit->phase==PitVisit::Phase::service && visit->tyreWait && !visit->progress) status="WAITING FOR TYRES";
    if (jam.corner>=0 && revealed) {
        constexpr std::array corners{"FL","FR","RL","RR"};
        detail=std::string(corners.at(jam.corner))+" wheel";
        if (visit) {
            if (jam.pending) status="WHEEL STILL JAMMED";
            else if (jam.decision==Jam::Decision::release) status="SECURING CURRENT WHEELS";
            else if (jam.decision==Jam::Decision::backup) status="USING BACKUP GUN";
            else if (report->delayed(race.elapsed)) status="WHEEL NUT RETRY";
        } else detail+=" jam  /  "+std::string(jam.decision==Jam::Decision::release?"current tyres kept":
            jam.needsBackup?"backup gun used":"retry cleared nut");
    }
    const int mismatch=lane.mismatch[i];
    if (mismatch>=0) {
        status="WRONG TYRES FITTED";
        detail="Ordered "+std::string(tyreCode(mismatch))+"  /  fitted "+std::string(tyreCode(w.stock().fitted[i]));
    }
    sheet(f,{x,495,582,201},i,status,true);
    const double seconds=report?report->service-report->skipped-(!revealed?report->delay:0):visit?visit->service:0;
    const double queue=visit?visit->wait:receipt->wait;
    const double delay=revealed?(report->skipped?2.:report->delay):0.;
    const double loss=visit?std::max(race.elapsed-visit->arrived,visit->entry+4+queue+visit->tyreWait+seconds):receipt->loss;
    constexpr std::array headings{"SERVICE","QUEUE","ERROR DELAY","EST. LOSS"};
    const std::array metrics{report||visit?fixed(seconds)+"s":"—",fixed(queue)+"s",revealed?"+"+fixed(delay)+"s":"—",fixed(loss)+"s"};
    const std::array tones{ink,queue>0?amber:ink,revealed?red:ink,teal};
    for (int n=0;n<4;++n) {
        float at=l+140*n;
        if (n) b.rule({at-11,553},{at-11,597},tint);
        small(b,at,553,headings[n],dim,127);
        b.label(at,573,metrics[n],19,tones[n],Face::mono,127);
    }
    b.rule({l,604},{r,604},line);
    small(b,l,616,"LAP "+digits(visit?visit->stop.lap:receipt->stop.lap)+(report?"   /   "+upper(serviceModes.at(report->mode)):""),teal,222);
    b.label(r,614,detail,14,revealed||mismatch>=0?red:dim,Face::bold,320,Align::right);
    const double progress=visit?visit->progress:1.;
    b.meter({l,636,546,6},progress,revealed?red:teal,tint);
    if (visit && jam.pending) {
        control(f,"crew-jam-keep-"+std::to_string(i),{l,651,220,35},"KEEP WORKING",[&f,i]{order(f,Command::jam,i,true);});
        control(f,"crew-jam-release-"+std::to_string(i),{l+227,651,319,35},"RELEASE ON CURRENT TYRES",
            [&f,i]{order(f,Command::jam,i,false);});
    } else if (mismatch>=0) {
        control(f,"crew-tyres-stay-"+std::to_string(i),{l,651,220,35},"STAY OUT",[&f,i]{order(f,Command::mismatch,i,false);});
        control(f,"crew-tyres-box-"+std::to_string(i),{l+227,651,319,35},"BOX FOR CORRECT TYRES",
            [&f,i]{order(f,Command::mismatch,i,true);});
    } else if (const auto& staging=lane.staging[i]) {
        if (const auto* active=staging->current(race.elapsed)) {
            small(b,l,676,active->returning?"RETURNING SET":"FETCHING TYRES",teal,175);
            small(b,l+185,676,"BAY "+std::to_string(i+1)+"   "+std::string(tyreCode(active->id)),ink,260);
            b.meter({r-80,680,80,6},active->progress(race.elapsed),teal,tint);
        } else if (staging->delivered()>=0) {
            small(b,l,676,"TYRES READY",teal,175);
            small(b,l+185,676,"BAY "+std::to_string(i+1)+"   "+std::string(tyreCode(staging->delivered())),ink,260);
            b.meter({r-80,680,80,6},1,teal,tint);
        }
    }
}

journal::Recording* preview(Front& f) {
    const auto& w=run(f);
    if (w.started() || w.spec().qualifyingRequired) return nullptr;
    auto selection=f.plan;
    selection.run=Run::race;selection.seat.reset();
    auto& state=desk(f);
    auto settings=journal::choice(selection);
    auto identity=journal::describe(w.spec());
    auto actions=f.recording->commands().size();
    if (!state.forecast || state.forecastChoice!=settings || state.forecastIdentity!=identity ||
        state.forecastCommands!=actions) {
        auto venue=std::make_shared<PreparedTrack>(w.venue());
        auto copy=journal::Recording::restore(w.spec(),venue,f.ground.drivers(),f.recording->snapshot());
        copy.start(selection);
        state.forecast=std::make_shared<journal::Recording>(std::move(copy));
        state.forecastChoice=std::move(settings);
        state.forecastIdentity=std::move(identity);
        state.forecastCommands=actions;
    }
    return state.forecast.get();
}
void forecastOrder(Front& f,int i) {
    auto* copy=preview(f);
    if (!copy) return;
    if (!copy->act(Command::accept,i)) {f.notify("No change to the pit plan.");return;}
    const auto& w=copy->weekend();
    auto& rows=f.plan.strategy.plans[i];
    const auto& car=w.race().vehicle(i);
    PitStop start=rows.empty()?PitStop{0,car.wheels.setup.tyres.compound,int(car.engine.setup().startingFuel),
        car.wheels.setup.tyres.coldPressure}:rows.front();
    rows={start};
    rows.insert(rows.end(),w.pits().plans[i].begin(),w.pits().plans[i].end());
    f.plan.strategy.mixtures[i]=w.report().orders[i].mixture;
    desk(f).forecast.reset();
    f.commitEvent(false);
}
void analyst(Front& f,const Json& staff) {
    auto& b=f.b;
    b.rect({48,150,1184,96},shade);b.border({48,150,1184,96},ink);
    b.rect({49,151,339,94},dark);
    b.rect({49,151,4,94},gold);
    small(b,71,171,"RACE STRATEGIST",mint,292);
    b.title(71,197,upper(staff.value("name","RACE STRATEGIST")),28,card,296);
    constexpr std::array attrs{"tactics","weather","tyres","risk","composure","experience","adaptability"};
    for (int n=0;n<7;++n) {
        const float x=405.f+117*n;
        const auto number=staff.value(attrs[n],0);
        if (n) b.rule({x-9,165},{x-9,232},line);
        small(b,x,170,upper(attrs[n]),dim,105);
        b.label(x,192,std::to_string(number),20,n==2?teal:ink,Face::bold,100);
        b.meter({x,224,87,4},number/100.,n==2?teal:dim,line);
    }
}
std::string pitLap(int lap,int laps) {return lap>=laps?"TO FLAG":"LAP "+digits(lap);}
void adviceCard(Front& f,int i,const std::optional<office::StrategyAdvice>& advice,bool grid) {
    auto& b=f.b;const auto& w=run(f);
    const float x=48.f+602*i,l=x+18,r=x+564;
    sheet(f,{x,266,582,422},i,{},true);
    if (!advice) {
        std::string_view status=w.complete()?"RACE COMPLETE":"AWAITING DATA";
        std::string_view detail="The strategist will prepare a forecast on the race grid.";
        if (w.complete()) detail="The pit wall has closed.";
        if (liveRace(f)) {
            if (w.pits().visits[i]) {status="IN THE PITS";detail="The next call will appear after the car rejoins.";}
            else if (w.race().cars[i].retired) {status="RETIRED";detail="The car is out of the race.";}
            else if (w.race().cars[i].finished) {status="FINISHED";detail="The car has taken the chequered flag.";}
        }
        b.title(l,330,status,25,dim,527);b.label(l,376,detail,17,ink,Face::body,534);
        return;
    }
    const auto& a=*advice;
    const int laps=w.spec().laps;
    b.title(l,329,upper(a.call),28,a.call=="BOX NOW"?red:teal,386);
    small(b,x+420,331,"CONFIDENCE",dim,104);
    b.label(r,330,std::to_string(a.confidence)+"%",14,teal,Face::mono,62,Align::right);
    b.meter({x+420,351,144,4},a.confidence/100.,teal,line);
    b.body({l,364,546,40},a.reason,15,ink,Face::body,19);
    b.rect({x+1,412,580,61},shade);
    const std::array values{pitLap(a.planned,laps),pitLap(a.lap,laps),
        a.lap>=laps?std::string("—"):digits(a.early)+" TO "+digits(a.latest),
        a.compound?upper(compoundNames.at(size_t(*a.compound))):"—"};
    constexpr std::array labels{"CURRENT PLAN","RECOMMENDED","PIT WINDOW","NEXT TYRES"};
    for (int n=0;n<4;++n) {
        float at=l+140*n;
        if (n) b.rule({at-10,423},{at-10,461},line);
        small(b,at,424,labels[n],dim,131);
        b.label(at,446,values[n],17,n==1?teal:ink,Face::mono,129);
    }
    small(b,l,491,"FUEL RANGE");small(b,x+312,491,"TYRE LIFE");
    b.label(x+270,487,fixed(a.fuel)+" laps",16,ink,Face::mono,125,Align::right);
    b.label(r,487,fixed(a.life)+" laps",16,ink,Face::mono,125,Align::right);
    b.rule({x+291,483},{x+291,508},line);
    b.rule({l,518},{r,518},line);
    small(b,l,530,"PIT FORECAST",teal);
    constexpr std::array forecast{"PIT LOSS","QUEUE","REJOIN","GAP AHEAD","TIME SAVED"};
    const std::array predictions{fixed(a.loss)+"s",fixed(a.queue)+"s",a.rejoin?"P"+std::to_string(a.rejoin):"—",
        a.rejoin?a.gap?fixed(a.gap)+"s":"CLEAR":"—",(a.gain>0?"+":"")+fixed(a.gain)+"s"};
    for (int n=0;n<5;++n) {
        float at=l+110*n;
        small(b,at,553,forecast[n],dim,104);
        b.label(at,575,predictions[n],19,n==4?a.gain<0?red:teal:n==1&&a.queue>0?amber:ink,Face::mono,106);
    }
    b.rule({l,604},{r,604},line);
    control(f,"strategy-live-"+std::to_string(i),{l,623,546,43},a.actionable?upper(a.button):"MONITORING",[&f,i,grid] {
        if (grid) forecastOrder(f,i);
        else order(f,Command::accept,i);
    },a.actionable,a.actionable);
}
}

void crew(Front& f) {
    const auto& w=run(f);
    heading(f,Panel::crew,"SHARED PIT BOX    /    CARS 07 & 08");
    std::optional<Mechanics> temporary;
    const auto* staff=roster(f,temporary);
    crewRoster(f,staff);crewModes(f,staff);
    crewStop(f,0,staff);crewStop(f,1,staff);
    footer(f,lab(w,Panel::crew)&&preRace(f)?"Esc then R starts the race. Both cars stop at the end of lap 1.":
        "Total pit loss includes lane time and the wait to merge.",{Panel::engineers});
}
void strategy(Front& f) {
    const auto& w=run(f);
    heading(f,Panel::strategy,(lab(w,Panel::strategy)?"RACE SIMULATION    /    ":"RACE STRATEGY    /    ")+
        (liveRace(f)?"LAP "+digits(std::max(w.race().cars[0].lap,w.race().cars[1].lap))+" / "+digits(w.spec().laps):
            std::to_string(w.spec().laps)+" LAPS"));
    const office::StrategistSession team(w.spec());
    analyst(f,team.staff(0));
    auto* grid=preview(f);
    const Weekend& forecasts=grid?grid->weekend():w;
    for (int i=0;i<2;++i) adviceCard(f,i,forecasts.advice(i),grid!=nullptr);
    footer(f,lab(w,Panel::strategy)&&preRace(f)?"Esc then R starts the race. Open this report again with 7.":
        "Pit forecasts are estimates. Time saved compares the call to the current plan.");
}
} // namespace df::ui::driver_desk
