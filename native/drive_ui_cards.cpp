#include "gl.hpp"
#include "drive_ui.hpp"
#include "drive_ui_internal.hpp"
#include "live.hpp"
#include "works_ui.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>

namespace df::ui::driving {
namespace {
constexpr Box full{0,0,1280,768};
constexpr Colour edge=0x5a6c66,mapEdge=0x5e6753;

void plate(Board& b,Box box,Colour colour=dark) {
    b.rect({box.x+3,box.y+4,box.w,box.h},0x1c261b,.92f);
    b.rect(box,colour);b.border(box,mapEdge);
}

void emblem(Board& b,Point at,float cell,Colour colour) {
    for (int y=0;y<3;++y) for (int x=0;x<5;++x)
        if ((x+y)%2==0) b.rect({at.x+x*cell,at.y+y*cell,cell,cell},colour);
}

std::string lapLabel(const Session& s) {
    const auto* timer=s.race->lapTimer(0);
    if (timer->invalid) return "LAP INVALID";
    return timer->nextGate?"GATE  "+digits(int(timer->nextGate))+" / "+digits(int(course(s).gates.size()-1)):"START / FINISH";
}

std::string currentTime(const Session& s) {
    const auto& c=s.race->cars.front();
    const auto time=c.finished?c.last:c.lapTime;
    return time>0?clockText(time):"00:00.000";
}

std::string gear(const Car& c) {
    if (c.gear==0) return "N";
    if (c.gear<0) return "R";
    return std::to_string(c.gear);
}

std::string title(const Session& s) {
    return s.watchingV10()?(course(s).suzuka()?"SUZUKA  /  V10 AI":"ADELAIDE  /  V10 AI"):upper(course(s).name);
}

std::string notice(const Front& f,const Session& s) {
    const auto& race=*s.race;
    const auto& c=race.cars.front();
    const auto& rig=race.vehicle(0);
    if (c.retired && !s.result) return upper(race.live()->entries[0].reason)+"   /   R  RESTART";
    if (s.result || s.countdown || (s.mode==Mode::duel && race.elapsed<.9)) return {};
    if (!s.notice.empty() && f.seconds<s.toastUntil) return s.notice;
    if (s.ignitionOff) return "IGNITION OFF   /   I  RESTART   /   W  DRIVE";
    if (race.lapTimer(0)->invalid) return "LAP INVALID   /   RETURN TO THE LINE";
    if (race.elapsed<s.barrierUntil) return "BARRIER CONTACT";
    if (s.watchingV10()) return {};
    if (!s.leftGrid) return "W   THROTTLE      /      E   SHIFT UP      /      S   BRAKE";
    if (const auto fault=rig.engine.state.clutch.failure;fault!=PowertrainFault::none)
        return upper(faultName(fault))+"   /   R  REPAIR";
    if (c.gear==0) return "NEUTRAL   /   E  FIRST   Q  REVERSE";
    if (c.gear<0) return "REVERSE   /   E TWICE FOR FIRST";
    if (!s.automatic && c.rpm>.93*c.redline && c.gear<rig.engine.gearCount()) return "E   SHIFT UP";
    if (course(s).surfaceAt(c.x,c.y,c.z)==DrivingSurface::runoff) return "RUNOFF   /   LOW GRIP";
    return {};
}

void arrow(Board& b,Point at,float angle,Colour colour,float size=8) {
    const Point f{std::cos(angle),std::sin(angle)};
    const Point n{-f.y,f.x};
    b.polygon({at+f*size,at-f*size*.8f-n*size*.6f,at-f*size*.38f,at-f*size*.8f+n*size*.6f},colour);
}

void timing(Front& f,const Session& s) {
    const auto& r=*s.race;
    const auto* lap=r.lapTimer(0);
    auto& b=f.b;
    plate(b,{18,17,251,135});
    emblem(b,{34,32},4,orange);
    b.label(66,32,title(s),12,card,Face::mono,185,Align::left,1);
    b.label(33,65,currentTime(s),25,lap->invalid?orange:card,Face::mono,174);
    b.label(251,70,s.mode==Mode::duel?"LAP":"L"+digits(int(lap->laps+1)),13,gold,Face::mono,61,Align::right);
    b.rule({34,99},{251,99},edge);
    b.label(34,111,"LAST",10,silver);b.label(34,131,"BEST",10,silver);
    b.label(251,111,clockText(lap->last.value_or(0)),12,card,Face::mono,118,Align::right);
    const auto best=s.watchingV10()?lap->best:f.records.best(s.record);
    b.label(251,131,clockText(best.value_or(0)),12,gold,Face::mono,118,Align::right);

    Box mini{1051,17,211,159};
    plate(b,mini);
    auto& track=course(s);
    Outline outline(track,{1068,34,177,99});
    outline.draw(b,track,2.3f,card,dark,false);
    b.ellipse(outline.point(track.gates[lap->nextGate].center),3.7f,3.7f,gold);
    for (size_t i=r.cars.size();i--;) {
        const auto& c=r.cars[i];
        if (i && (c.finished || c.retired)) continue;
        const auto p=outline.point({c.x,c.y});
        if (i) {
            const auto player=outline.point({r.cars.front().x,r.cars.front().y});
            if (std::hypot(p.x-player.x,p.y-player.y)<11) {
                b.ellipse(player,10,10,orange);
                continue;
            }
        }
        b.ellipse(p,8,8,dark);
        arrow(b,p,float(c.heading),i || s.mode!=Mode::duel?orange:mint);
    }
    b.label(mini.cx(),149,lapLabel(s),11,lap->invalid?orange:card,Face::mono,190,Align::centre,1);
    if (!s.paused && !s.result) {
        b.link("drive-map",mini,0,"TAB   Circuit map");
        f.actions["drive-map"]=[&f]{driveKey(f,VK_TAB);};
    }
    if (const auto message=notice(f,s);!message.empty()) {
        float w=std::clamp(float(52+message.size()*10),121.f,615.f);
        plate(b,{640-w*.5f,27,w,43},lap->invalid?red:dark);
        b.label(640,42,message,12,card,Face::mono,w-25,Align::centre,.38f);
    }
}

void instruments(Board& b,const Session& s) {
    const auto& c=s.race->cars.front();
    const auto& rig=s.race->vehicle(0);
    const bool v10=rig.engine.spec.engine.family==EngineFamily::v10;
    const int maximum=v10?16:11;
    const Point position{541,688};
    const auto needle=[&](double fraction,float length) {
        double angle=std::numbers::pi*(.75+1.5*fraction);
        return position+Point{float(std::cos(angle)),float(std::sin(angle))}*length;
    };
    plate(b,{540,639,250,93});
    b.ellipse(position+Point{2,4},72,72,0x1f2420,1,100);
    b.ellipse(position,71,71,0xbfbba4,1,100);
    b.ellipse(position,68,68,0x4d534b,1,100);
    b.ellipse(position,65,65,0x101c1d,1,100);
    for (int j=0;j<=(v10?32:44);++j) {
        const bool major=j%4==0;
        double t=j/(v10?32.:44.);
        const auto col=t>.86?orange:card;
        b.rule(needle(t,60),needle(t,major?51.f:56.f),col,major?1.6f:1.f);
        if (major) {
            auto p=needle(t,41);
            b.label(p.x,p.y-6,std::to_string(j/(v10?2:4)),11,col,Face::mono,25,Align::centre);
        }
    }
    const auto& motor=rig.engine.spec;
    const auto revFraction=std::clamp((c.rpm-motor.idleRpm)/(motor.redlineRpm-motor.idleRpm),0.,1.);
    const auto cue=ignitionCue(s);
    const auto rpm=cue?cue->rpm:v10?std::lerp(double(motor.engine.idleRpm),double(motor.engine.redlineRpm),revFraction):c.rpm;
    const auto angle=std::clamp(rpm/(1000*maximum),0.,1.);
    b.rule(needle(angle,-10),needle(angle,49),orange,2.5f);
    b.ellipse(position,5,5,line);b.ellipse(position,2.5f,2.5f,dark);
    b.label(541,708,"×1000",8,silver,Face::mono,50,Align::centre);
    b.label(541,720,"RPM",10,silver,Face::mono,50,Align::centre);
    b.title(670,651,digits(int(std::lround(std::abs(c.speed)*3.6)),3),36,card,112,Align::centre);
    b.title(751,651,gear(c),36,c.rpm>.93*c.redline?orange:gold,60,Align::centre);
    b.rule({716,654},{716,716},edge);
    b.label(670,706,"KM/H",12,silver,Face::mono,89,Align::centre,2);
    b.label(751,706,"GEAR",12,silver,Face::mono,74,Align::centre,1);
}

void duelHud(Front& f,const Session& s) {
    auto& b=f.b;
    const auto& race=*s.race;
    const auto& c=race.cars.front();const auto& other=race.cars.back();
    plate(b,{18,162,251,88});
    b.title(32,181,"P"+std::to_string(c.position),34,c.position==1?mint:card,59);
    b.rule({94,175},{94,237},edge);
    b.label(109,178,"LAP  "+digits(c.lap)+" / "+digits(race.lapCount()),16,card,Face::mono,145);
    const auto d=race.progress(0)-race.progress(1);
    const auto gap=s.result?"FINISHED":s.countdown?"STANDING START":other.finished?"09 FINISHED":other.retired?"09 RETIRED":
        std::abs(d)<1?"SIDE BY SIDE":fixed(std::abs(d),0)+" m "+(d>0?"AHEAD":"BEHIND");
    b.label(109,214,gap,15,gold,Face::mono,145);
    if (s.result || (s.countdown==0 && race.elapsed>.75)) return;
    float top=course(s).adelaide && s.showScene?12.f:112.f;
    plate(b,{513,top,254,109});
    for (int i=0;i<3;++i) {
        const Point p{574.f+66*i,top+39};
        auto colour=s.countdown?s.countdown<=120*(3-i)?orange:0x45372c:mint;
        b.ellipse(p,26,26,0x061112);
        b.ellipse(p,21,21,colour);b.ellipse(p+Point{-4,-6},10,10,mix(colour,card,.11f));
    }
    b.label(640,top+78,s.countdown?"HOLD W TO LAUNCH":"GO!",13,card,Face::mono,219,Align::centre,2);
    if (!s.countdown || !s.showScene || s.lens==Lens::cockpit) return;
    auto* renderer=engine(f);
    const auto player=renderer->project(0,.35f),rival=renderer->project(1,.35f);
    for (int i=0;i<2;++i) {
        const auto& projected=i?rival:player;
        if (projected[2]<=0 || !full.contains({projected[0]*1280,projected[1]*768})) continue;
        const Point p{projected[0]*1280,projected[1]*768};
        const auto direction=(projected[0]> (i?player[0]:rival[0]))?1.f:-1.f;
        const Point at{std::clamp(p.x+150*direction,60.f,1220.f),std::clamp(p.y+19,275.f,599.f)};
        auto colour=i?orange:mint;
        b.rule(p,at,dark,4);b.rule(p,at,colour,2);plate(b,{at.x-46,at.y-16,92,32});
        b.label(at.x,at.y-6,i?"09  AI":"07  YOU",12,colour,Face::mono,85,Align::centre);
    }
}

void strip(Front& f,Box box,std::string caption) {
    plate(f.b,box);
    f.b.label(box.x+14,box.y+13,caption,11,card,Face::mono,box.w-28);
}

void pitBoard(Front& f,Session& s) {
    auto& b=f.b;
    b.rect(full,0x081818,.57f);
    b.rect({363,108,554,527},paper);b.border({371,116,538,511},ink);
    emblem(b,{394,140},6,red);
    const std::string_view label=s.mode==Mode::duel?"HEAD TO HEAD":s.watchingV10()?
        (course(s).suzuka()?"SUZUKA V10   /   AI DRIVING":"ADELAIDE V10   /   AI DRIVING"):"PRIVATE TEST";
    b.label(445,140,std::string(label)+"   /   PAUSED",14,red,Face::mono,419,Align::left,1);
    b.title(394,180,"PIT BOARD",45,ink,489);b.rule({394,246},{886,246},ink);
    const std::pair<std::string_view,std::string_view> controls[]{
        {"W / S","Throttle / brake"},{"A / D","Steer (arrows also work)"},{"Q / E","Shift down / up (1 > N > R)"},
        {"V / X","Change camera / toggle 3D"},{"F3","Aircraft / live feed"},{"C / TAB","North or car up / whole track"},
        {"+ / -","Zoom"},{"M / F11","Toggle sound / fullscreen"},{"I","Ignition when stopped"}
    };
    int row=0;
    for (int i=s.watchingV10()?3:0;i<(s.mode==Mode::solo?9:8);++i) {
        float y=258+23.f*row++;
        b.label(394,y,controls[i].first,14,teal,Face::mono,124);
        b.label(528,y,controls[i].second,15,ink,Face::bold,350);
    }
    b.primary("drive-resume",{392,478,496,63},"RESUME",VK_ESCAPE,"ESC");
    f.actions["drive-resume"]=[&f,&s]{pause(f,s);};
    f.button({"drive-restart","RESTART   R",'R'},{392,555,241,48},[&f,&s]{reset(f,s);});
    f.button({"drive-garage","GARAGE   G",'G'},{647,555,241,48},[&f,&s]{leave(f,s);});
}

void resultCard(Front& f,Session& s) {
    auto& b=f.b;
    auto& race=*s.race;
    auto& player=race.cars.front();const auto& ai=race.cars.back();
    const auto first=player.retired || (ai.finished && race.finishTime(1)<race.finishTime(0))?1u:0u;
    const auto second=1-first;
    b.rect(full,dark,.63f);
    b.rect({308,134,664,490},paper);b.border({316,142,648,474},ink);
    emblem(b,{344,171},6,red);
    b.label(390,174,"RACE RESULT",15,red,Face::mono,205,Align::left,2);
    b.label(936,174,title(s)+"   /   "+std::to_string(race.lapCount())+(race.lapCount()==1?" LAP":" LAPS"),15,dim,Face::mono,339,Align::right);
    b.title(344,213,player.retired?"RETIRED":first==0?"VICTORY":"SECOND PLACE",52,ink,590);
    b.rule({344,289},{936,289},ink);
    b.label(344,308,"POS",13,dim);b.label(416,308,"DRIVER",13,dim);
    b.label(739,308,"BEST LAP",13,dim,Face::mono,106,Align::right);
    b.label(936,308,"TIME / GAP",13,dim,Face::mono,130,Align::right);
    for (unsigned i:{first,second}) {
        const auto& car=race.cars[i];
        const bool winner=i==first;
        const float y=345.f+(winner?0.f:58.f);
        b.title(344,y,car.retired?"DNF":winner?"01":"02",25,i?red:teal,67);
        b.label(416,y+7,i?"09   NEURAL AI":"07   YOU",15,i?red:teal,Face::mono,169);
        b.label(739,y+7,clockText(car.best),17,ink,Face::mono,141,Align::right);
        std::string when;
        if (car.retired) when=upper(race.live()->entries[i].reason);
        else if (winner) when=car.finished?clockText(race.finishTime(i)):"ON TRACK";
        else if (car.finished) when="+"+fixed(race.finishTime(i)-race.finishTime(first),3)+" s";
        else when="+"+fixed(std::max(1.,std::abs(race.progress(0)-race.progress(1))),0)+" m";
        b.label(936,y+7,when,17,ink,Face::mono,177,Align::right);
        b.rule({344,y+41},{936,y+41},line);
    }
    b.label(344,474,"RIVAL   /   "+std::string(paceNames[s.pace]),14,dim,Face::mono,275);
    b.label(936,474,"CAR CONTACTS   "+digits(int(race.live()->contacts)),14,dim,Face::mono,230,Align::right);
    f.button({"drive-garage","GARAGE   G",'G'},{344,528,166,59},[&f,&s]{leave(f,s);});
    f.button({"drive-setup","SETUP",'H'},{522,528,158,59},[&f,&s]{leave(f,s,true);});
    b.primary("drive-rematch",{692,528,244,59},"REMATCH",'R',"R");
    f.actions["drive-rematch"]=[&f,&s]{reset(f,s);};
}
}

void drawGate(Front& f,Session& s) {
    if (!s.showScene || s.watchingV10() || (s.lens==Lens::helicopter && s.alongside)) return;
    const auto* t=s.race->lapTimer(0);
    if (!t->nextGate) return;
    const auto& c=course(s);
    const auto& gate=c.gates[t->nextGate];
    const auto across=gate.forward.right();
    const auto level=c.drivingHeight(gate.center.x,gate.center.y,gate.elevation.value_or(0));
    auto project=[&](CircuitPoint p)->std::optional<Point> {
        const auto roadside=c.drivingHeight(p.x,p.y,gate.elevation.value_or(0));
        const float height=float((c.decks.empty()?roadside:std::clamp(roadside,level-.12,level+.12))+.20);
        const auto v=engine(f)->projectWorld(float(p.x),float(p.y),height);
        if (v[2]<=0) return {};
        Point projected{v[0]*1280,v[1]*768};
        return Box{-90,-90,1460,948}.contains(projected)?std::optional(projected):std::nullopt;
    };
    const auto middle=project(gate.center),upstream=project(gate.center+gate.forward*1.6);
    if (!middle || !upstream) return;
    for (int side:{-1,1}) {
        const auto p=side<0?gate.a:gate.b;
        const auto a=project(p+across*(1.0*side)),b=project(p+across*(3.0*side));
        const auto tip=project(p+across*(4.0*side));
        if (!a || !b || !tip) continue;
        f.b.rule(*a,*b,dark,6);f.b.rule(*a,*b,gold,3);
        arrow(f.b,*tip,std::atan2(upstream->y-middle->y,upstream->x-middle->x),gold,8);
    }
}

void runningPage(Front& f,Session& s) {
    auto& b=f.b;
    const auto& car=s.race->cars.front();
    const auto& rig=s.race->vehicle(0);
    if (s.overview) {
        b.title(32,21,title(s),18,card,350);
        b.label(640,24,currentTime(s),18,card,Face::mono,280,Align::centre);
        b.label(1248,25,"TAB   /   RETURN TO CAR",12,card,Face::mono,329,Align::right);
        const auto position=s.mode==Mode::duel?"P"+std::to_string(car.position)+"   /   LAP "+std::to_string(car.lap)+" OF "+std::to_string(s.race->lapCount()):"";
        b.label(640,732,position,15,card,Face::mono,360,Align::centre);
        b.label(32,731,lapLabel(s),12,gold);
        b.label(1248,731,fixed(std::abs(car.speed)*3.6,0)+" KM/H   /   GEAR "+gear(car),12,card,Face::mono,320,Align::right);
    } else {
        drawGate(f,s);
        if (s.showScene && s.lens==Lens::cockpit) {
            const bool v10=rig.engine.spec.engine.family==EngineFamily::v10;
            auto dials=car;
            if (const auto cue=ignitionCue(s);cue && !v10) dials.rpm=cue->rpm;
            if (rig.engine.spec.year!=1989 || f.state<int>("pedals")!=2)
                cockpitPanel(b,full,dials,rig,teal,engine(f)->rearImage(),v10);
        }
        else instruments(b,s);
        timing(f,s);
        if (s.mode==Mode::duel) duelHud(f,s);
        if (rig.engine.spec.turbo) {
            plate(b,{18,651,144,42});
            b.label(32,665,"BOOST  "+fixed(rig.engine.boost(),2)+" BAR",12,gold,Face::mono,118);
        }
        strip(f,{18,710,337,39},s.watchingV10()?"ESC  Pause    R  Restart    AI  V10":"ESC  Pause    R  Restart    Q/E  Shift");
        const auto cameras=f.b.software()?std::string("SOFTWARE VIEW   C  AXIS   TAB  MAP"):s.showScene && s.lens==Lens::helicopter?
            std::string("V  HELICOPTER   F3  ")+(s.alongside?"LIVE FEED":"AIRCRAFT")+"   TAB  MAP":
            "V  "+std::string(s.showScene?cameraName(s.lens):"CLASSIC")+"   C  Axis   TAB  Map   X  "+(s.showScene?"2D":"3D");
        strip(f,{913,710,349,39},cameras);
    }
    if (s.result) resultCard(f,s);
    else if (s.paused) pitBoard(f,s);
}

void entryPage(Front& f,Session& s) {
    auto car=worksExhibition(f,0);
    auto& b=f.b;
    b.header("HEAD TO HEAD",car.spec.year,"DF-01    /    OPENGL",false);
    b.rect({752,78,1,620},ink);b.rect({22,698,1236,1},ink);
    b.title(52,112,"DOWNFORCE",107,ink,666);
    b.rule({54,242},{722,242},ink);
    b.label(55,261,"STARTING GRID",12,red,Face::mono,292,Align::left,3);
    const auto engine=f.soundLab.fitted().value_or(car.spec.engine);
    b.label(720,261,std::string(engine.code)+"   /   SINGLE-SEATER",12,dim,Face::mono,249,Align::right,1.5f);
    for (int i=0;i<2;++i) {
        auto colour=i?red:teal;
        float y=365.f+154*i;
        b.rule({216,y},{713,y},line);
        for (float x:{224.f,706.f}) b.cross({x,y},12);
        for (float x:{346.f,543.f}) b.rule({x,y-70},{x,y+71},line);
        b.title(58,y-37,i?"09":"07",50,colour);
        b.label(60,y+30,i?"NEURAL AI":"YOU",12,ink,Face::mono,193,Align::left,1.5f);
        carPlan(b,{494,y},81,{i?9:7,colour});
    }
    for (float y:{442.f,602.f}) b.rule({56,y},{719,y},line);
    for (float x:{236.f,444.f}) b.rule({x,621},{x,680},line);
    auto stat=[&](float x,std::string_view label,std::string val) {
        b.label(x,627,label,11,dim,Face::mono,241,Align::left,1);
        b.label(x,652,val,18,ink,Face::bold,245);
    };
    stat(57,"OUTPUT",fixed(car.spec.peakHorsepower(),0)+" hp");
    stat(272,"MASS",fixed(car.spec.massKg,0)+" kg");
    stat(475,"TRANSMISSION",std::to_string(car.engine.gearbox?car.engine.gearbox->count:car.spec.gears)+"-speed manual");
    b.label(785,110,"RACE SETUP",14,red,Face::mono,390,Align::left,2);
    b.title(785,148,upper(f.circuit.name),43,ink,432);
    b.rule({785,215},{1220,215},line);b.rule({785,447},{1220,447},line);
    auto selector=[&](int& value,bool distance) {
        const auto caption=distance?(distances[value]==1?"1 LAP":std::to_string(distances[value])+" LAPS"):std::string(paceNames[value]);
        auto next=[&value](int dir){value=(value+3+dir)%3;};
        const float y=distance?350.f:245.f;
        const std::string id=distance?"distance":"pace";
        b.label(785,y-6,distance?"DISTANCE":"RIVAL PACE",13,dim,Face::mono,237,Align::left,2);
        b.label(1220,y-6,distance?"UP / DOWN":"LEFT / RIGHT",12,dim,Face::mono,164,Align::right);
        b.title(1003,y+34,caption,30,ink,273,Align::centre);
        f.button({id+"-","<",distance?VK_DOWN:VK_LEFT},{785,y+25,55,48},[next]{next(-1);});
        f.button({id+"+",">",distance?VK_UP:VK_RIGHT},{1165,y+25,55,48},[next]{next(1);});
    };
    selector(s.pace,false);selector(s.distance,true);
    ReferenceLap best;
    if (s.practice) for (const auto& lap:s.practice->trials)
        if (lap.lap && (!best.lap || (lap.clean()==best.clean()?lap.lap<best.lap:lap.clean()))) best=lap;
    b.label(785,471,"09   /   PRACTICE",15,red,Face::mono,236,Align::left,1);
    b.label(1220,471,!s.practice?"SUSPENDED":!best.lap?"UNPROVEN":best.clean()?"READY":"RUNOFF",14,teal,Face::mono,199,Align::right,1);
    b.label(785,508,!s.practice?"Practise again before the start":!best.lap?"No valid practice lap":best.clean()?"Best practice lap":"Best valid lap",18,ink,Face::bold,269);
    b.label(1220,508,best.lap?clockText(best.lap):"—",22,ink,Face::mono,158,Align::right);
    b.label(785,563,"You start in first gear. Hold W to launch.",15,dim,Face::bold,434);
    f.button({"garage","BACK",VK_ESCAPE},{785,608,110,69});
    if (s.practice) f.primary("duel-grid",{908,608,312,69},"TO GRID");
    else f.primary("duel",{908,608,312,69},"RUN PRACTICE");
    b.label(49,717,"WASD  DRIVE      Q / E  SHIFT      V  CAMERA      TAB  MAP      F11  FULLSCREEN",14,ink,Face::mono,822);
}
}
