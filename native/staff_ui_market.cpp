#include "staff_ui_internal.hpp"
#include "career_internal.hpp"

namespace df::ui::personnel {
namespace {

constexpr std::array<std::string_view,4> status{"At discretion","Equal terms","Number one","Supporting"};
constexpr std::array<std::string_view,4> targets{"No target","2 podiums   £5k","2 wins   £8k","Title   £12k"};
constexpr std::array starts{0,6,9,12},tests{0,3,6,12};
constexpr std::array<std::string_view,8> agents{"Cora Trent","Bill Croft","Rene Kean","Jules Arlen","Celia Ruiz","Ada Shaw","Erik Linn","Guy Moss"};
constexpr std::array<std::string_view,4> priorities{"Race security","Sporting status","Development work","Prize bonuses"};

const Json& seatDeal(const Book& c,int seat) {return c.document()["market"]["seats"].at(seat);}
int dealReserve(const Json& deal) {return deal.is_null()?0:deal["salary"].get<int>()+12*deal["bonus"].get<int>();}
int factoryCharge(const Book& c) {
    return c.reserved()-dealReserve(seatDeal(c,0))-dealReserve(seatDeal(c,1))-20*(seatDeal(c,0).is_null()+seatDeal(c,1).is_null());
}
std::string affiliation(const Book& c,const career::Driver& d) {
    return d.seat?c.teams().at(*d.seat/2):"Free agent";
}
std::string latest(const Book& c,const career::Driver& d) {
    if (c.mode()!=Mode::GP1) {
        const auto pace=d.pace>=.981?"Quick on fresh tyres.":d.scatter<=.014?"Consistent on a run.":d.pace<.952?
            (d.age<26?"Needs more seat time.":"Loses time on entry."):d.scatter>.020?"Lap times vary.":"Sound race pace.";
        return std::string(pace)+(d.attack>.68?" Brakes late.":d.attack<.5?" Waits for a gap.":" Picks clean lines.");
    }
    if (const auto event=c.lastStart(d.id)) {
        const auto position=event->finish?"P"+std::to_string(event->position):event->reason=="Disqualified"?"DSQ":"RET";
        const auto date=std::to_string(event->year);
        const auto venue=readable(event->track);
        if (event->kind==career::SessionKind::Junior) return date+" Junior   "+venue+"   "+position;
        if (event->kind==career::SessionKind::Historical) return date+" GP1   "+venue+"   "+position;
        const auto& profiles=c.campaign()["profiles"]["people"];
        const auto* file=profiles.find(std::to_string(d.id)+"/"+d.name);
        const auto stamp=(event->year-career::firstYear)*12+event->round+1;
        auto time=std::string{};
        if (file) for (const auto& debrief:(*file)["debriefs"].as_array()) if (debrief["date"]==Json(stamp) && debrief["lap"].is_number()) {
            time="   Lap "+clockText(debrief["lap"].as_number());
            break;
        }
        if (time.empty()) {
            const auto& round=c.season(event->year)["records"].at(event->round);
            const auto& lap=round["qualifying"].at(event->carNumber-7);
            if (lap.is_number()) time="   Q "+clockText(lap.as_number());
        }
        return date+" "+venue+"   "+position+time;
    }
    return "No race record on file";
}

void helmet(Board& b,Point center,int uid,float scale) {
    constexpr std::array<Colour,6> shells{red,teal,0x325c91,0xca8522,0x724565,0x405153};
    const auto spot=[=](float x,float y){return center+Point{x*scale,y*scale};};
    const auto oval=[&](Colour col,float x,float y,float w,float h){b.ellipse(spot(x+w*.5f,y+h*.5f),w*scale*.5f,h*scale*.5f,col);};
    const auto poly=[&](Colour col,std::initializer_list<Point> points){
        std::vector<Point> vertices;
        vertices.reserve(points.size());
        for (auto point:points) vertices.push_back(spot(point.x,point.y));
        b.polygon(vertices,col);
    };
    oval(0x091c1e,-81,61,156,12);
    poly(ink,{{-64,0},{60,-4},{54,49},{15,64},{-32,60},{-62,40}});
    oval(card,-73,-70,142,137);oval(shells[static_cast<std::size_t>(uid)%shells.size()],-71,-67,138,133);
    poly(uid%3?brass:card,{{-70,-11},{-25,-16},{34,-30},{64,-24},{65,-16},{28,-14},{-13,-4},{-70,0}});
    poly(0x231e1a,{{-70,9},{-21,2},{45,-15},{72,-12},{57,12},{52,39},{33,54},{-10,40},{-68,22}});
    poly(dark,{{9,15},{74,6},{77,58},{41,71},{7,54}});
    poly(0xba925b,{{-67,13},{-14,5},{38,-11},{45,14},{-2,28},{-66,21}});
    oval(ink,-5,-12,85,50);oval(card,0,-9,78,43);oval(0x22323c,4,-5,70,35);
    poly(0x98c3ca,{{14,3},{40,-2},{58,2},{29,7},{13,17}});
    poly(0xd6ebe1,{{32,0},{41,-1},{24,22},{17,21}});
    oval(ink,-39,13,44,49);oval(0x94714b,-35,17,36,40);oval(0x372e25,-29,23,24,27);oval(card,-21,30,7,7);
    poly(0xf7eaba,{{-51,-41},{-32,-56},{-14,-61},{-30,-53}});
}

int agentIndex(const Book& c,std::string_view name) {
    RandomStream rng("agent/"+c.document()["seed"].dump()+"/"+std::string(name));
    return static_cast<int>(rng.below(static_cast<unsigned>(agents.size())));
}
void selectDriver(Desks& state,const Book& c,int& seat,const career::Driver& person,bool keepSeat=false) {
    seat=std::clamp(seat,0,1);
    if (!keepSeat && person.seat && *person.seat<2) seat=*person.seat;
    const auto& incumbent=seatDeal(c,seat);
    const bool renew=incumbent.value("driver",-1)==person.id;
    state.driver=person.id;
    state.salary=renew?incumbent["salary"].get<int>():person.asking;
    state.bonus=renew?incumbent["bonus"].get<int>():0;
    state.term=renew?incumbent["years"].get<int>():1;
    state.clauses=c.mode()==Mode::GP1?office::termsFor(c,seat,person.id):office::Clauses{};
}
career::Quote quote(Sheet& ui) {
    const auto& [f,s,c,b,gp]=ui;
    return gp?office::quote(c,f.seat,s.driver,s.salary,s.bonus,s.term,s.clauses):
        c.quote(f.seat,s.driver,s.salary,s.bonus,s.term);
}
int cashAfter(const Book& c,int seat,const career::Quote& q) {
    return c.funds()-q.fee()-factoryCharge(c)-q.reserve-(seatDeal(c,1-seat).is_null()?20:0);
}
std::string offerIssue(const Book& c,int seat,int term,const career::Quote& q) {
    if (!q.accepted) return q.message;
    const auto& other=seatDeal(c,1-seat);
    const int overhead=factoryCharge(c);
    const int need=overhead+q.reserve-dealReserve(other)+(other.value("years",0)>1?dealReserve(other):45);
    if (overhead && term>1 && (c.mode()==Mode::GP1 || c.year()<1999) && need>270)
        return "Shorten the deal to cover next year's payroll.";
    if (cashAfter(c,seat,q)<0) return "Insufficient funds after reserving wages and bonuses.";
    return {};
}
void sign(Front& f,Desks& draft,std::string name) {
    const auto values=draft;
    const int seat=f.seat;
    f.edit([seat,values](Book& c){
        if (c.mode()==Mode::GP1) office::sign(c,seat,values.driver,values.salary,values.bonus,values.term,values.clauses);
        else c.sign(seat,values.driver,values.salary,values.bonus,values.term);
    },name+" signed for car "+digits(7+seat)+".");
    draft.dutySeat=seat;
    f.go(f.book->mode()==Mode::GP1?"staff-duty":"market");
}

void personnelTabs(Sheet& ui,std::string_view title,std::string_view ref) {
    ui.literature("Personnel",title,ref,{{"staff-profile","Driver file"},{"staff-timesheets","Timesheets"},{"staff-ties","Paddock ties"},
        {"staff-offer","Contract offer"},{"staff-duty","Duty roster"},{"staff-bids","Rival bids"},{"staff-disputes","Disputes"}},"market");
    static constexpr std::array pages{"staff-profile","staff-timesheets","staff-ties","staff-offer","staff-duty","staff-bids","staff-disputes"};
    const auto pos=std::ranges::find(pages,ui.f.page);
    if (pos==pages.end()) return;
    const int index=int(pos-pages.begin());
    ui.hotkey("personnel-prev-tab",VK_UP,[&f=ui.f,index]{f.go(pages[wrap(index-1,int(pages.size()))]);});
    ui.hotkey("personnel-next-tab",VK_DOWN,[&f=ui.f,index]{f.go(pages[wrap(index+1,int(pages.size()))]);});
    ui.hotkey("personnel-back",VK_F4,[&f=ui.f]{f.go("market");});
}

void gpOffer(Sheet& ui,const career::Driver& driver,const std::vector<career::Driver>& options) {
    auto& [f,s,c,b,gp]=ui;
    if (!c.winter() || c.retired()) {
        personnelTabs(ui,"Contract offer","Registration closed");
        ui.text(317,300,"Negotiations reopen in winter.",25,ink,Face::bold,904);
        ui.text(317,351,"Check the crew and their guarantees on Duty roster.",18,ink,Face::body,904);
        ui.nav("staff-duty",{317,403,280,44},"DUTY ROSTER",VK_RETURN,Style::accept);
        return;
    }
    const auto agent=agentIndex(c,driver.name);
    personnelTabs(ui,"Contract offer",std::string(agents[agent])+"   /   "+std::string(priorities[agent%4]));
    auto toggleSeat=[&f,&s,driver]{f.seat=1-f.seat;selectDriver(s,*f.book,f.seat,driver,true);};
    f.arrows("deal-seat",{317,237,232,40},"Car "+digits(7+f.seat),toggleSeat,toggleSeat);
    const int index=int(std::ranges::find(options,driver.id,&career::Driver::id)-options.begin());
    const auto select=[&f,&s](const career::Driver& p){selectDriver(s,*f.book,f.seat,p);};
    f.arrows("deal-driver",{571,237,650,40},driver.name+"   /   "+affiliation(c,driver),
        [select,p=options[wrap(index-1,int(options.size()))]]{select(p);},
        [select,p=options[wrap(index+1,int(options.size()))]]{select(p);},VK_LEFT,VK_RIGHT);
    const auto adjust=[&](int i,std::string label,std::string value,std::string id,std::function<void(int)> step) {
        const float x=317.f+455.f*(i/4),y=300.f+51.f*(i%4);
        ui.text(x,y+20,label,17,ink,Face::bold,139);
        f.arrows(std::move(id),{x+141,y,x==317?293.f:308.f,40},std::move(value),[step]{step(-1);},[step]{step(1);});
    };
    adjust(0,"Annual pay",money(s.salary),"deal-salary",[&s](int i){s.salary=std::clamp(s.salary+i,12,84);});
    adjust(1,"Win bonus",money(s.bonus),"deal-bonus",[&s](int i){s.bonus=wrap(s.bonus+i,4);});
    adjust(2,"Duration",std::to_string(s.term)+" yr","deal-years",[&s](int i){s.term=1+wrap(s.term-1+i,3);});
    adjust(3,"Race guarantee",std::to_string(s.clauses.starts)+" starts","deal-starts",[&s](int i){
        s.clauses.starts=starts[wrap(int(std::ranges::find(starts,s.clauses.starts)-starts.begin())+i,4)];});
    adjust(4,"Status",std::string(status[s.clauses.status]),"deal-status",[&s](int i){s.clauses.status=wrap(s.clauses.status+i,4);});
    adjust(5,"Test time",std::to_string(s.clauses.tests)+" laps","deal-tests",[&s](int i){
        s.clauses.tests=tests[wrap(int(std::ranges::find(tests,s.clauses.tests)-tests.begin())+i,4)];});
    adjust(6,"Equipment",s.clauses.first?"First prototype":"Open allocation","deal-first",[&s](int){s.clauses.first=!s.clauses.first;});
    adjust(7,"Performance",std::string(targets[s.clauses.target]),"deal-target",[&s](int i){s.clauses.target=wrap(s.clauses.target+i,4);});
    const auto q=quote(ui);
    const auto block=offerIssue(c,f.seat,s.term,q);
    ui.lineAt(506,317,1221,ink);
    ui.text(317,536,"Buyout   "+money(q.buyout)+"        Release   "+money(q.severance)+"        Budget left   "+money(cashAfter(c,f.seat,q)),18,teal,Face::mono,904);
    ui.text(317,578,block.empty()?q.message:block,18,block.empty()?teal:red,Face::bold,904);
    ui.button("deal-file",{317,611,224,42},"DRIVER FILE",0,[&f,&s]{s.dossier=s.driver;f.go("staff-profile");});
    ui.button("deal-match",{554,611,301,42},"AGENT ASK   "+money(q.counter),0,[&s,q]{s.salary=std::clamp(q.counter,12,84);},
        q.counter>84||q.counter==s.salary?Style::inactive:Style::soft);
    ui.button("deal-sign",{870,611,351,42},"SIGN CONTRACT",VK_RETURN,[&f,&s,name=driver.name]{sign(f,s,name);},block.empty()?Style::accept:Style::inactive);
}

void quickOffer(Sheet& ui,const career::Driver& driver) {
    auto& [f,s,c,b,gp]=ui;
    ui.header("CAREER / DRIVER CONTRACT");
    ui.back("market");
    b.rect({51,100,494,546},dark);
    helmet(b,{295,211},driver.id,1.23f);
    ui.title(298,343,upper(driver.name),44,card,448,Align::centre);
    ui.text(298,389,"AGE "+std::to_string(driver.age)+"   /   "+upper(affiliation(c,driver))+
        (driver.seat?"   /   "+digits(*driver.seat+7):""),17,brass,Face::mono,452,Align::centre,1);
    ui.lineAt(424,75,520,dim);
    const std::array values{driver.starts,driver.wins,driver.podiums,driver.titles};
    constexpr std::array<std::string_view,4> names{"STARTS","WINS","PODIUMS","TITLES"};
    for (int i=0;i<4;++i) {
        const float x=129.f+i*112;
        ui.title(x,466,std::to_string(values[i]),32,card,100,Align::centre);
        ui.text(x,504,names[i],14,mint,Face::mono,100,Align::centre);
    }
    ui.text(76,563,"ENGINEER REPORT",15,brass,Face::mono,445,Align::left,1);
    ui.text(76,605,latest(c,driver),18,card,Face::bold,445);
    if (!c.winter()) {
        const auto* deal=driver.seat?&seatDeal(c,*driver.seat):nullptr;
        ui.title(583,150,deal?"SIGNED CONTRACT":"FREE AGENT",39);
        float y=240;
        const auto contractField=[&](std::string caption,std::string value){ui.lineAt(y-33,583);ui.field(583,y,629,caption,value);y+=68;};
        if (deal) {
            contractField("Annual salary",money((*deal)["salary"].get<int>()));
            contractField("Win bonus",money((*deal)["bonus"].get<int>()));
            contractField("Years left",(*deal)["years"].dump());
        } else contractField("Salary request",money(driver.asking));
        contractField("Career poles",std::to_string(driver.poles));contractField("Career points",std::to_string(driver.points));
        ui.text(583,614,"Transfer window closed.",20,red,Face::bold);
        ui.primary("office","TEAM OFFICE",[&f]{f.go("office");});
        return;
    }
    const auto& incumbent=seatDeal(c,f.seat);
    const bool renew=driver.seat==f.seat;
    ui.title(583,137,renew?"RENEW CONTRACT":"CONTRACT OFFER",40);
    ui.text(1213,137,"CAR  "+digits(7+f.seat),24,teal,Face::mono,162,Align::right);
    ui.text(584,188,incumbent.is_null()?"Vacant seat":std::string(renew?"Retain ":"Replace ")+seatName(c,f.seat),17,dim,Face::mono,404);
    ui.text(1216,188,"ASK   "+money(driver.asking)+" / YR",17,dim,Face::mono,218,Align::right);
    const auto adjust=[&](float y,std::string id,std::string desc,std::string value,std::function<void(int)> step,bool salary){
        ui.lineAt(y-33,584);ui.text(583,y,desc,21,ink,Face::bold,260);
        constexpr std::array delta{-5,-1,1,5};
        constexpr std::array<float,4> x{849,907,1099,1157};
        for (int i=0;i<4;++i) {
            if (!salary && std::abs(delta[i])==5) continue;
            ui.button(id+std::to_string(delta[i]),{x[i],y-21,52,42},(delta[i]>0?"+":"")+std::to_string(delta[i]),0,[step,change=delta[i]]{step(change);});
        }
        ui.text(1030,y,value,24,ink,Face::mono,131,Align::centre);
    };
    adjust(249,"salary","Salary / year",money(s.salary),[&s](int n){s.salary=std::clamp(s.salary+n,12,84);},true);
    adjust(315,"bonus","Bonus / win",money(s.bonus),[&s](int n){s.bonus=std::clamp(s.bonus+n,0,3);},false);
    adjust(381,"years","Duration",std::to_string(s.term)+" YR",[&s](int n){s.term=std::clamp(s.term+n,1,3);},false);
    ui.hotkey("quick-salary-less",VK_LEFT,[&s]{s.salary=std::max(12,s.salary-1);});
    ui.hotkey("quick-salary-more",VK_RIGHT,[&s]{s.salary=std::min(84,s.salary+1);});
    ui.lineAt(414,584);
    const auto q=quote(ui);const auto issue=offerIssue(c,f.seat,s.term,q);
    const std::array funds{q.buyout,q.severance,cashAfter(c,f.seat,q)};
    constexpr std::array<std::string_view,3> metrics{"BUYOUT","RELEASE FEE","CASH LEFT"};
    for (int i=0;i<3;++i) {
        const float x=583.f+216.f*i;
        ui.text(x,446,metrics[i],15,dim);ui.title(x,484,money(funds[i]),26,funds[i]<0?red:ink);
    }
    b.rect({583,520,638,110},card);
    ui.text(603,552,issue.empty()?q.message:issue,22,issue.empty()?teal:red,Face::bold,394);
    ui.text(603,598,"Cash left allows for both seats, bonuses and factory costs.",15,dim,Face::mono,591);
    if (!q.accepted && s.salary<q.counter && q.counter<=84)
        ui.button("deal-match",{1017,535,183,40},"MATCH ASK",0,[&s,q]{s.salary=q.counter;});
    if (issue.empty()) ui.primary("deal-sign","SIGN CONTRACT",[&f,&s,name=driver.name]{sign(f,s,name);});
    ui.hint("Career statistics cover completed seasons.");
}

} // namespace

void marketPage(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    ui.header("CAREER / DRIVER MARKET");
    careerTabs(ui,"market");
    ui.back("office");
    ui.title(51,195,c.winter()?"DRIVER MARKET":"DRIVER REGISTER",35);
    f.seat=std::clamp(f.seat,0,1);
    if (c.winter()) {
        ui.text(605,195,"OFFER SEAT",16,dim);
        for (int i=0;i<2;++i) ui.button("seat-"+std::to_string(i),{732.f+247.f*i,173,239,44},digits(7+i)+"   "+upper(seatName(c,i)),
            '7'+i,[&f,i]{f.seat=i;},f.seat==i?Style::selected:Style::soft);
    } else ui.text(1217,195,"Contracts reopen in winter.",17,teal,Face::mono,393,Align::right);
    b.rect({51,232,1170,31},dark);
    const std::array<std::pair<float,std::string_view>,7> heads{{{65.f,"DRIVER"},{262.f,"AGE"},{327.f,"EMPLOYER"},
        {521.f,gp?"LATEST RESULT":"ENGINEER REPORT"},{983.f,"WINS"},{1061.f,"ASK"},{1138.f,"FILE"}}};
    for (auto [x,name]:heads) ui.text(x,248,name,14,card,Face::mono,350,Align::left,1);
    const auto drivers=c.roster();
    const int pages=std::max(1,(int(drivers.size())+11)/12);
    s.marketPage=wrap(s.marketPage,pages);
    const int start=s.marketPage*12,rows=std::min(12,int(drivers.size())-start);
    if (rows>0) {
        const auto open=[&f,&s](const career::Driver& driver){
            selectDriver(s,*f.book,f.seat,driver);
            if (f.book->mode()==Mode::GP1 && !f.book->winter()) {
                s.dossier=driver.id;
                f.go("staff-profile");
            } else f.go("staff-offer");
        };
        ui.hotkey("driver-row-up",VK_UP,[&s,rows]{s.marketRow=wrap(s.marketRow<0?rows-1:s.marketRow-1,rows);});
        ui.hotkey("driver-row-down",VK_DOWN,[&s,rows]{s.marketRow=wrap(s.marketRow+1,rows);});
        for (int j=0;j<rows;++j) {
            const auto& driver=drivers[start+j];
            const float y=280.f+j*32;
            const Box box{51,y-16,1170,32};
            const bool chosen=j==s.marketRow;
            if (chosen) b.rect(box,teal);
            else if (driver.seat && *driver.seat<2) b.rect(box,field);
            else if (j%2==0) b.rect(box,card);
            const auto col=chosen?card:ink;
            ui.text(65,y,driver.name,18,col,Face::bold,185);
            ui.text(263,y,std::to_string(driver.age),16,col);
            ui.text(327,y,affiliation(c,driver),16,chosen?mint:driver.seat?teal:dim,Face::mono,180);
            ui.text(521,y,latest(c,driver),16,chosen?mint:dim,Face::mono,444);
            ui.text(1003,y,std::to_string(driver.wins),16,col,Face::mono,65,Align::centre);
            ui.text(1060,y,money(driver.asking),16,col);
            ui.text(1138,y,"OPEN  >",15,chosen?mint:teal);
            ui.row("candidate-"+std::to_string(driver.id),box,[open,driver]{open(driver);},(chosen||(j==0&&(s.marketRow<0||s.marketRow>=rows)))?VK_RETURN:0);
        }
    }
    ui.lineAt(649,51,1221,ink);
    if (pages>1) {
        ui.button("market-page-back",{239,687,110,43},"< BACK",VK_LEFT,[&s,pages]{s.marketPage=wrap(s.marketPage-1,pages);s.marketRow=-1;});
        ui.text(364,708,"Page "+std::to_string(s.marketPage+1)+" / "+std::to_string(pages),17);
        ui.button("market-page-next",{524,687,110,43},"NEXT >",VK_RIGHT,[&s,pages]{s.marketPage=wrap(s.marketPage+1,pages);s.marketRow=-1;});
    } else ui.hint(gp?"Select a driver to review their file.":"Select a driver to review terms, fees and results.",gp?401.f:540.f);
    if (gp) {
        ui.nav("staff-duty",{651,687,168,43},"DUTY ROSTER",'S');
        ui.nav("staff-academy",{828,687,175,43},"JUNIOR TEAM",'J');
    }
    ui.button("office-back",{1012,687,209,43},"TEAM OFFICE",0,[&f]{f.go("office");});
}

namespace {

using career::detail::count;
using career::detail::integer;
using career::detail::item;
using career::detail::optional;
using career::detail::str;

void duty(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto& registry=c.campaign()["contracts"];
    const int seat=s.dutySeat;
    const auto& agreements=registry["agreements"].as_array();
    const auto active=[&](int car){
        return std::find_if(agreements.rbegin(),agreements.rend(),[car](const Json& deal){
            return deal["seat"]==Json(car) && deal["state"]==Json("Signed");});
    };
    const auto agreement=active(seat);
    personnelTabs(ui,"Duty roster",std::to_string(c.year())+"   /   WORKS DRIVERS");
    for (int i=0;i<2;++i) ui.button("deal-car-"+std::to_string(i),{317.f+456.f*i,244,447,42},
        digits(7+i)+"   /   "+seatName(c,i),'7'+i,[&s,i]{s.dutySeat=i;},i==seat?Style::selected:Style::soft);
    const auto negotiate=[&f,&s,seat] {s.driver=-1;f.seat=seat;f.go("staff-offer");};
    if (agreement==agreements.rend()) {
        ui.text(317,345,"Sign a driver to open this schedule.",22,ink,Face::bold,892);
        ui.button("deal-offer",{317,390,294,42},"NEGOTIATE",VK_RETURN,negotiate,Style::accept);
        return;
    }
    const auto& deal=*agreement;
    const auto& terms=deal["terms"];
    int laps=integer(deal,"laps");
    for (const auto& brief:c.campaign()["briefs"]["files"].as_array()) {
        const auto& trials=optional(brief,"tests");
        if (!trials.is_array()) continue;
        for (const auto& trial:trials.as_array()) if (trial.value("year",0)==c.year() && trial.value("driver","")==str(deal,"name"))
            for (const auto& course:trial["courses"].as_array()) laps+=1+count(course["observations"]);
    }
    ui.metric({317,306,286,82},"Starts made / guaranteed",deal["starts"].dump()+"  /  "+terms["starts"].dump());
    ui.metric({620,306,286,82},"Test laps / guaranteed",std::to_string(laps)+"  /  "+terms["tests"].dump());
    ui.metric({923,306,298,82},"Medical absences",deal["excused"].dump());
    ui.field(317,425,428,"Team status",status.at(integer(terms,"status")));
    ui.field(317,464,428,"Equipment",terms["first"].get<bool>()?"First prototype":"Open allocation");
    ui.field(317,503,428,"Performance",targets.at(integer(terms,"target")));
    ui.field(778,425,443,"Retainer",money(integer(deal,"salary"))+" / "+deal["years"].dump()+" yr left");
    ui.field(778,464,443,"Per victory",money(integer(deal,"bonus")));
    ui.field(778,503,443,"Agent",str(deal,"agent"));
    if (c.winter()) {
        ui.text(317,562,"Test laps count in practice and matched engineering trials.",18,ink,Face::body,903);
        ui.button("deal-offer",{317,602,334,44},"RENEGOTIATE",VK_RETURN,negotiate,Style::accept);
        ui.nav("market",{670,602,298,44},"DRIVER MARKET");
        return;
    }
    if (c.complete() || c.retired() || locked(c)) {
        ui.text(317,577,"The grid is locked. Any outstanding claims are listed under Disputes.",18,ink,Face::body,903);
        return;
    }
    const auto& substitutes=registry["substitutes"];
    const int current=item(substitutes,seat).get<int>(),other=item(substitutes,1-seat).get<int>();
    const int guest=integer(c.campaign()["invitation"],"driver");
    std::vector<int> eligible{-1};
    for (const auto& d:c.roster()) if (!d.seat && d.id!=other && d.id!=guest && career::detail::medicallyFit(c.document(),d.id))
        eligible.push_back(d.id);
    const auto selected=std::ranges::find(eligible,current);
    const int index=selected==eligible.end()?0:int(selected-eligible.begin());
    const auto change=[&f,seat](int uid){f.edit([seat,uid](Book& book){office::substitute(book,seat,uid);},"Race duties filed.");};
    ui.text(317,570,"NEXT RACE",16,teal);
    f.arrows("deal-rotate",{463,550,464,40},current<0?seatName(c,seat):driverName(c,current),
        [change,uid=eligible[wrap(index-1,int(eligible.size()))]]{change(uid);},
        [change,uid=eligible[wrap(index+1,int(eligible.size()))]]{change(uid);},VK_LEFT,VK_RIGHT);
    ui.button("deal-regular",{945,550,276,40},"RESTORE CONTRACT",0,[change]{change(-1);},current<0?Style::inactive:Style::soft);
    ui.text(317,631,"Reserves cost £3k a race. Medical absences are excused from start guarantees.",16,teal,Face::mono,903);
}

void bids(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto& rows=c.campaign()["contracts"]["bids"].as_array();
    const auto pending=std::ranges::count_if(rows,[](const Json& row){return row["state"]==Json("Open");});
    personnelTabs(ui,"Rival offers",std::to_string(pending)+" AWAITING REPLY");
    if (rows.empty()) {
        ui.text(317,304,"No offers on file.",25,ink,Face::bold,892);
        ui.text(317,357,"Rivals may try to buy out a driver with time left on a multi-year contract.",18,ink,Face::body,897);
        return;
    }
    s.bid=wrap(s.bid,int(rows.size()));
    const auto index=rows.size()-1-s.bid;
    const auto& row=rows[index];
    const auto year=integer(row,"year"),dest=integer(row,"destination");
    const auto team=c.teams(year).at(dest/2);
    ui.cycle("deal-bid",{317,245,904,40},std::to_string(year)+"   /   "+driverName(c,integer(row,"driver"))+
        "   /   "+str(row,"state"),s.bid,int(rows.size()),true);
    ui.title(317,331,team+"   /   Car "+digits(dest+7),26,ink,880);
    ui.metric({317,376,294,82},"Transfer payment",money(integer(row,"fee")));
    ui.metric({622,376,294,82},"Annual pay",money(integer(row,"salary")));
    ui.metric({927,376,294,82},"New term",row["years"].dump()+(integer(row,"years")==1?" year":" years"));
    ui.text(317,510,"Accepting releases your driver immediately. The buyer pays its own outgoing driver.",18,ink,Face::body,892);
    ui.text(317,551,"You may ask once for £6k more. The other team can withdraw its offer.",18,ink,Face::body,892);
    constexpr std::array names{"REFUSE","ASK FOR £6k MORE","SELL CONTRACT"};
    constexpr std::array ids{"deal-reject","deal-counter","deal-accept"};
    constexpr std::array replies{office::TransferReply::reject,office::TransferReply::counter,office::TransferReply::accept};
    for (int i=0;i<3;++i) {
        const bool disabled=row["state"]!=Json("Open") || (i==1 && row["countered"].get<bool>()) || locked(c) || !c.winter();
        ui.button(ids[i],{317.f+305.f*i,603,294,43},names[i],0,[&f,&s,index,reply=replies[i]]{
            f.edit([index,reply](Book& book){office::answerBid(book,index,reply);},"Transfer response filed.");s.driver=-1;
        },disabled?Style::inactive:i==2?Style::accept:Style::soft);
    }
}

void disputes(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto& registry=c.campaign()["contracts"];
    const auto& rows=registry["claims"].as_array();
    const auto pending=std::ranges::count_if(rows,[](const Json& row){return row["state"]==Json("Pending");});
    personnelTabs(ui,"Contract disputes",std::to_string(pending)+" PENDING");
    if (rows.empty()) {
        ui.text(317,303,"No claims have been filed.",24,ink,Face::bold,892);
        ui.text(317,361,"A driver can seek compensation for a broken guarantee.",18,ink,Face::body,892);
        ui.text(317,410,"Check the signed terms on Duty roster before allocating a new prototype.",18,ink,Face::body,892);
        return;
    }
    s.claim=wrap(s.claim,int(rows.size()));
    const auto index=rows.size()-1-s.claim;
    const auto& row=rows[index];
    const auto& deal=item(registry["agreements"],integer(row,"agreement"));
    const auto& terms=deal["terms"];
    ui.cycle("deal-claim",{317,243,904,40},deal["year"].dump()+" R"+digits(integer(row,"round"))+"   /   "+str(deal,"name")+
        "   /   "+str(row,"reason"),s.claim,int(rows.size()),true);
    ui.field(317,332,442,"Claimed by",str(deal,"agent"));ui.field(780,332,441,"Compensation",money(integer(row,"amount")));
    ui.field(317,385,442,"Status",str(row,"state"));ui.field(780,385,441,"Paid",money(integer(row,"paid")));
    ui.text(317,441,std::string(status.at(integer(terms,"status")))+"   /   "+terms["starts"].dump()+" starts   /   "+
        terms["tests"].dump()+" test laps",17,teal,Face::mono,897);
    ui.text(317,508,"Settlement repairs trust. Mediation costs £3k and may halve the award.",19,ink,Face::body,897);
    ui.text(317,548,"The accounts office pays unresolved claims in full when the season closes.",19,ink,Face::body,897);
    const bool disabled=row["state"]!=Json("Pending") || locked(c) || c.retired();
    const auto resolve=[&f,index](bool mediate){f.edit([index,mediate](Book& book){office::resolveClaim(book,index,mediate);},"Claim resolved.");};
    ui.button("deal-mediate",{317,604,438,44},"SEEK MEDIATION   £3k",0,[resolve]{resolve(true);},disabled?Style::inactive:Style::soft);
    ui.button("deal-pay",{775,604,446,44},"SETTLE   "+money(integer(row,"amount")),0,[resolve]{resolve(false);},disabled?Style::inactive:Style::accept);
}

} // namespace

void driverPage(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto& page=f.page;
    if (page=="staff-offer") {
        const auto roster=c.roster();
        if (roster.empty()) {ui.header("CAREER / DRIVER REGISTER");ui.back("market");return;}
        auto selected=std::ranges::find(roster,s.driver,&career::Driver::id);
        if (selected==roster.end()) {
            selected=std::ranges::find(roster,seatDeal(c,f.seat).value("driver",-1),&career::Driver::id);
            if (selected==roster.end()) selected=roster.begin();
            selectDriver(s,c,f.seat,*selected,true);
        }
        if (gp) gpOffer(ui,*selected,roster);
        else quickOffer(ui,*selected);
    } else if (!gp) f.go("market");
    else if (page=="staff-duty") duty(ui);
    else if (page=="staff-bids") bids(ui);
    else if (page=="staff-disputes") disputes(ui);
    else if (page=="staff-academy" || page=="staff-junior-results") constructorPage(ui);
    else {
        personnelTabs(ui,page=="staff-profile"?"Driver file":page=="staff-timesheets"?"Timesheets":"Paddock ties","");
        profilePage(ui);
    }
}

void accountsPage(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    ui.header("CAREER / TEAM LEDGER");
    careerTabs(ui,"accounts");
    ui.title(51,195,"TEAM LEDGER",35);
    ui.text(1221,194,"CASH AND TRANSFER NEWS",15,teal,Face::mono,420,Align::right,1);
    b.rect({51,231,1170,100},dark);
    const auto& first=seatDeal(c,0);
    const auto& second=seatDeal(c,1);
    const std::array values{c.funds(),first.value("salary",0)+second.value("salary",0),
        12*(first.value("bonus",0)+second.value("bonus",0)),20*(first.is_null()+second.is_null()),factoryCharge(c),c.available()};
    constexpr std::array<std::string_view,6> labels{"FUNDS","SALARIES","MAX BONUSES","OPEN SEATS","FACTORY","AVAILABLE"};
    for (int i=0;i<6;++i) {
        const float x=73.f+193.f*i;
        ui.text(x,259,labels[i],15,mint);ui.title(x,298,money(values[i]),28,card,180);
    }
    const auto& news=c.document()["market"]["news"].as_array();
    const auto& log=c.document()["journal"].as_array();
    const int total=int(news.size()+log.size());
    const int pages=std::max(1,(total+7)/8);
    s.logPage=std::clamp(s.logPage,0,pages-1);
    const int start=s.logPage*8;
    for (int i=0;i<8 && i+start<total;++i) {
        const int index=start+i;
        const bool isNews=index<int(news.size());
        const float y=362.f+i*39;
        const auto& entry=isNews?news[index]:log[total-1-index];
        ui.text(56,y,isNews?"MARKET":"BOOKS",16,isNews?red:teal);
        ui.text(186,y,entry.as_string(),18,ink,Face::mono,1010);
        ui.lineAt(y+19);
    }
    ui.back("office");
    ui.hint("Pay and factory costs due "+money(c.due())+". Core factory grant £15k.",gp?476.f:620.f);
    if (gp) ui.nav("staff-cash",{725,687,124,43},"CASH BOOK",'C');
    if (s.logPage>0) ui.button("ledger-newer",{865,687,171,43},"NEWER",VK_LEFT,[&s]{--s.logPage;});
    if (s.logPage+1<pages) ui.button("ledger-older",{1050,687,171,43},"OLDER",VK_RIGHT,[&s]{++s.logPage;});
}

} // namespace df::ui::personnel
