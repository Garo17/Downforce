#include "staff_ui_internal.hpp"
#include "mechanics.hpp"
#include <numeric>

namespace df::ui::personnel {
namespace {

constexpr std::array<std::string_view,32> engineerNames{
    "Nora Vale","Theo Lane","Elio Rota","Franz Keller","Celeste Vidal","Tom Price","Martin Wirth","Lou Morel",
    "Ren Ito","Mick Cole","Ruth Pearce","Oscar Reyes","Anna Weiss","Leo Galli","Jean Clerc","Simon Holt",
    "Ken Tanaka","Roy Clarke","Isla Webb","Remy Blin","Vic Sutton","Paul Beard","Marco Poli","Noel Reed",
    "Sam Mercer","Clara Haas","Evan Hughes","Arne Vogel","Andre Serra","Luc Meier","Frank Wells","Robin Stone"};

std::string engineerName(const Json& person) {return std::string(engineerNames.at(person["uid"].get<std::size_t>()));}
const Json& engineer(const Json& staff,int slot,bool candidate=false) {
    return staff["people"].at(staff[candidate?"shortlist":"seats"].at(static_cast<std::size_t>(slot)).get<std::size_t>());
}
std::string termText(int term) {return std::to_string(term)+(term==1?" year":" years");}
Colour selectedColour(bool active) {return active?card:ink;}
void stateHeader(Sheet& ui,std::string_view section,std::string_view title,std::string phase){
    ui.header(section);
    ui.title(51,124,title,40);
    ui.text(1221,111,std::to_string(ui.c.year())+"   /   "+phase,15,teal,Face::mono,306,Align::right,1);
    ui.available();
}
void selectKeys(Sheet& ui,std::string_view prefix,int current,int count,std::function<void(int)> select) {
    ui.hotkey(std::string(prefix)+"-up",VK_UP,[=]{select(wrap(current-1,count));});
    ui.hotkey(std::string(prefix)+"-down",VK_DOWN,[=]{select(wrap(current+1,count));});
}
void reviewRows(Sheet& ui,Box box,std::string_view title,std::string_view subtitle,float first,float step,
                std::initializer_list<std::pair<std::string,std::string>> rows) {
    ui.darkBox(box);
    ui.title(box.x+25,box.y+41,title,35,card,box.w-50);
    ui.text(box.x+25,box.y+84,subtitle,20,mint,Face::bold,box.w-50);
    ui.lineAt(first-26,box.x+25,box.right()-25,steel);
    for (const auto& [label,value]:rows) {
        ui.field(box.x+25,first,box.w-50,label,value,card);
        first+=step;
    }
}
void cardRating(Sheet& ui,float x,float y,std::string_view label,int value,float labelWidth,float width,Colour colour=mint) {
    ui.text(x,y,label,15,card,Face::bold,labelWidth-4);
    ui.b.meter({x+labelWidth,y-3,width,6},value/100.,colour,steel);
    ui.text(x+labelWidth+width+26,y,std::to_string(value),15,card,Face::mono,28,Align::right);
}
void engineerDesk(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto& staff=c.season()["staff"];
    const bool review=f.page=="staff-engineer-review", swap=f.page=="staff-engineer-swap", pending=review||swap;
    stateHeader(ui,"CAREER / PERSONNEL","RACE ENGINEERS",c.winter()?"WINTER MARKET":"SEASON ROSTER");
    s.engineerRow=std::clamp(s.engineerRow,0,int(staff["shortlist"].size()));
    const auto& incumbent=engineer(staff,s.engineerSeat);
    const auto& person=s.engineerRow?engineer(staff,s.engineerRow-1,true):incumbent;
    const int uid=person["uid"].get<int>();
    const auto quote=office::engineerQuote(c,s.engineerSeat,uid,s.engineerYears);
    const auto swapIssue=c.retired() || c.complete()?"The team office reopens in winter.":locked(c)?"Finish the current weekend first.":"";
    const auto choose=[&s,term=incumbent["years"].get<int>()](int row){s.engineerRow=row;s.engineerYears=row?1:std::min(3,term+1);};
    for (int car=0; car<2; ++car) {
        const float x=51.f+594.f*car;
        const Box box{x,164,576,120};
        const bool active=car==s.engineerSeat;
        const auto& member=engineer(staff,car);
        const int driver=c.document()["market"]["seats"].at(car).value("driver",-1);
        const int pay=member["salary"].get<int>(), years=member["years"].get<int>();
        b.rect(box,active?teal:card);b.rect({x,164,6,120},active?gold:line);
        const Colour col=selectedColour(active),accent=active?mint:teal;
        ui.text(x+22,190,"CAR "+digits(7+car)+"   /   "+(driver<0?"Vacant driver seat":driverName(c,driver)),17,col,Face::mono,401);
        ui.title(x+21,225,upper(engineerName(member)),31,col,401);
        ui.text(x+22,258,(pay?money(pay)+" / yr":"In-house")+"   /   "+(years?termText(years)+" left":"Expired"),16,accent);
        ui.text(x+553,209,"CHEMISTRY",15,accent,Face::mono,120,Align::right);
        int chemistry=driver<0?0:23+member["understanding"].get<int>()/3+(member["uid"].get<int>()*7+driver*11)%13;
        if (driver>=0) for (const auto& pair:member["bonds"].as_array())
            if (pair.at(0)==Json(driver)) {chemistry=pair.at(1).get<int>();break;}
        ui.title(x+553,245,driver<0?"—":std::to_string(chemistry)+"%",31,col,120,Align::right);
        if (!pending) ui.row("engineer-seat-"+std::to_string(car),box,[&s,car,years]{s.engineerSeat=car;s.engineerRow=0;s.engineerYears=std::min(3,years+1);},'7'+car);
    }
    if (pending) {
        ui.back("staff","CANCEL");
        const Box box{51,303,1170,350};
        if (swap) {
            reviewRows(ui,box,"SWAP ENGINEERS?","Both engineers will move to the other car.",433,43,
                {{"Car 07",engineerName(engineer(staff,1))},{"Car 08",engineerName(engineer(staff,0))},{"Cost",money(0)}});
            if (std::string_view(swapIssue).empty()) ui.primary("staff-confirm-swap","CONFIRM SWAP",[&f,&s]{
                f.edit(office::swapEngineers,"Race engineers swapped between cars 07 and 08.");
                s.engineerRow=0;s.engineerYears=std::min(3,engineer(f.book->season()["staff"],s.engineerSeat)["years"].get<int>()+1);f.go("staff");});
            else ui.text(76,630,swapIssue,17,brass,Face::bold);
        } else {
            reviewRows(ui,box,s.engineerRow?"REVIEW HIRE":"REVIEW EXTENSION",engineerName(person)+"   /   Car "+digits(7+s.engineerSeat),433,43,
                {{"Contract term",termText(s.engineerYears)+" including this season"},{"Annual pay",money(quote.salary)},
                 {"Due on signing",money(quote.cost)},{"Available after signing",money(c.available()-quote.cost)}});
            if (quote.issue.empty() && !c.retired()) ui.primary("staff-confirm-engineer",s.engineerRow?"CONFIRM HIRE":"CONFIRM EXTENSION",[&f,&s,uid,name=engineerName(person)]{
                f.edit([=](Book& book){office::hireEngineer(book,s.engineerSeat,uid,s.engineerYears);},name+" assigned to car "+digits(7+s.engineerSeat)+".");
                s.engineerRow=0;s.engineerYears=std::min(3,s.engineerYears+1);f.go("staff");});
            if (!quote.issue.empty()) ui.text(76,630,quote.issue,17,brass,Face::bold,1120);
            else if (s.engineerRow) ui.text(76,630,engineerName(incumbent)+" will leave the team.",17,brass,Face::bold,1120);
        }
        ui.hint("Confirm to apply and save.");
        return;
    }
    ui.back("office","OFFICE");
    ui.button("crew",{758,102,195,43},"PIT CREW   U",'U',[&f]{f.backPage="staff";f.go("crew");});
    ui.nav("strategist",{558,102,187,43},"STRATEGIST   I",'I');
    selectKeys(ui,"engineer",s.engineerRow,int(staff["shortlist"].size())+1,choose);
    ui.title(51,320,"FREE AGENTS",26);ui.text(607,322,"ANNUAL ASK",15,dim,Face::mono,180,Align::right,1);
    for (int i=0;i<int(staff["shortlist"].size());++i) {
        const float y=343.f+i*57;
        const auto& member=engineer(staff,i,true);
        const bool active=s.engineerRow==i+1;
        b.rect({51,y,576,53},active?teal:card);
        if (active) b.rect({51,y,6,53},gold);
        ui.title(72,y+26,upper(engineerName(member)),24,selectedColour(active),420);
        ui.text(607,y+26,money(member["salary"].get<int>()),18,selectedColour(active),Face::mono,96,Align::right);
        ui.row("engineer-row-"+std::to_string(i+1),{51,y,576,53},[choose,i]{choose(i+1);});
    }
    ui.lineAt(584,51,627);
    if (std::string_view(swapIssue).empty()) {
        ui.nav("staff-engineer-swap",{51,597,231,45},"SWAP ENGINEERS  S",'S');
        ui.text(299,619,"Exchange the two car assignments.",16,dim,Face::bold,328);
    } else ui.text(51,620,swapIssue,16,red,Face::bold,576);
    ui.darkBox({645,303,576,350});
    ui.text(665,328,s.engineerRow?"FREE AGENT":"ASSIGNED ENGINEER",15,brass,Face::mono,400,Align::left,1);
    ui.text(1200,328,"CAR "+digits(7+s.engineerSeat),16,mint,Face::mono,109,Align::right);
    ui.title(665,360,upper(engineerName(person)),35,card,534);
    ui.text(665,390,"MORALE "+person["morale"].dump()+"     LOYALTY "+person["loyalty"].dump(),16,mint);
    ui.lineAt(404,665,1200,steel);
    constexpr std::array<std::string_view,6> names{"Technical","Communication","Strategy","Composure","Understanding","Experience"};
    constexpr std::array<std::string_view,6> keys{"technical","communication","strategy","composure","understanding","experience"};
    for (int i=0;i<6;++i) cardRating(ui,665.f+272.f*(i/3),423.f+26.f*(i%3),names[i],person[keys[i]].get<int>(),138,77);
    ui.lineAt(491,665,1200,steel);
    if (!c.winter() || c.retired()) {
        ui.title(665,531,"CONTRACTS CLOSED",26,brass);
        ui.text(665,571,c.retired()?"This career is archived.":quote.issue,18,card,Face::bold,534);
        ui.hint("7 / 8  Car     ↑ / ↓  Engineer");
        return;
    }
    ui.text(665,519,"TERM",16,brass);
    for (int years=1;years<=3;++years) ui.button("engineer-term-"+std::to_string(years),{759.f+96.f*(years-1),503,89,33},
        std::to_string(years)+" YR",0,[&s,years]{s.engineerYears=years;},s.engineerYears==years?Style::selected:Style::soft);
    ui.hotkey("engineer-term-less",VK_LEFT,[&s]{s.engineerYears=std::max(1,s.engineerYears-1);});
    ui.hotkey("engineer-term-more",VK_RIGHT,[&s]{s.engineerYears=std::min(3,s.engineerYears+1);});
    ui.text(665,561,"NEW ANNUAL PAY",16,card);ui.text(665,587,"DUE ON SIGNING",16,card);
    ui.text(1200,561,quote.salary?money(quote.salary):"—",19,mint,Face::mono,180,Align::right);
    ui.text(1200,587,quote.salary?money(quote.cost):"—",19,mint,Face::mono,180,Align::right);
    ui.lineAt(604,665,1200,steel);
    if (quote.issue.empty()) {
        ui.text(665,629,s.engineerRow?"Replaces "+engineerName(incumbent)+" on car "+digits(7+s.engineerSeat)+".":"The new term includes this season.",17,card,Face::bold,534);
        ui.primary("staff-engineer-review",s.engineerRow?"REVIEW HIRE":"REVIEW EXTENSION",[&f]{f.go("staff-engineer-review");});
    } else b.body({665,609,534,39},quote.issue,16,brass,Face::bold,17);
    ui.hint("7 / 8  Car     ↑ / ↓  Engineer     ← / →  Term");
}

constexpr std::array<std::string_view,3> drillNames{"Stop drills","Procedure checks","Recovery day"};
constexpr std::array<std::string_view,3> drillEffects{
    "Builds speed and cohesion. Adds fatigue.","Builds precision and composure. Adds fatigue.","Reduces fatigue and lifts morale."};
void crewDesk(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto crew=Mechanics::load(c.season()["mechanics"]);
    const bool review=f.page=="staff-crew-review";
    const bool blocked=c.complete()||locked(c)||c.retired();
    const std::string common=blocked?"Finish the current weekend before changing crew.":crew.trained?"Crew have trained since the last race.":"";
    ui.header("CAREER / PIT CREW");
    ui.title(51,120,"PIT CREW",46);ui.text(52,159,"Six on duty · Two reserves",18,dim,Face::bold);
    const double fatigue=std::accumulate(crew.members.begin(),crew.members.begin()+6,0.,[](double total,const Mechanic& m){return total+m.fatigue;})/6.;
    const std::array values{std::to_string(crew.cohesion)+"/100",fixed(fatigue,0)+"/100",upper(serviceModes[crew.mode])};
    const std::array<std::string_view,3> summaries{"COHESION","ON-DUTY FATIGUE","STOP PACE"};
    for (int i=0;i<3;++i) {
        const float x=639.f+196.f*i;
        b.rect({x,100,190,67},dark);b.rect({x,100,190,3},i==2?gold:teal);
        ui.text(x+13,121,summaries[i],14,brass,Face::mono,164,Align::left,1);
        ui.title(x+12,147,values[i],25,card,167);
    }
    if (review) {
        ui.back("crew","CANCEL");
        const int cost=drillCost[s.drill];
        const auto issue=!common.empty()?common:c.available()<cost?"Insufficient funds after driver reserves.":"";
        ui.darkBox({51,185,1170,468});
        ui.text(80,222,"CONFIRM CREW TRAINING",16,brass,Face::mono,400,Align::left,1);
        ui.title(79,276,upper(drillNames[s.drill]),46,card,1100);
        ui.text(80,326,drillEffects[s.drill],22,mint,Face::bold,1100);
        ui.lineAt(354,80,1193,steel);
        ui.field(80,388,1113,"Participants","All eight mechanics",card);
        ui.field(80,442,1113,"Cost",cost?money(cost):"Free",card);
        ui.field(80,496,1113,"Available after training",money(c.available()-cost),card);
        ui.text(80,585,"This uses your one crew session between races.",20,card,Face::bold,1100);
        if (issue.empty()) ui.primary("staff-confirm-training","CONFIRM TRAINING",[&f,&s,job=s.drill]{
            f.edit([job](Book& book){book.trainCrew(static_cast<Drill>(job));},std::string(drillNames[job])+" completed.");
            s.crewMark=-1;f.go("crew");});
        else ui.text(80,620,issue,18,brass,Face::bold,1113);
        ui.hint("Confirm to train and save.");
        return;
    }
    if (s.crewMark>=0) ui.button("crew-clear",{51,687,168,43},"ESC  CLEAR",VK_ESCAPE,[&s]{s.crewMark=-1;});
    else ui.back(s.crewReturn,s.crewReturn=="staff"?"PERSONNEL":"OFFICE");
    ui.hotkey("crew-staff",'P',[&f]{f.go("staff");});
    selectKeys(ui,"crew",s.crewRow,8,[&s](int row){s.crewRow=row;});
    b.rect({51,185,700,34},dark);
    ui.text(66,202,"DUTY",14,card);ui.text(239,202,"MECHANIC",14,card);
    ui.text(523,202,"FATIGUE",14,card,Face::mono,75,Align::right);
    ui.text(609,202,"MORALE",14,card,Face::mono,75,Align::right);
    ui.text(734,202,"ROLE FIT",14,card,Face::mono,110,Align::right);
    for (int i=0;i<8;++i) {
        const auto& m=crew.members[i];
        const float y=220.f+i*36;
        const bool selected=i==s.crewRow,mark=i==s.crewMark;
        const auto colour=selectedColour(selected);
        b.rect({51,y,700,34},selected?teal:mark?field:i>=6?paper:card);
        if (selected || mark) b.rect({51,y,5,34},gold);
        if (i==6) ui.lineAt(y-1,51,751);
        ui.text(66,y+17,mechanicRoles[i],16,colour,Face::mono,165);
        ui.text(239,y+17,m.name,20,colour,Face::bold,207);
        ui.text(523,y+17,std::to_string(m.fatigue),17,!selected&&m.fatigue>=60?red:colour,Face::mono,75,Align::right);
        ui.text(609,y+17,std::to_string(m.morale),17,colour,Face::mono,75,Align::right);
        ui.text(734,y+17,mark?"MARKED":i>=6?"Reserve":i==m.specialty?"Specialist":"Cross-duty",15,selected?mint:teal,Face::mono,112,Align::right);
        ui.row("crew-row-"+std::to_string(i),{51,y,700,34},[&s,i]{s.crewRow=i;});
    }
    const auto& current=crew.members[s.crewRow];
    ui.darkBox({772,185,449,321});
    ui.text(790,211,upper(mechanicRoles[s.crewRow]),15,brass,Face::mono,212,Align::left,1);
    ui.text(1202,211,s.crewRow<6?"READINESS "+std::to_string(current.ability(s.crewRow))+"/100":"ON STANDBY",15,mint,Face::mono,180,Align::right);
    ui.title(789,240,upper(current.name),31,card,416);
    ui.text(790,271,"Specialty · "+std::string(mechanicRoles[current.specialty]),17,mint,Face::bold,412);
    ui.lineAt(288,790,1202,steel);
    const std::array ratings{current.speed,current.precision,current.composure,current.fitness,current.fatigue,current.morale,current.experience};
    const std::array<std::string_view,7> skills{"Speed","Precision","Composure","Fitness","Fatigue","Morale","Experience"};
    for (int i=0;i<7;++i) cardRating(ui,790.f+213.f*(i/4),308.f+24.f*(i%4),skills[i],ratings[i],98,70,i==4?brass:mint);
    ui.lineAt(397,790,1202,steel);ui.text(790,418,"STOPS  "+std::to_string(current.stops)+"   /   ERRORS  "+std::to_string(current.errors),16,card);
    ui.lineAt(438,790,1202,steel);
    if (blocked) ui.text(790,470,"DUTY SWAPS LOCKED",17,brass);
    else f.primary("crew-swap",{790,451,412,39},s.crewMark<0?"MARK FOR SWAP":s.crewMark==s.crewRow?"CLEAR MARK":"SWAP DUTIES",[&f,&s]{
        if (s.crewMark==s.crewRow) s.crewMark=-1;
        else if (s.crewMark<0) s.crewMark=s.crewRow;
        else {
            const int from=s.crewMark,to=s.crewRow;
            f.edit([from,to](Book& book){book.swapMechanics(from,to);},std::string(mechanicRoles[from])+" and "+std::string(mechanicRoles[to])+" exchanged.");
            s.crewMark=-1;
        }
    });
    ui.title(51,534,"CREW TRAINING",24);
    ui.text(1221,534,common.empty()?"ONE SESSION BETWEEN RACES     /     "+money(c.available())+" AVAILABLE":common,
        15,common.empty()?dim:red,Face::mono,795,Align::right);
    for (int i=0;i<3;++i) {
        const bool enabled=common.empty() && c.available()>=drillCost[i];
        const Box box{51.f+393.f*i,554,384,99};
        b.rect(box,enabled?card:paper);b.rect({box.x,554,384,3},enabled?teal:line);
        ui.title(box.x+13,577,upper(drillNames[i]),23,enabled?ink:dim,265);
        ui.text(box.x+370,577,drillCost[i]?money(drillCost[i]):"Free",17,enabled?teal:dim,Face::mono,100,Align::right);
        ui.text(box.x+13,603,drillEffects[i],17,dim,Face::bold,357);
        if (enabled) {
            ui.text(box.x+13,632,"REVIEW SESSION  "+std::to_string(i+1),15,teal);
            ui.row("crew-drill-"+std::to_string(i),box,[&f,&s,i]{s.drill=i;f.go("staff-crew-review");},'1'+i);
        } else if (common.empty()) ui.text(box.x+13,632,"Insufficient funds after driver reserves.",14,red,Face::bold,357);
    }
    ui.hint(blocked?"↑ / ↓  Inspect":"↑ / ↓  Inspect     ENTER  Mark or swap     1–3  Train",555);
    if (!c.winter()&&!c.complete()) ui.nav("calendar",{1052,687,169,43},"SEASON DESK");
    else ui.text(1221,710,"Set pace at the race weekend · Pit crew [8]",15,teal,Face::mono,386,Align::right);
}

constexpr std::array<std::string_view,7> stratKeys{"tactics","weather","tyres","risk","composure","experience","adaptability"};
constexpr std::array<std::string_view,7> stratLabels{"Tactics","Weather","Tyres","Risk","Composure","Experience","Adaptability"};
constexpr std::array<std::string_view,7> stratEffects{"Pit timing and gap estimates","Rain and drying forecasts","Remaining tyre life",
    "Attack threshold","Advice under pressure","Timing and gap estimates","Response to changing conditions"};

void strategistDesk(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto recruits=office::strategistMarket(c);
    s.strategistRow=std::clamp(s.strategistRow,0,int(recruits.size()));
    const auto& incumbent=c.season()["strategist"];
    const auto* offer=s.strategistRow?&recruits.at(s.strategistRow-1):nullptr;
    const auto& person=offer?offer->person:incumbent;
    const auto name=person["name"].as_string();
    const auto issue=recruitmentIssue(c,offer?offer->fee:0);
    stateHeader(ui,"CAREER / RACE STRATEGY","RACE STRATEGISTS",c.winter()?"WINTER MARKET":"SEASON ROSTER");
    if (f.page=="staff-strategist-review" && offer) {
        ui.back("strategist","CANCEL");
        reviewRows(ui,{51,164,1170,488},"REVIEW HIRE",name,333,62,
            {{"Assignment","Lead strategist for both cars"},{"Replaces",incumbent["name"].as_string()},
             {"Recruitment fee",money(offer->fee)},{"Available after signing",money(c.available()-offer->fee)}});
        if (issue.empty()) ui.primary("staff-confirm-strategist","CONFIRM HIRE",[&f,&s,name]{
            f.edit([name](Book& book){office::hireStrategist(book,name);},name+" joined as race strategist.");s.strategistRow=0;f.go("strategist");});
        else ui.text(76,620,issue,19,brass,Face::bold,1120);
        return;
    }
    ui.back("office","OFFICE");
    ui.hint("↑ / ↓  Select strategist");
    selectKeys(ui,"strategist",s.strategistRow,int(recruits.size())+1,[&s](int row){s.strategistRow=row;});
    ui.title(51,289,"WINTER SHORTLIST",24);
    ui.text(551,289,"RECRUITMENT FEE",15,dim,Face::mono,224,Align::right,1);
    for (int row=0;row<=int(recruits.size());++row) {
        const auto* recruit=row?&recruits[row-1]:nullptr;
        const Box box{51,row?311.f+72.f*(row-1):164.f,522,row?64.f:94.f};
        const bool active=row==s.strategistRow;
        const auto col=selectedColour(active),accent=active?mint:teal;
        b.rect(box,active?teal:card);b.rect({box.x,box.y,6,box.h},active?gold:line);
        if (recruit) {
            ui.title(73,box.y+22,upper(recruit->person["name"].as_string()),24,col,362);
            ui.text(74,box.y+47,upper(recruit->specialty),15,accent,Face::mono,362);
            ui.text(550,box.y+25,money(recruit->fee),20,col,Face::mono,100,Align::right);
        } else {
            ui.text(74,box.y+24,"ASSIGNED TO BOTH CARS",15,accent,Face::mono,450,Align::left,1);
            ui.title(73,box.y+59,upper(incumbent["name"].as_string()),33,col,472);
        }
        ui.row("strategist-row-"+std::to_string(row),box,[&s,row]{s.strategistRow=row;});
    }
    ui.darkBox({591,164,630,488});
    ui.text(615,192,offer?upper(offer->specialty):"LEAD STRATEGIST",15,brass,Face::mono,582,Align::left,1);
    ui.title(615,233,upper(name),38,card,580);
    ui.lineAt(265,615,1197,steel);
    for (int i=0;i<7;++i) {
        const float y=291.f+41.f*i;
        const int value=person[stratKeys[i]].get<int>();
        ui.text(615,y,stratLabels[i],18,card,Face::bold,134);
        b.meter({752,y-4,111,8},value/100.,mint,steel);
        ui.text(907,y,std::to_string(value),18,card,Face::mono,42,Align::right);
        ui.text(932,y,stratEffects[i],17,mint,Face::bold,265);
    }
    ui.lineAt(562,615,1197,steel);
    if (!issue.empty()) ui.text(615,602,issue,19,brass,Face::bold,582);
    else if (offer) {
        ui.text(615,593,"Recruitment fee   "+money(offer->fee),19,card,Face::bold,582);
        ui.text(615,624,"Replaces "+incumbent["name"].as_string()+" on the pit wall.",17,mint,Face::bold,582);
        ui.primary("staff-strategist-review","REVIEW HIRE",[&f]{f.go("staff-strategist-review");});
    } else ui.text(615,601,"Experience grows after each completed round.",18,card,Face::bold,582);
}

constexpr std::array<std::string_view,2> techRoles{"director","designer"},techTitles{"Technical director","Chief designer"};
constexpr std::array<std::array<std::string_view,5>,2> techSkills{{
    {"Planning","Budgeting","Integration","Leadership","Experience"},{"Engine","Chassis","Reliability","Aerodynamics","Experience"}}};
constexpr std::array<std::array<std::string_view,5>,2> techEffects{{
    {"Fast-track premium","Fast and twin-step costs","Twin-step cost and wings","Cohesion recovery","Fast-track premium"},
    {"Engine twin-step cost","Chassis twin-step cost","Reliability twin-step cost","Wing quality","Twin-step cost and wings"}}};
void technicalDesk(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto role=techRoles[s.technicalRole];
    const auto& leaders=c.season()["technical"].at(0);
    const int cohesion=leaders["cohesion"].get<int>();
    const auto& incumbent=leaders[role];
    const auto recruits=office::technicalMarket(c,role);
    s.technicalRow=std::clamp(s.technicalRow,0,int(recruits.size()));
    const auto* offer=s.technicalRow?&recruits[s.technicalRow-1]:nullptr;
    const auto& person=offer?offer->person:incumbent;
    const auto name=person["name"].as_string();
    const auto issue=recruitmentIssue(c,offer?offer->fee:0);
    const bool review=f.page=="staff-technical-review"&&offer;
    stateHeader(ui,"CAREER / TECHNICAL OFFICE","TECHNICAL OFFICE",!c.winter()?"SEASON ROSTER":c.year()==1967?"FOUNDING MARKET":"WINTER MARKET");
    ui.text(53,151,"Technical leadership for both cars",18,dim,Face::bold);
    ui.text(692,111,"WORKS COHESION",15,dim,Face::mono,170,Align::left,1);
    b.meter({692,137,151,7},cohesion/100.,teal,line);
    ui.text(897,140,std::to_string(cohesion)+"%",19,teal,Face::mono,49,Align::right);
    const auto selectRole=[&s](int index){s.technicalRole=index;s.technicalRow=0;};
    for (int i=0;i<2;++i) {
        const float x=51.f+i*594;
        const auto& member=leaders[techRoles[i]];
        const bool active=i==s.technicalRole;
        const auto col=selectedColour(active), accent=active?mint:teal;
        const Box box{x,174,576,105};
        b.rect(box,active?teal:card);b.rect({x,174,6,105},active?gold:line);
        ui.text(x+22,195,upper(techTitles[i]),15,accent,Face::mono,486,Align::left,1);
        ui.title(x+21,228,upper(member["name"].as_string()),32,col,532);
        std::array<int,4> order{0,1,2,3};
        std::ranges::stable_sort(order,std::greater{},[&](int skill){return member["ratings"].at(skill).get<int>();});
        ui.text(x+22,260,std::string(techSkills[i][order[0]])+" "+member["ratings"].at(order[0]).dump()+"   /   "+
            std::string(techSkills[i][order[1]])+" "+member["ratings"].at(order[1]).dump(),16,col,Face::mono,529);
        if (!review) {
            b.border({x+527,183,26,23},accent);ui.text(x+540,195,std::to_string(i+1),15,accent,Face::mono,25,Align::centre);
            ui.row("technical-role-"+std::to_string(i),box,[selectRole,i]{selectRole(i);},'1'+i);
        }
    }
    if (review) {
        ui.back("technical","CANCEL");
        reviewRows(ui,{51,294,1170,358},"REVIEW HIRE",name+"   /   "+std::string(techTitles[s.technicalRole]),422,40,
            {{"Assignment","Works leadership for both cars"},{"Replaces",incumbent["name"].as_string()},
             {"One-time signing fee",money(offer->fee)},{"Available after signing",money(c.available()-offer->fee)},
             {"Works cohesion after handover",std::to_string(cohesion)+"% → "+std::to_string(std::max(0,cohesion-12))+"%"}});
        ui.text(76,627,issue.empty()?"Completed projects rebuild cohesion.":issue,18,brass,Face::bold,1120);
        if (issue.empty()) ui.primary("staff-confirm-technical","CONFIRM HIRE",[&f,&s,name,role]{
            f.edit([name,role](Book& book){office::hireTechnical(book,role,name);},name+" joined the technical office.");
            s.technicalRow=0;f.go("technical");});
        return;
    }
    ui.back("office","OFFICE");
    ui.hint("1 / 2  Role     ↑ / ↓  Profile",400);
    ui.nav("works",{642,687,186,43},"DEVELOPMENT   D",'D');
    ui.hotkey("technical-director",VK_LEFT,[selectRole]{selectRole(0);});
    ui.hotkey("technical-designer",VK_RIGHT,[selectRole]{selectRole(1);});
    selectKeys(ui,"technical",s.technicalRow,int(recruits.size())+1,[&s](int row){s.technicalRow=row;});
    ui.title(51,309,"SHORTLIST",24);
    ui.text(470,311,"SIGNING FEE",15,dim,Face::mono,180,Align::right,1);
    for (int i=0;i<int(recruits.size());++i) {
        const auto& recruit=recruits[i];
        const Box box{51,331.f+64.f*i,440,56};
        const bool active=i+1==s.technicalRow;
        const auto col=selectedColour(active),accent=active?mint:teal;
        b.rect(box,active?teal:card);b.rect({box.x,box.y,6,box.h},active?gold:line);
        ui.title(73,box.y+18,upper(recruit.person["name"].as_string()),22,col,307);
        const auto& ratings=recruit.person["ratings"].as_array();
        const auto top=std::ranges::max_element(ratings,{},[](const Json& n){return n.get<int>();});
        ui.text(74,box.y+41,std::string(techSkills[s.technicalRole][top-ratings.begin()])+" "+top->dump(),15,accent,Face::mono,258);
        ui.text(470,box.y+27,money(recruit.fee),18,col,Face::mono,85,Align::right);
        ui.row("technical-row-"+std::to_string(i+1),box,[&s,i]{s.technicalRow=i+1;});
    }
    ui.lineAt(599,51,491);
    ui.text(51,620,c.winter()?"RECRUITMENT OPEN":"RECRUITMENT CLOSED",15,teal,Face::mono,437,Align::left,1);
    ui.text(51,644,"Hiring at founding and in winter",17,dim,Face::bold,437);
    ui.darkBox({509,294,712,358});
    ui.text(531,317,offer?"CANDIDATE":"APPOINTED LEAD",15,brass,Face::mono,463,Align::left,1);
    ui.title(530,350,upper(name),34,card,484);
    ui.text(1198,350,"PROJECTS LED   "+person["projects"].dump(),15,mint,Face::mono,164,Align::right);
    ui.lineAt(372,531,1198,steel);
    ui.text(531,394,"SKILL",15,mint);ui.text(669,394,"WORKS EFFECT",15,mint);
    ui.text(offer?967.f:1198.f,394,offer?"ASSIGNED":"RATING / 100",15,mint,Face::mono,140,Align::right);
    if (offer) {ui.text(1107,394,"CANDIDATE",15,mint,Face::mono,140,Align::right);ui.text(1198,394,"CHANGE",15,mint,Face::mono,90,Align::right);}
    auto drawRating=[&](float y,float end,float w,int value,Colour colour){
        b.meter({end-w-39,y-3,w,6},value/100.,colour,steel);ui.text(end,y,std::to_string(value),17,card,Face::mono,37,Align::right);
    };
    for (int i=0;i<5;++i) {
        const int before=i<4?incumbent["ratings"].at(i).get<int>():incumbent["experience"].get<int>();
        const int value=i<4?person["ratings"].at(i).get<int>():person["experience"].get<int>();
        const float y=424.f+32.f*i;
        ui.text(531,y,techSkills[s.technicalRole][i],18,card,Face::bold,134);
        ui.text(669,y,techEffects[s.technicalRole][i],16,mint,Face::bold,offer?178.f:219.f);
        if (offer) {
            drawRating(y,967,68,before,card);drawRating(y,1107,68,value,mint);
            const int delta=value-before;
            ui.text(1198,y,delta==0?"—":(delta>0?"+":"")+std::to_string(delta),17,delta<0?brass:mint,Face::mono,78,Align::right);
        } else drawRating(y,1198,265,value,mint);
    }
    ui.lineAt(573,531,1198,steel);
    if (!issue.empty()) ui.text(531,609,issue,18,brass,Face::bold,667);
    else if (offer) {
        ui.text(531,598,"Replaces "+incumbent["name"].as_string()+" as "+std::string(techTitles[s.technicalRole])+".",18,card,Face::bold,667);
        ui.text(531,627,money(c.available()-offer->fee)+" available after signing",17,mint,Face::mono,667);
        ui.primary("staff-technical-review","REVIEW HIRE",[&f]{f.go("staff-technical-review");});
    } else ui.text(531,609,"Cohesion and experience improve project quotes and wing quality.",18,card,Face::bold,667);
}

} // namespace

void departmentsPage(Sheet& ui) {
    const auto& page=ui.f.page;
    if (page=="crew"||page=="staff-crew-review") crewDesk(ui);
    else if (page=="strategist"||page=="staff-strategist-review") strategistDesk(ui);
    else if (page=="technical"||page=="staff-technical-review") technicalDesk(ui);
    else engineerDesk(ui);
}

} // namespace df::ui::personnel
