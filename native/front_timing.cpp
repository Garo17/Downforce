#include "gl.hpp"
#include "front.hpp"
#include "broadcast.hpp"
#include "team_reports.hpp"
#include "tyre_review.hpp"
#include "drive_ui.hpp"
#include <algorithm>
#include <numeric>

namespace df::ui {
namespace {
std::string runName(const Weekend& w) {
    switch (w.report().run) {
        case Run::race:return "RACE";
        case Run::qualifying:return "QUALIFYING";
        default:return "PRACTICE";
    }
}
Colour colour(const career::GridDriver& entry) {
    auto& p=entry.paint;
    if (p[0] || p[1] || p[2]) return Colour((p[0]<<16)|(p[1]<<8)|p[2]);
    return entry.team==0?teal:entry.team==1?red:0x1456ae;
}
std::string timeAt(const Timing& t) {
    return t.best ? clockText(*t.best):std::string(clockNames.at(size_t(t.state)));
}
}
void Front::timing() {
    auto& rec=*recording;const auto& w=rec.weekend();
    const auto& s=w.spec();const auto& r=w.race();const auto& report=w.report();
    auto& view=rec.view;
    auto& course=*w.venue().course.physics->circuit;
    auto& current=r.cars.at(view.focus);
    bool main=report.run==Run::race;
    auto pilot=w.choice().seat;
    auto& car=s.grid.at(view.focus);
    auto selected=pilot.value_or(view.focus==1?1:0);
    b.header(runName(w)+"   /   "+upper(readable(s.track)),s.year,paused?"PAUSED":clockText(r.elapsed));
    if (b.software() && !view.overview) {
        drawSoftwareRace(*this,r,{50,99,769,445},view.focus);
        b.rect({50,99,769,43},dark,.94f);
        b.rect({50,496,769,48},dark,.94f);
    } else {
        b.rect({50,99,769,445},dark);
        b.lattice({50,99,769,445},24,0x8fbdb6,.09f);
        Outline map(course,{119,162,633,324});map.draw(b,course,10,0xb8c7b5,dark,false);
        for (int n=0;n<7;++n) {
            int i=n==6?view.focus:n;
            if ((n<6 && i==view.focus) || r.waiting(i) || (r.live() && r.live()->entries[i].recovered)) continue;
            auto& c=r.cars[i];auto point=map.point({c.x,c.y});auto paint=colour(s.grid[i]);
            if (c.retired) paint=dim;
            b.ellipse(point,14,14,i==view.focus?gold:card);
            b.ellipse(point,11,11,paint);
            b.label(point.x,point.y-5,digits(i+7),10,contrast(paint),Face::mono,19,Align::centre);
        }
    }
    if (auto e=r.environment()) {
        b.label(71,119,"AIR  "+fixed(e->ambient)+" °C    ROAD  "+fixed(e->road)+" °C    WATER  "+fixed(e->water*100,0)+"%",11,card);
        b.label(b.software()?627.f:796.f,119,"RAIN  "+fixed(e->rain*100,0)+"%",11,card,Face::mono,104,Align::right);
    }
    auto* control=w.federationControl();
    std::string status=w.forming() ? "FORMATION LAP    "+std::to_string(int(100.*w.formationTick()/w.formationEnd()))+"%":
        w.countdown() ? "LIGHTS   "+fixed(w.countdown()/120.)+" S":
        control ? std::string(control->flag(r)):"TRACK OPEN";
    b.label(71,507,upper(status),12,gold,Face::mono,434);
    b.label(798,507,main?"LAP "+std::to_string(std::min(s.laps,current.lap))+" / "+std::to_string(s.laps):runName(w),12,card,Face::mono,230,Align::right);
    b.panel({840,99,388,445});b.rect({840,99,388,45},teal);
    b.label(853,116,w.paperTiming()?"LAP CHART":"TIMING",11,card,Face::mono,76,Align::left,1);
    if (w.teamRadio()) {
    button({"report","POS  I",'I',Style::selected,"Request a position report"},
        {930,105,80,33},[this]{auto& meeting=recording->weekend();
            raceAudio.positionReport(meeting.race(),size_t(recording->view.focus),&meeting);});
    button({"radio","R   "+upper(raceAudio.radio().label()),'R',Style::selected,"Cycle team radio channels"},
           {1016,105,203,33},[this]{channel();});
    }
    if (auto* call=w.teamRadio() && !muted?raceAudio.radio().active():nullptr) {
        b.rect({64,453,740,36},dark,.93f);
        b.label(81,465,digits(call->number)+"   /   "+call->text,12,card,Face::mono,704);
    } else if (main && !paused && !tv(*this).commentary.text().empty()) {
        commentaryCaption(b,{64,447,740,48},tv(*this).commentary);
    }
    const auto positions=w.timingPositions();
    for (int k=0;k<6;++k) {
        int i=main?positions[k]:timingOrder(report.timing,w.sessionSeed())[k];
        if (i>=6) i=k;
        float y=156.f+k*61;
        auto id="driver"+std::to_string(i);
        bool hot=b.link(id,{852,y,363,55});
        actions[id]=[this,i]{recording->view.focus=i;};
        b.rect({852,y,363,55},view.focus==i?gold:hot?tint:k%2 ? field:paper);
        b.rect({852,y,6,55},colour(s.grid[i]));
        b.title(869,y+12,digits(i+7),25);
        b.label(923,y+10,s.grid[i].name,12,ink,Face::bold,180);
        auto& c=r.cars[i];
        std::string metric=main ? c.retired?"OUT":c.finished?"FLAG":r.visiting(i)?"IN PIT":"LAP "+std::to_string(c.lap):timeAt(report.timing[i]);
        b.label(923,y+34,metric,10,dim,Face::mono,163);
        b.label(1204,y+11,"P"+std::to_string(k+1),12,ink,Face::mono,89,Align::right);
        const auto gap=w.paperTiming()?r.interval(i,positions.front(),true):std::nullopt;
        if (w.paperTiming()) b.label(1204,y+34,k==0?"LEAD":gap?fixed(*gap,1)+" s":"—",10,dim,Face::mono,126,Align::right);
        else if (w.liveTelemetry()) b.label(1204,y+34,fixed(c.speed*3.6,0)+" KM/H",10,dim,Face::mono,126,Align::right);
    }
    b.panel({50,560,1178,85});
    b.title(70,583,digits(view.focus+7),36,colour(car));
    b.label(144,581,car.name,15,ink,Face::bold,235);
    b.label(144,612,pilot ? "MANUAL  /  "+digits(7+int(*pilot)):"SPECTATOR",11,teal);
    auto stat=[&](float x,std::string_view caption,std::string v) {
        b.label(x,580,caption,10,dim,Face::mono,133,Align::left,1);
        b.label(x,606,v,16,ink,Face::bold,129);
    };
    if (w.liveTelemetry() || pilot) {
    stat(394,"SPEED",fixed(current.speed*3.6,0)+" km/h");
    stat(541,"GEAR",std::to_string(current.gear)+(automatic?" AUTO":" MAN"));
    stat(681,"RPM",fixed(current.rpm,0));
    }
    const auto lapClock=[&](double seconds){return w.paperTiming() && seconds>0?fixed(seconds,1)+" s":clockText(seconds);};
    stat(814,"LAST LAP",lapClock(current.last));
    stat(972,"BEST LAP",lapClock(current.best));
    stat(1120,"TEMPO",std::to_string(view.rate)+"×");
    teamReportLink(*this,TeamReport::combustion,{50,651,186,29});
    teamReportLink(*this,TeamReport::ignition,{245,651,170,29});
    teamReportLink(*this,TeamReport::chassis,{425,651,224,29},chassisCaption(w,view.focus));
    hardwareReportKeys(*this);
    using Cmd=journal::Command;
    if (main) {
        b.link("starts",{},VK_F5);
        actions["starts"]=[this]{backPage="live";go("starts");};
        if (w.countdown()) {
            b.rect({278,447,312,42},dark,.94f);
            for (int n=0;n<3;++n)
                b.ellipse({312.f+43*n,468},12,12,!w.forming() && int(w.countdown())<=360-n*120?0xff542b:0x415453);
            b.label(440,462,"GRID    F5",12,0x8cdebb,Face::mono,125,Align::centre);
        }
    }
    auto toss=[this,selected,pilot]{
        recording->act(Cmd::seat,0,pilot ? Json():Json(int(selected)));
        if (!pilot) {
            recording->view.focus=int(selected);recording->view.rate=1;
            if (b.software()) recording->view.overview=false;
        }
    };
    bool standalone=isExhibition(s);
    button({"suspend",standalone?"ESC  MENU":"ESC  SAVE",VK_ESCAPE,Style::soft},{50,687,131,44},[this]{suspend();});
    if (engine(*this)) button({"broadcast","3D   TAB",0,Style::selected},{672,105,124,33},[this]{cameraKeys(*this,VK_TAB);});
    else if (b.software()) button({"software-camera",view.overview?"FOLLOW   TAB":"CIRCUIT   TAB",VK_TAB,Style::soft},
        {643,105,153,33},[this]{auto& v=recording->view;v.overview=!v.overview;});
    if (main) button({"commentary",tv(*this).commentary.enabled()?"COMMENTARY   J":"COMMENTARY OFF   J",'J',Style::soft},
        {645,649,185,33},[this]{tv(*this).commentary.toggle();});
    if (tyreReviewAvailable(w)) {
        button({"tyre-review","TYRES   Y",'Y',Style::soft},{840,649,136,33},[this]{openTyreReview(*this);});
        button({"tyre-condition","CONDITION   U",'U',Style::soft},{982,649,142,33},[this]{openTyreReview(*this,TyrePage::condition);});
        button({"tyre-pressure","PSI   O",'O',Style::soft},{1130,649,98,33},[this]{openTyreReview(*this,TyrePage::pressure);});
    }
    button({"pause",paused?"RESUME SPACE":"PAUSE SPACE",VK_SPACE,Style::accept},{190,687,157,44},[this]{paused=!paused;held.fill(false);});
    button({"rate","SPEED   +",VK_OEM_PLUS,pilot?Style::inactive:Style::soft},{356,687,133,44},[this]{
        auto& speed=recording->view.rate;speed=speed>=16 ? 1:speed*2;
    });
    button({"seat",pilot?"WATCH P":"DRIVE P",'P',report.run==Run::qualifying || s.kind!=career::SessionKind::Championship ? Style::inactive:Style::soft},{498,687,113,44},toss);
    button({"focus","FOCUS F",'F',Style::soft},{620,687,115,44},[this]{auto& v=recording->view;v.focus=(v.focus+1)%6;});
    button({"wall","PIT WALL   T",'T',Style::soft},{744,687,147,44});
    for (int i=0;i<2;++i) {
        std::string id="box"+std::to_string(i);
        b.link(id,{},i?'N':'B');
        actions[id]=[this,i,main] {openWall("wall");seat=i;go(main?"race-plan":"wall");};
    }
    if (report.run==Run::practice)
        button({"end-practice","END   X",'X',Style::soft},{900,687,105,44},[this]{recording->act(Cmd::practiceEnd);finishEvent();});
    else button({"mute",muted?"M  MUTED":"SOUND M",'M',Style::soft},{900,687,105,44});
    button({"finish","DELEGATE ENTER",VK_RETURN,Style::selected,"Hand the current session to the team"},{1014,687,214,44},[this]{delegateRun(false);});
    if (pilot) {
        for (int code:{'E','Q'}) {
            std::string id=code=='E'?"up":"down";b.link(id,{},code);
            actions[id]=[this,code]{automatic=false;shift=code=='E'?1:-1;};
        }
        b.link("gear-mode",{},'G');actions["gear-mode"]=[this]{automatic=!automatic;};
        b.link("drink",{},'H');actions["drink"]=[this,selected]{recording->act(Cmd::drink,selected);};
    }
    if (control && control->notice().pending && !w.pits().delegate) {
        b.links.clear();actions.clear();auto& notice=control->notice();
        b.rect({0,0,1280,768},dark,.7f);b.panel({272,204,736,344});b.rect({272,204,736,7},red);
        b.title(297,238,"RED FLAG",33,red);
        b.body({297,305,681,111},notice.message+" "+notice.ballot,15,ink,Face::bold);
        button({"object","OBJECT   O",'O',Style::soft},{297,431,211,46},[this]{recording->act(Cmd::object);});
        button({"withdraw","WITHDRAW   W",'W',Style::soft},{518,431,211,46},[this]{
            confirm("Withdraw the team from the restart?","WITHDRAW",[this]{recording->act(Cmd::withdraw);});});
        button({"release","RELEASE   ENTER",VK_RETURN,Style::hot},{739,431,241,46},[this]{recording->act(Cmd::release);});
        button({"suspend","ESC   SUSPEND",VK_ESCAPE,Style::plain},{297,492,169,38},[this]{suspend();});
    }
}
void Front::raceResults() {
    auto& w=recording->weekend();auto& s=w.spec();auto& report=w.report();
    bool main=w.complete();
    b.header(runName(w)+"   /   CLASSIFICATION",s.year,upper(readable(s.track)));
    b.title(50,107,main?"CHEQUERED FLAG":w.qualified()?"STARTING GRID":"PRACTICE REPORT",38,ink,838);
    b.label(1226,125,main ? w.result().weather:timedRain?"RAIN":"DRY",12,teal,Face::mono,285,Align::right);
    b.rect({51,178,1176,46},teal);
    auto head=[this](float x,std::string_view value){b.label(x,195,value,11,card,Face::mono,225,Align::left,1);};
    head(69,"POS");head(154,"CAR");head(246,"DRIVER");head(526,"TEAM");
    head(787,main?"LAPS":"VALID");head(915,main?"STOPS":"RUNS");head(1046,main?"RACE TIME":"BEST LAP");
    auto order=main ? w.result().order:timingOrder(report.timing,w.sessionSeed());
    for (int k=0;k<6;++k) {
        float y=234.f+62*k;
        int i=order[k];auto& entry=s.grid[i];auto& t=report.timing[i];
        b.rect({51,y,1176,57},k%2?paper:card);b.rect({51,y,6,57},colour(entry));
        b.label(70,y+20,digits(k+1),16,ink);
        b.title(154,y+16,digits(i+7),23,colour(entry));
        b.label(246,y+20,entry.name,16,ink,Face::bold,255);
        b.label(526,y+21,entry.teamName,14,dim,Face::bold,235);
        b.label(787,y+21,std::to_string(main?w.result().laps[i]:t.valid()),14);
        b.label(915,y+21,std::to_string(main?w.pits().history[i].size():t.laps.size()),14);
        auto value=main ? w.result().finish[i] ? clockText(*w.result().finish[i]):w.result().reasons[i]:timeAt(t);
        b.label(1046,y+21,value,13,teal,Face::mono,163);
    }
    const auto* call=finalRadio && !muted?raceAudio.radio().active():nullptr;
    if (call) b.label(51,627,"RADIO  "+digits(call->number)+"   /   "+call->text,12,teal,Face::mono,571);
    else b.label(51,627,std::to_string(w.clocks())+" SIMULATION TICKS    /    "+(main ? "CLASSIFIED":"SESSION COMPLETE"),11,dim);
    const auto& commentary=tv(*this).commentary;
    if (main && commentary.enabled() && !commentary.verdict().empty()) {
        b.label(637,629,upper(commentary.speaker()),10,teal,Face::mono,128,Align::left,1);
        b.label(775,625,commentary.verdict(),15,ink,Face::body,452);
    }
    teamReportLink(*this,TeamReport::combustion,{51,648,173,29});
    teamReportLink(*this,TeamReport::ignition,{232,648,157,29});
    teamReportLink(*this,TeamReport::chassis,{397,648,203,29});
    button({"tyre-review","TYRE DEBRIEF   Y",'Y',Style::soft},{609,648,216,29},[this]{openTyreReview(*this);});
    if (main) {
        button({"pit-report","PIT STOPS   B",'B',Style::soft},{834,648,185,29},[this]{go("result-pits");});
        button({"damage-report","DAMAGE REPORT   H",'H',Style::soft},{1028,648,199,29},[this]{go("result-damage");});
    }
    bool standalone=isExhibition(s);
    button({"exit-results",standalone?"ESC   TEAM GARAGE":"ESC   SEASON DESK",VK_ESCAPE,Style::soft},{50,687,228,44},[this]{suspend();});
    primary("continue",{837,680,390,55},main?(standalone?"TEAM GARAGE":"SEASON DESK"):"RETURN TO GARAGE",[this,main,standalone] {
        if (main && standalone) suspend();
        else if (main) {recording.reset();landing();if (!book->winter()) go("calendar");}
        else {
            recording->selectRun(plan,timedRain,recording->weekend().qualified()?Run::race:Run::qualifying,timedRain);
            if (!recording->timedPresets) {plan.set={-1,-1};plan.tyre={-1,-1};plan.pace={-1,-1};}
            go("weekend");
        }
    });
}

void Front::raceReview(bool damage) {
    const auto& w=recording->weekend();
    const auto& spec=w.spec();
    const auto& race=w.race();
    const auto& result=w.result();
    const auto& history=w.pits().history;
    const auto* live=race.live();
    const auto log=live->mechanicalEvents();
    struct Stop {
        int driver;
        const PitReceipt* receipt;
    };
    std::vector<Stop> stops;
    if (!damage) {
        for (const int driver:result.order)
            for (const auto& receipt:history[driver]) stops.push_back({driver,&receipt});
        std::ranges::stable_sort(stops,{},[](const Stop& stop){return stop.receipt->stop.lap;});
    }
    const int pageSize=damage?7:8;
    const int count=int(damage?log.size():stops.size());
    const int pages=std::max(1,(count+pageSize-1)/pageSize);
    offset=std::clamp(offset,0,pages-1);
    const int first=offset*pageSize,last=std::min(first+pageSize,count);
    auto sum=[&](int driver,double PitReceipt::* field) {
        const auto& receipts=history[driver];
        return std::accumulate(receipts.begin(),receipts.end(),0.,
            [field](double total,const PitReceipt& receipt){return total+receipt.*field;});
    };
    auto heading=[&](float x,float y,std::string_view value,Align align=Align::left) {
        b.label(x,y,value,10,card,Face::mono,0,align,.6f);
    };
    auto row=[&](int i,int driver,float y,float h) {
        b.rect({51,y,1176,h-1},i%2?paper:card);
        b.rect({51,y,4,h-1},colour(spec.grid[driver]));
    };
    auto repairs=[](const PitReceipt& receipt) {
        std::string names;
        for (unsigned n=0;n<receipt.stop.repairs.size();++n) if (receipt.stop.repairs[n]) {
            if (!names.empty()) names+=", ";
            names+=workNames[n];
        }
        return names;
    };
    b.header(damage?"RACE   /   DAMAGE REPORT":"RACE   /   PIT REPORT",spec.year,upper(readable(spec.track)));
    b.title(51,105,damage?"FINAL CONDITION":"PIT STOPS",38,ink,740);
    b.rect({51,163,1176,36},teal);
    if (damage) {
        constexpr std::array components{"ENG","CLUT","BRK","F.SUS","R.SUS","BOX","SHAFT","DIFF","RAD","OIL","PUMP","F.WING","R.WING"};
        static_assert(components.size()==Health::components);
        const auto mode=live->settings.reliability;
        b.label(1227,122,mode==Reliability::off?"DAMAGE OFF":mode==Reliability::trial?"FAULT TRIAL":"NORMAL RELIABILITY",
            12,teal,Face::mono,350,Align::right);
        heading(67,176,"NO");heading(123,176,"DRIVER");
        for (unsigned i=0;i<components.size();++i)
            b.label(330.f+45*i,176,components[i],9,card,Face::mono,43,Align::centre);
        heading(922,176,"REPAIR TIME");heading(1040,176,"RESULT");
        for (int k=0;k<6;++k) {
            const int i=result.order[k];
            const float y=203.f+34*k;
            row(k,i,y,34);
            b.label(67,y+9,digits(i+7),14,ink);
            b.label(123,y+8,spec.grid[i].name,15,ink,Face::bold,179);
            const auto& car=race.vehicle(i);
            const auto& engine=car.engine.state;
            const auto& health=live->entries[i].health;
            for (unsigned part=0;part<components.size();++part) {
                double wear=health.damage[part];
                if (part==unsigned(Work::engine))
                    wear=std::max({wear,engine.oil.bearingWear,*std::ranges::max_element(engine.life.wear)});
                const bool fitted=(part!=unsigned(Work::frontWing) || car.setup.wing.front) &&
                    (part!=unsigned(Work::rearWing) || car.setup.wing.rear);
                b.label(330.f+45*part,y+10,fitted?fixed(100*std::clamp(1-wear,0.,1.),0)+"%":"—",
                    11,fitted?(wear>=.3?red:teal):dim,Face::mono,40,Align::centre);
            }
            b.label(924,y+9,fixed(sum(i,&PitReceipt::repairSeconds))+" s",13,ink);
            const auto& reason=result.reasons[i];
            b.label(1033,y+8,reason.empty()?"P"+std::to_string(k+1):reason,14,reason.empty()?teal:red,Face::bold,187);
        }
        b.rect({51,419,1176,34},teal);
        heading(67,431,"RACE TIME");heading(176,431,"CAR");heading(405,431,"MECHANIC'S LOG");
        if (log.empty()) b.label(67,473,"No mechanical incidents recorded.",16,dim,Face::body);
        for (int n=first;n<last;++n) {
            const auto& note=log[n];
            const int i=int(note.driver);
            const float y=458.f+28*(n-first);
            row(n,i,y,28);
            b.label(67,y+7,clockText(note.tick*tickSeconds),12,teal);
            b.label(176,y+6,digits(i+7)+"   "+spec.grid[i].name,14,ink,Face::bold,217);
            b.label(405,y+6,note.text,14,ink,Face::body,804);
        }
    } else {
        const bool refuelling=race.vehicle(0).engine.spec.rules.refuelling;
        b.label(1227,122,refuelling?"FUEL IN LAP UNITS":"NO REFUELLING   /   FUEL IN LAP UNITS",
            12,teal,Face::mono,480,Align::right);
        constexpr std::array labels{"LAP","NO","DRIVER","WEAR IN","TYRES OUT","REPAIRS","FUEL ADDED","TANK OUT","QUEUE","PIT LOSS"};
        constexpr std::array x{67.f,124.f,173.f,357.f,445.f,607.f,840.f,952.f,1054.f,1145.f};
        for (unsigned i=0;i<labels.size();++i) heading(x[i],176,labels[i]);
        if (stops.empty()) b.label(67,225,"No cars made a pit stop.",16,dim,Face::body);
        else selection=std::clamp(selection,first,last-1);
        for (int n=first;n<last;++n) {
            const auto [i,receipt]=stops[n];
            const auto& stop=receipt->stop;
            const float y=203.f+44*(n-first);
            row(n,i,y,44);
            const auto id="receipt-"+std::to_string(n);
            const bool hot=b.link(id,{51,y,1176,43});
            actions[id]=[this,n]{selection=n;};
            if (hot || n==selection) b.rect({56,y,1171,43},field);
            const auto tyre=stop.compound?std::string(compoundNames[unsigned(*stop.compound)])+
                (stop.set>=0?"  "+std::string(setCodes.at(stop.set)):""):"Kept set";
            const auto work=repairs(*receipt);
            const std::array values{std::to_string(stop.lap),digits(i+7),spec.grid[i].name,
                fixed(100*receipt->wear,0)+"%",tyre,work.empty()?"—":work,
                "+"+fixed(receipt->added),fixed(receipt->fuel),fixed(receipt->wait)+" s",fixed(receipt->loss)+" s"};
            for (unsigned col=0;col<values.size();++col) {
                const float width=(col+1<x.size()?x[col+1]:1227)-x[col]-8;
                b.label(x[col],y+13,values[col],col==2?15:13,col==8 && receipt->wait>0?red:ink,
                    col==2 || col==4 || col==5?Face::body:Face::mono,width);
            }
        }
        if (!stops.empty()) {
            const auto& receipt=*stops[selection].receipt;
            auto detail=repairs(receipt);
            if (!detail.empty()) detail="Repairs   "+detail+"   /   "+fixed(receipt.repairSeconds)+" s";
            if (receipt.wrongCar) detail+=(detail.empty()?"":"   /   ")+std::string("Wrong car boxed");
            if (receipt.tyreWait>0) detail+=(detail.empty()?"":"   /   ")+std::string("Tyre wait   ")+fixed(receipt.tyreWait)+" s";
            b.body({67,564,1140,56},detail,13,teal,Face::body);
        }
        for (int i=0;i<2;++i) {
            b.label(67.f+586*i,633,digits(i+7)+"   "+spec.grid[i].name+"   /   TOTAL LOSS  "+
                fixed(sum(i,&PitReceipt::loss))+" s   /   QUEUED  "+fixed(sum(i,&PitReceipt::wait))+" s",
                13,teal,Face::mono,564);
        }
    }
    button({"review-result","ESC   CLASSIFICATION",VK_ESCAPE,Style::soft},{51,686,230,43},[this]{go("result");});
    button({damage?"pit-report":"damage-report",damage?"PIT STOPS   B":"DAMAGE REPORT   H",damage?'B':'H',Style::soft},
        {291,686,211,43},[this,damage]{go(damage?"result-pits":"result-damage");});
    if (pages>1) {
        const auto pageText="PAGE "+std::to_string(offset+1)+" / "+std::to_string(pages);
        arrows("review-page",{929,686,298,43},pageText,[this]{--offset;},[this]{++offset;},VK_LEFT,VK_RIGHT);
    }
}
} // namespace df::ui
