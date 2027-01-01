#include "gl.hpp"
#include "adelaide_game.hpp"
#include "adelaide_wall.hpp"
#include "adelaide_tv_scene.hpp"
#include "front.hpp"
#include "hud.hpp"
#include "grid_walk.hpp"
#include <algorithm>
#include <format>

namespace df::desktop {
namespace {
using namespace ui;
constexpr Colour navy=0x101f28,night=0x0c171f,beam=0x75e4bf,snow=0xe9f3f1,amber=0xffc557,
                 blue=0x234356,flame=0xff8065,thin=0x3c5861;
constexpr int centre=640;
void stamp(Board& b,Box a,std::string_view text,Colour colour=amber,int size=15)
{
    b.rect(a,navy,.96f);b.rect({a.x,a.y,4,a.h},colour);
    b.label(a.cx()+2,a.cy()-size*.54f,text,size,colour,Face::mono,a.w-20,Align::centre);
}
void stripe(Board& b,float x,float y,const Team& team)
{
    b.rect({x,y,11,18},team.base);
    b.rect({x+6,y,5,18},team.trim);
}
Team colours(int number,const Renderer* renderer)
{
    if (renderer) return renderer->entry(number);
    const auto& team=tv::scene::team(number);
    return {std::string(team.name),team.base,team.trim};
}
void ladder(Board& b,const Game& game,const Renderer* renderer)
{
    const auto& race=game.race;
    const auto& v=game.view;
    const auto& car=race.cars.at(v.focus);
    const auto order=game.order(true);
    int count=std::min(5,int(order.size()));
    int first=std::clamp(int(std::ranges::find(order,v.focus)-order.begin())-2,0,int(order.size())-count);
    const auto& leader=race.cars[order.front()];
    const auto lead=race.progress(order.front());
    const auto* live=race.live();
    b.rect({25,24,242,65+29.f*count},night,.90f);
    b.rect({25,24,242,3},amber);
    b.title(36,35,game.solo?"ATTACK":game.field()?game.title():"SPRINT",19,white,128);
    auto lap=game.solo?std::to_string(car.lap):std::format("{}/{}",std::min(v.laps,leader.lap),v.laps);
    b.label(255,37,"LAP "+lap,16,amber,Face::mono,94,Align::right);
    b.rect({25,61,242,1},thin);
    b.label(36,69,"POS",12,beam);b.label(103,69,"CAR",12,beam);
    b.label(255,69,"TO P1",12,beam,Face::mono,100,Align::right);
    for (int p=0;p<count;++p) {
        int i=order[first+p];
        const auto& c=race.cars[i];
        bool selected=i==v.focus;
        const float y=89+29.f*p;
        auto paint=selected?amber:snow;
        if (selected) {b.rect({25,y,242,28},blue);b.rect({25,y,4,28},amber);}
        stripe(b,81,y+5,colours(c.number,renderer));
        b.label(36,y+5,digits(first+p+1),16,selected?amber:beam);
        b.label(103,y+5,"#"+digits(c.number),16,white);
        std::string gap;
        if (c.retired) {
            gap=live && live->entries[i].reason=="Disqualified"?"DSQ":"OUT";
            paint=flame;
        } else if (c.finished) gap="FLAG";
        else if (live && live->director.stewards[i].blackFlag) {gap="BOX";paint=flame;}
        else if (first+p==0) gap="LEADER";
        else gap="+"+fixed(std::max(0.,lead-race.progress(i)),0)+" m";
        b.label(255,y+6,gap,15,paint,Face::mono,107,Align::right);
    }
}
void result(Board& b,const Game& g,const Renderer* renderer)
{
    auto order=g.order(true);
    auto& race=g.race;
    const int rows=int(order.size()+1)/2;
    const float h=182+rows*35.f,y=384-h/2;
    b.rect({0,0,1280,768},black,.47f);
    b.rect({33,y,1214,h},night,.97f);
    b.rect({33,y,1214,5},amber);
    b.title(60,y+23,"RACE CLASSIFICATION",33,snow,650);
    b.label(1218,y+34,std::format("{}    /    1989    /    {} LAPS",g.title(),g.view.laps),16,amber,Face::mono,495,Align::right);
    double winner=0;
    for (int column=0;column<2;++column) {
        float x=56+596.f*column;
        b.rect({x,y+73,573,26},blue);
        for (const auto& [pos,name]:std::array<std::pair<int,const char*>,5>{{{9,"POS"},{67,"CAR"},{123,"CONSTRUCTOR"},{320,"BEST LAP"},{432,"RESULT"}}})
            b.label(x+pos,y+80,name,12,beam);
        for (int j=0;j<rows && column*rows+j<int(order.size());++j) {
            int pos=column*rows+j,i=order[pos];
            auto& car=race.cars[i];const auto team=colours(car.number,renderer);
            float top=y+99+35*j;
            if (j%2==0) b.rect({x,top,573,35},navy);
            auto colour=pos==0?amber:car.retired?flame:snow;
            b.label(x+9,top+9,digits(pos+1),16,colour);
            stripe(b,x+48,top+8,team);
            b.label(x+67,top+9,"#"+digits(car.number),16,white);
            b.label(x+123,top+9,upper(team.name),15,snow,Face::mono,182);
            b.label(x+320,top+9,clockText(car.best),15,snow,Face::mono,101);
            std::string detail="OUT";
            if (car.finished) {
                if (!pos) winner=race.finishTime(i);
                detail=pos?"+"+fixed(race.finishTime(i)-winner,3):clockText(winner);
            } else if (race.live()) detail=upper(race.live()->entries[i].reason);
            b.label(x+432,top+9,detail,15,colour,Face::mono,135);
        }
    }
    b.rect({56,y+h-61,1169,1},thin);
    b.button("again",{56,y+h-49,207,36},"R   RACE AGAIN",'R',Style::soft,{},15);
    b.button("home",{276,y+h-49,216,36},"ENTER   GARAGE",13,Style::soft,{},15);
    if (renderer && g.field() && winner>0)
        b.button("press",{909,y+h-49,316,36},"F10   PRESS CONFERENCE",VK_F10,Style::hot,{},15);
}
void prelude(Board& b,const Game& g)
{
    const auto& v=g.view;
    if (g.walk()) {
        const double t=v.gridTime;
        std::string title=v.startDelay?"START DELAYED   /   #07":std::string(g.title())+"   /   1989";
        const char* caption=v.startDelay?(t<5?"ENGINE STALLED":t<7.45?"RESTARTING":"CLEARING GRID"):
            t<adelaide::paradeEnd?"MEET THE GRID":t<adelaide::crankCue?"FINAL CHECKS":
            t<adelaide::clearCue?"START ENGINES":"GRID CLEAR";
        b.rect({32,641,406,91},night,.95f);b.rect({32,641,6,91},amber);
        b.label(55,656,title,16,amber);b.title(54,683,caption,29,white,370);
        stamp(b,{932,690,316,42},"SPACE   CUT TO LIGHTS",beam);
    } else {
        b.rect({491,34,298,70},black,.94f);
        for (int i=0;i<5;++i) {
            auto x=528.f+56*i;
            b.ellipse({x,69},22,22,i<v.lights?0xf93b25:0x492b2b);
            b.ellipse({x-4,64},13,9,i<v.lights?0xff6044:0x5b3233,.85f);
        }
    }
    if (g.field() && !v.startDelay) {
        const auto saf=g.race.live()->settings.safetyCar;
        const std::array<std::pair<const char*,bool>,4> choices{{
            {"F4   START DELAY",g.delayed},{"F5   SAFETY CAR",saf},{"F7   MEDICAL",g.drill==Drill::medical},
            {"F9   RED FLAG",g.drill==Drill::blockage}}};
        b.rect({978,26,270,135},navy,.92f);
        for (int i=0;i<4;++i) {
            auto [title,enabled]=choices[i];
            const float y=39+30.f*i;
            b.label(994,y,title,14,enabled?amber:white,Face::mono,185);
            b.label(1231,y,enabled?"ON":"OFF",14,enabled?amber:0x94acae,Face::mono,46,Align::right);
        }
    }
}
void lower(Board& b,const Game& g,const Renderer& renderer)
{
    const auto& race=g.race;const auto& v=g.view;
    const int focus=g.feed==Feed::incident && g.incident>=0?g.incident:v.focus;
    const auto& car=race.cars[focus];
    auto& team=renderer.entry(car.number);
    const bool running=v.phase==Phase::running;
    if (!g.overview) {
        b.rect({25,671,376,72},night,.93f);
        b.rect({25,671,6,72},team.trim);
        b.title(46,684,digits(car.number),40,white,65);
        b.label(115,685,upper(team.name),16,white,Face::mono,265);
        static constexpr std::array chassis{"FW13","640","B189","101","BT58","ORE-1","A11",
            "CG891","M189","JS33","BMS189","LC89","MP4/5"};
        b.label(115,712,std::format("{}   /   {} CYLINDERS",chassis.at((car.number-7)/2),
                race.vehicle(focus).engine.spec.engine.cylinders),13,amber,Face::mono,272);
        b.rect({936,671,319,72},night,.93f);b.rect({1249,671,6,72},beam);
        b.label(957,684,std::format("{:03} KM/H   {:05} RPM",int(std::round(std::abs(car.speed)*3.6)),int(std::round(car.rpm))),17,white,Face::mono,226);
        b.label(1231,684,"G"+std::to_string(car.gear),17,beam,Face::mono,39,Align::right);
        b.label(957,712,"LAST   "+clockText(car.last),14,amber);
        b.label(1231,712,v.muted?"MUTED":"LIVE",13,v.muted?flame:beam,Face::mono,80,Align::right);
    }
    if (running) {
        auto channel=g.overview?"CIRCUIT":g.classic?"CLASSIC":
                    !renderer.cameraTitle().empty()?std::string(renderer.cameraTitle()):
                    v.lens==Lens::portrait?"SIGMA":std::string(ui::driving::cameraName(v.lens));
        b.rect({976,26,278,63},night,.92f);
        b.label(990,36,g.field()?"GP1 TV":"LAP TIME",13,beam);
        b.label(1239,36,channel,13,amber,Face::mono,166,Align::right);
        b.label(990,57,clockText(g.solo?car.lapTime:race.elapsed),21,white,Face::mono,243);
    }
    if (race.live()) {
        const auto& live=*race.live();
        auto flag=live.director.phase;
        if (flag!=Flag::racing) {
            stamp(b,{440,31,400,40},upper(flagNames[int(flag)]),flag==Flag::red?flame:amber);
        }
        if (live.director.stewards[focus].blackFlag && !car.retired)
            stamp(b,{430,86,420,39},"BLACK FLAG   /   RETURN TO THE PITS",flame);
        for (auto it=live.events.rbegin();it!=live.events.rend();++it) {
            if (it->tick+360<race.ticks()) break;
            if (it->kind==LiveEvent::Kind::pass || it->kind==LiveEvent::Kind::penalty ||
                it->kind==LiveEvent::Kind::recovery || it->kind==LiveEvent::Kind::retired) {
                stamp(b,{421,687,438,40},"#"+digits(race.cars.at(it->driver).number)+"   "+upper(it->text),beam,14);
                break;
            }
        }
    }
}

void controls(Board& b,const Game& g)
{
    const bool stopped=g.view.phase==Phase::paused;
    b.rect({0,0,1280,768},black,.4f);
    b.rect({315,143,650,482},night,.98f);
    b.rect({315,143,650,5},amber);
    b.title(348,172,stopped?"PAUSED":std::string(g.title())+"    /    1989",36,white,573);
    b.label(932,185,"SEED  "+std::to_string(g.seed),14,beam,Face::mono,205,Align::right);
    b.rect({347,226,586,1},thin);
    auto entry=[&](int row,std::string_view key,std::string_view label) {
        b.label(350,248+row*36.f,key,14,amber,Face::mono,154);
        b.label(538,248+row*36.f,label,15,snow,Face::mono,389);
    };
    entry(0,"V  C  X  TAB","CAMERA    OVERHEAD    CLASSIC    MAP");
    entry(1,"[   ]    +   -","CHANGE DRIVER    /    ZOOM");
    entry(2,"J   H   0","DRIVER    HELMET    PEDAL CAMERA");
    entry(3,"F3  M  BACKSPACE","AIRCRAFT    SOUND    HIDE GRAPHICS");
    if (g.field()) {
        entry(4,"F1   T   F2","PIT WALL    TIMING    CALL CREW");
        entry(5,"F5   F6   F10","CONTROL    INCIDENT    GP1 TV");
        entry(6,"SHIFT + B","BLACK FLAG THE SELECTED CAR");
    }
    entry(7,"F8  R  G","PHOTOS    RESTART    GARAGE ON PAUSE");
    b.rect({347,550,586,1},thin);
    b.label(350,576,stopped?"SPACE   CONTINUE      G   GARAGE":"ESC   CLOSE      F12   PERFORMANCE",17,beam);
}
}

void Game::draw(ui::Front& front,Renderer& renderer,int w,int h)
{
    View camera=view;
    if (held['B'] && !held[VK_SHIFT]) camera.lens=Lens::rear;
    if (!spectator()) {
        renderer.draw(frame(),camera,w,h);
        listening=renderer.microphone();
        return;
    }
    auto& b=front.b;
    listening.reset();
    if (media() && view.phase!=Phase::paused) {
        studio.draw(television.frame(),b,w,h,view.muted);
        return;
    }
    adelaide::WallView wall;
    auto scene=frame();
    if (field()) {
        wall.feed=feed==Feed::wall;
        wall.timing=wallTiming;
        wall.since=feedStart;
        wall.rehearsal=rehearsal;
        scene.wall=&wall;
    }
    camera.hud=false;
    camera.wide=programme==Showcase::pair && race.elapsed<2.;
    if ((overview || classic) && !walk()) {
        map.overview=overview;map.carUp=view.orbit==0;map.zoom=view.zoom;
        map.focus=std::size_t(view.focus);
        b.begin(w,h);
        ui::driving::drawClassic(front,map,w,h);
    } else {
        if (feed==Feed::incident && incident>=0) {
            camera.focus=incident;
            camera.lens=Lens::incident;
        }
        if (feed==Feed::control) camera.lens=Lens::control;
        if (!walk() && feed==Feed::race) renderer.prepareAircraft(race.elapsed-countdown*tickSeconds,alongside);
        renderer.draw(scene,camera,w,h);
        listening=renderer.microphone();
        b.begin(w,h,false);
    }
    if (view.phase==Phase::flag) result(b,*this,&renderer);
    else if (view.phase==Phase::paused || help) controls(b,*this);
    else {
        if (view.hud) {
            if (!walk()) {
                if (!overview && feed==Feed::race) ladder(b,*this,&renderer);
                lower(b,*this,renderer);
            }
            if (wall.feed) {
                const auto pair=adelaide::wallPair(scene,view);
                b.rect({25,26,305,105},night,.94f);
                b.rect({25,26,305,3},amber);
                b.label(39,39,"PIT WALL",14,beam);
                for (int i=0;i<2;++i) {
                    const auto& r=pair[i];
                    const auto y=67+28.f*i;
                    b.label(39,y,std::format("#{:02}  P{:02}",r.number,r.position),15,
                            r.number==race.cars[view.focus].number?amber:white,Face::mono,99);
                    b.label(150,y,r.lapMs?clockText(*r.lapMs*.001):"--:--.---",14,snow,Face::mono,100);
                    b.label(316,y,adelaide::wallStatus(r.status),14,beam,Face::mono,54,Align::right);
                }
                stamp(b,{429,616,422,40},"F1   RETURN    T   TIMING    F2   CREW",beam,14);
            }
            if (feed==Feed::control)
                stamp(b,{472,622,336,40},"RACE CONTROL    F5   RETURN",beam);
            if (feed==Feed::incident && incident>=0)
                stamp(b,{429,622,422,40},"INCIDENT   /   #"+digits(incident+7)+"    F6   RETURN",flame);
            if (view.phase==Phase::lights) prelude(b,*this);
        }
        if (ttl>0) stamp(b,{398,558,484,42},upper(message),amber);
        if (view.stats)
            stamp(b,{970,610,285,39},std::format("{:.1f} FPS    /    {} TICKS",view.fps,race.ticks()),beam);
    }
    b.end();
}
void Game::drawSoftware(ui::Front& front,int w,int h)
{
    listening.reset();
    auto& b=front.b;
    if (!map.race) map.race=std::shared_ptr<Race>(std::shared_ptr<Race>{},&race);
    map.overview=overview;map.carUp=view.orbit==0;map.zoom=view.zoom;
    map.focus=std::size_t(view.focus);
    b.begin(w,h);
    ui::driving::drawClassic(front,map,w,h);
    if (view.phase==Phase::flag && spectator()) result(b,*this,nullptr);
    else if (view.hud || view.phase==Phase::paused || help) {
        const auto& car=race.cars[view.focus];
        if (race.cars.size()>1) ladder(b,*this,nullptr);
        stamp(b,{29,684,452,52},"#"+digits(car.number)+"    "+fixed(std::abs(car.speed)*3.6,0)+" KM/H    G"+
            std::to_string(car.gear)+"    "+fixed(car.rpm,0)+" RPM",beam);
        stamp(b,{961,27,291,47},(solo?"LAP   ":"RACE   ")+clockText(solo?car.lapTime:race.elapsed));
        stamp(b,{830,684,422,52},spectator()?"SOFTWARE VIEW    [ / ]  DRIVER    TAB  MAP":
              "SOFTWARE VIEW    C  AXIS    TAB  MAP",beam,13);
        if (view.phase==Phase::lights) prelude(b,*this);
        if (view.phase==Phase::grid) stamp(b,{390,24,500,47},"SPACE   DRIVE    ENTER   WATCH",amber);
        if (view.phase==Phase::paused || help)
            stamp(b,{308,333,664,94},spectator()?"SPACE   RESUME    G   GARAGE    [ / ]   DRIVER":
                  "SPACE   RESUME    R   RECOVER    ESC   GARAGE",amber);
        if (ttl>0) stamp(b,{380,619,520,43},upper(message),amber);
    }
    b.end();
}
} // namespace df::desktop
