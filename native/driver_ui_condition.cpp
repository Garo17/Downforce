#include "driver_ui_internal.hpp"
#include <algorithm>
#include <cmath>

namespace df::ui::driver_desk {
namespace {
constexpr std::array bottles{.4,.8,1.2};
constexpr std::array names{"SMALL","STANDARD","LARGE"};
constexpr std::array paces{"SAVE","NORMAL","PUSH"};
Colour load(double value) {return value>=.8?heat:value>=.55?gold:mint;}

void bodyMap(Board& b,float x,const DriverCondition& driver) {
    const Box map{x+18,296,316,188};
    b.rect(map,cell);
    b.border(map,cellLine);
    b.lattice({x+26,325,139,151},16,steel,.12f);
    small(b,x+30,309,"MUSCLE FATIGUE",steel);
    const Point head{x+91,334};
    constexpr Colour suit=0x203d40;
    auto polygon=[&](std::initializer_list<Point> outline,Colour edge) {
        std::vector<Point> translated;
        for (auto point:outline) translated.push_back(head+point);
        b.polygon(translated,suit);
        for (size_t i=0;i<translated.size();++i)
            b.rule(translated[i],translated[(i+1)%translated.size()],edge);
    };
    for (float side:{-1.f,1.f}) {
        polygon({{side*9,81},{side*22,81},{side*20,107},{side*16,134},{side*5,134},{side*6,109}},load(driver.legs));
        polygon({{side*19,36},{side*32,41},{side*38,69},{side*36,88},{side*27,88},{side*25,66}},load(driver.arms));
    }
    polygon({{-21,37},{-10,33},{10,33},{21,37},{25,51},{19,64},{22,82},{13,90},
             {-13,90},{-22,82},{-19,64},{-25,51}},0x708d8d);
    b.ellipse(head+Point{0,15},14,15,steel);
    b.ellipse(head+Point{0,15},13,14,suit);
    b.rect({head.x-10,head.y+11,20,7},cell);
    b.rule(head+Point{-9,12},head+Point{9,12},blue);
    b.rule(head+Point{0,40},head+Point{0,86},cellLine);
    b.rule(head+Point{-7,35},head+Point{7,35},load(driver.neck),3);
    constexpr std::array muscle{"NECK","ARMS","LEGS"};
    const std::array values{driver.neck,driver.arms,driver.legs};
    constexpr std::array anchors{Point{11,35},Point{35,66},Point{18,112}};
    for (int i=0;i<3;++i) {
        float y=341.f+51*i;
        const auto level=values[i];const auto colour=load(level);const auto point=head+anchors[i];
        b.rule(point,{x+146,y+4},cellLine);
        b.rule({x+146,y+4},{x+168,y+4},cellLine);
        b.ellipse(point,3,3,colour);
        small(b,x+179,y,muscle[i],steel);
        b.label(x+322,y-2,percent(level),15,colour,Face::mono,72,Align::right);
        b.meter({x+179,y+18,143,4},level,colour,cellLine);
    }
}

void fitnessChoice(Front& f,std::string id,Box area,std::string_view label,std::string_view note,Action call,
                   bool available,bool selected=false) {
    control(f,std::move(id),area,"",std::move(call),available,selected);
    auto& b=f.b;
    b.label(area.cx(),area.y+7,label,10,selected?card:available?ink:dim,Face::mono,area.w-13,Align::centre);
    b.label(area.cx(),area.y+24,note,9,selected?gold:dim,Face::mono,area.w-13,Align::centre);
}

void fitnessCard(Front& f,Box box,int i) {
    auto& b=f.b;const auto& w=run(f);const auto& d=w.condition(i);
    const float x=box.x,l=x+18,r=box.right()-18;
    const bool garage=preRace(f),race=liveRace(f),running=onTrack(f,i);
    sheet(f,box,i,garage?"GARAGE":location(w,i));
    b.rect({x+1,194,box.w-2,303},dark);
    small(b,l,209,"DRIVER CONDITION",steel);
    auto fault=d.fault();
    b.rect({x+352,204,208,22},cellLine);
    b.ellipse({x+363,215},3,3,fault.empty()?mint:gold);
    small(b,x+460,210,fault.empty()?garage?"BASELINE":"STABLE":upper(fault),fault.empty()?mint:gold,176,Align::centre);
    b.rule({l,233},{r,233},cellLine);
    constexpr std::array readings{"CORE TEMP","HEART RATE","HYDRATION","FATIGUE"};
    const std::array values{fixed(d.core)+"°C",fixed(d.heart,0)+" bpm",percent(1-d.deficit/1.6),percent(d.fatigue)};
    const std::array colours{card,card,blue,load(d.fatigue)};
    for (int n=0;n<4;++n) {
        float at=l+138*n;
        if (n) b.rule({at-9,242},{at-9,282},cellLine);
        small(b,at,245,readings[n],steel,123);
        b.label(at,264,values[n],22,colours[n],Face::mono,124);
    }
    bodyMap(b,x,d);
    b.rect({x+346,296,214,188},cell);
    b.border({x+346,296,214,188},cellLine);
    small(b,x+358,309,"STINT TELEMETRY",steel);
    constexpr std::array telemetry{"COCKPIT","LATERAL LOAD","BRAKE LOAD","FOCUS LOSS","SWEAT LOSS","BOTTLE"};
    const std::array metrics{fixed(d.cockpit,0)+"°C",fixed(std::abs(d.lateral))+" g",fixed(std::abs(d.braking))+" g",
        percent(d.impairment),fixed(d.sweat,2)+" L",fixed(d.bottle(),2)+" / "+fixed(bottles.at(d.size),2)+" L"};
    const std::array tones{card,card,card,load(d.impairment),blue,blue};
    for (int n=0;n<6;++n) {
        const float y=334.f+21*n+(n==5?9:0);
        small(b,x+358,y,telemetry[n],steel,107);
        b.label(r-10,y,metrics[n],11,tones[n],Face::mono,n==5?130.f:75.f,Align::right);
    }
    b.rule({x+358,441},{r-10,441},cellLine);
    b.meter({x+358,469,192,4},d.bottle()/bottles.at(d.size),blue,cellLine);
    small(b,l,513,"DRIVER PROFILE",teal);
    constexpr std::array stat{"STRENGTH","ENDURANCE","HEAT TOL.","FOCUS","RECOVERY","EXPERIENCE"};
    const auto& p=d.profile;
    const std::array traits{p.strength,p.endurance,p.heat,p.concentration,p.recovery,p.experience};
    for (int n=0;n<6;++n) {
        const float at=l+92*n;
        small(b,at,539,stat[n],dim,84);
        b.label(at,555,percent(traits[n]),15,ink,Face::mono);
        b.meter({at,578,82,3},traits[n],teal,line);
    }
    b.rule({l,590},{r,590},line);
    const std::string id=std::to_string(i);
    const int pace=garage?d.pace:w.requestedOrder(i).pace;
    if (garage || race) {
        small(b,l,600,garage?"BOTTLE SETUP":"PACE ORDER",teal);
        small(b,x+288,600,"HYDRATION",teal);
        constexpr std::array paceNotes{"EASE OFF","RACE PACE","ATTACK"};
        for (int n=0;n<3;++n) {
            fitnessChoice(f,"fitness-"+std::to_string(n)+"-"+id,{l+86*n,615,82,40},garage?names[n]:paces[n],
                garage?fixed(bottles[n])+" L":paceNotes[n],[&f,i,n,garage] {
                if (garage) order(f,Command::bottle,i,Json::array({n,run(f).condition(i).automatic}));
                else order(f,Command::order,i,journal::orderChange(OrderField::pace,n));
            },garage?n!=d.size:running&&n!=pace,garage?n==d.size:n==pace);
        }
        if (race) {
            const bool canDrink=running && d.bottle()>1e-6 && d.cooldown<=0 && d.absorbing<.1;
            fitnessChoice(f,"fitness-drink-"+id,{x+288,615,131,40},"DRINK NOW","MANUAL SIP",
                [&f,i]{order(f,Command::drink,i);},canDrink);
            const auto hint=d.bottle()<1e-6?"BOTTLE EMPTY":d.cooldown>0?"NEXT SIP IN "+fixed(std::ceil(d.cooldown),0)+" s":
                !canDrink?"COMMANDS LOCKED":fixed(std::min(100.,d.bottle()*1000),0)+" ml PER SIP";
            small(b,x+288,666,hint,dim);
        }
        float at=x+(garage?288:424);
        fitnessChoice(f,"fitness-auto-"+id,{at,615,r-at,40},"AUTO DRINK",d.automatic?"ON":"OFF",[&f,i] {
            const auto& setup=run(f).condition(i);
            order(f,Command::bottle,i,Json::array({setup.size,!setup.automatic}));
        },garage||running,d.automatic);
    } else {
        small(b,l,600,w.complete()?"FINAL READINGS":"INSPECTION ONLY",teal);
        b.label(l,629,std::string("PACE   ")+paces[pace]+"    /    AUTO DRINK   "+(d.automatic?"ON":"OFF"),14,ink);
    }
}

struct Guidance {std::string_view mood,quote,note,advice;};
constexpr std::array guidance{
    Guidance{"Settled","I have a rhythm now.","Holding a steady rhythm.","Give the driver space or ask for a measured attack."},
    Guidance{"Confident","I can go quicker.","Committing early and finding gaps.","A good moment to attack if the car can take it."},
    Guidance{"Under pressure","Working hard here.","Late corrections are creeping in.","Calm the driver down before asking for more."},
    Guidance{"Frustrated","Cannot find a rhythm.","Trying to force a move.","Ask for focus or give the driver space."},
    Guidance{"Shaken","I need a moment.","Tentative since the incident.","Encourage the driver to rebuild confidence."},
    Guidance{"Overwhelmed","I'm struggling here.","Struggling to judge braking points.","Calm the driver down or bring the car home."},
    Guidance{"Hesitant","I'm taking it carefully.","Backing out of moves early.","Encourage the driver before asking for a pass."}
};
std::string_view cue(const Weekend& w,int car) {
    const auto& mind=w.team().mind(car);
    if (!w.started() || w.countdown()) return mind.pressure>.45 || mind.frustration>.55?"Grid tension":"On the grid";
    if (w.race().visiting(car)) return "In the pits";
    if (mind.shock>.25) return mind.nearMiss?"Near miss":"Incident";
    if (w.race().environment()->rain>.03) return "Rain";
    if (w.condition(car).impairment>.35) return "Driver fatigue";
    if (w.report().run==Run::qualifying) return "Qualifying";
    if (w.report().run==Run::race && w.race().cars[car].lap>=w.spec().laps) return "Final lap";
    if (mind.frustration>.45) return "Stuck in traffic";
    if (mind.pressure>.56) return "Rival nearby";
    return "Clear track";
}
void radioIcon(Board& b,float x,float y) {
    b.border({x,y,50,50},cellLine);
    b.ellipse({x+25,y+25},13,14,gold);
    b.ellipse({x+25,y+25},11,12,cell);
    b.rect({x+11,y+25,29,15},cell);
    b.rect({x+11,y+25,5,11},gold);b.rect({x+35,y+25,5,11},gold);
    b.rule({x+37,y+35},{x+37,y+40},gold,2);b.rule({x+37,y+40},{x+26,y+40},gold,2);
}
void mindCard(Front& f,Box box,int i) {
    using R=office::RadioCall;
    constexpr std::array calls{R::encourage,R::calm,R::press,R::focus,R::home,R::quiet};
    constexpr std::array labels{"ENCOURAGE","CALM DOWN","APPLY PRESSURE","STAY FOCUSED","BRING IT HOME","LEAVE ALONE"};
    constexpr std::array ids{"encourage","calm","press","focus","home","quiet"};
    const auto& w=run(f);const auto& d=w.team().mind(i);
    auto& b=f.b;
    float x=box.x,l=x+18,r=box.right()-18;
    sheet(f,box,i,location(w,i));
    b.rect({x+1,194,box.w-2,226},dark);
    small(b,l,215,"ATTITUDE",steel);
    small(b,x+310,215,"TRACK CUE",steel);
    b.rule({x+290,213},{x+290,268},cellLine);
    b.title(l,236,d.mood(),29,card,260);
    b.label(x+310,242,cue(w,i),23,gold,Face::bold,248);
    b.rect({l,283,542,119},cell);
    b.border({l,283,542,119},cellLine);
    radioIcon(b,x+32,312);
    const auto found=std::ranges::find(guidance,d.mood(),&Guidance::mood);
    const auto& g=found==guidance.end()?guidance.front():*found;
    small(b,x+98,300,"DRIVER RADIO",steel);
    b.label(x+98,331,"“"+upper(g.quote)+"”",18,card,Face::bold,445);
    if (d.remaining>0) {
        small(b,x+98,371,"REPLY",steel);
        b.label(x+153,372,d.reluctant?"Reluctant":"Understood",12,mint,Face::body,390);
    }
    small(b,l,433,"ENGINEER'S NOTE",teal);
    b.label(l,455,g.note,16,ink,Face::body,542);
    small(b,l,491,"PIT WALL ADVICE",teal);
    b.label(l,513,g.advice,16,ink,Face::body,542);
    b.rule({l,540},{r,540},line);
    small(b,l,550,"RADIO ORDERS",teal);
    const bool available=onTrack(f,i);
    small(b,r,550,available?d.cooldown>0?"NEXT CALL IN "+fixed(std::ceil(d.cooldown),0)+" s":"CHOOSE A CALL":
        "AVAILABLE IN THE RACE",dim,224,Align::right);
    for (int n=0;n<6;++n) {
        auto call=calls[n];
        control(f,"mind-"+std::string(ids[n])+"-"+std::to_string(i),{l+183*(n%3),570.f+48*(n/3),176,41},labels[n],
            [&f,i,call]{order(f,Command::radio,i,int(call));},available&&(call==R::quiet||!d.cooldown),
            d.call==call && d.remaining>0);
    }
}
}

void fitness(Front& f) {
    heading(f,Panel::fitness);
    fitnessCard(f,leftSheet,0);fitnessCard(f,rightSheet,1);
    footer(f,lab(run(f),Panel::fitness)&&preRace(f)?"1986 STINT TEST    /    07 starts tired. 08 is rested. Esc then R to race.":
        preRace(f)?"Each extra 0.4 L adds 0.4 kg. Bottles refill between sessions.":
        liveRace(f)?"Save pace reduces physical effort. Hydration recovers gradually after a sip.":"Readings only. Pace orders are available in the race.");
}
void mind(Front& f) {
    heading(f,Panel::mind);
    mindCard(f,leftSheet,0);mindCard(f,rightSheet,1);
    footer(f,lab(run(f),Panel::mind)&&preRace(f)?"1988 PRESSURE TEST    /    07 is under pressure. 08 is frustrated. Esc then R to race.":
        "Leave Alone cancels the current call.",{Panel::team});
}
} // namespace df::ui::driver_desk
