#include "driver_ui_internal.hpp"

namespace df::ui::driver_desk {
namespace {
using Meeting=office::Meeting;
using Tactic=drivers::Tactic;
constexpr std::array orders{"Free to race","Hold","Let by","Defend"};

std::string_view trust(double value) {
    if (value<.22) return "Broken";
    if (value<.45) return "Strained";
    return value>=.76?"Strong":"Steady";
}
std::string_view bond(const office::DriverBond& value) {
    if (value.rivalry>=.68) return value.respect<.60?"Fierce rivals":"Sporting rivals";
    if (value.respect<.34) return "Wary";
    if (value.respect>=.78 && value.rivalry<.35) return "Friends";
    if (value.respect>=.69) return "Respectful";
    return "Professional";
}
std::string tally(int count,std::string_view one,std::string_view many) {
    return std::to_string(count)+" "+std::string(count==1?one:many);
}
std::string history(const office::DriverBond& value) {
    if (value.clashes && value.respect<.52) return tally(value.clashes,"contact","contacts");
    if (value.assists) return tally(value.assists,"team assist","team assists");
    if (value.battles) return tally(value.battles,"close duel","close duels");
    return "No recent duel";
}
struct Reply {std::string_view key,text;};
constexpr std::array teamReplies{
    Reply{"","No request"},Reply{"refuse_hold","Hold refused"},Reply{"refuse_yield","Swap refused"},
    Reply{"loan","Loan agreed"},Reply{"return","Returning place"},Reply{"kept","Promise kept"},
    Reply{"broken","Promise broken"},Reply{"talk","Talk complete"},Reply{"rival","Rival close"},
    Reply{"cancelled","Loan cancelled"}
};
std::string_view lookup(std::span<const Reply> options,std::string_view key) {
    for (const auto& row:options) if (row.key==key) return row.text;
    return options.front().text;
}
std::pair<std::string_view,std::string> teamReply(const office::DriverSession& state,int seat) {
    if (state.owed()==seat) return {"Return due","Give the place back to "+digits(8-seat)+" before the flag."};
    if (state.owed()>=0) return {"Place owed",digits(8-seat)+" owes this driver a place before the flag."};
    if (state.loan()>=0) return {"Loan agreed","Waiting for a safe opportunity to exchange places."};
    auto signal=state.signal(seat);
    auto reply=lookup(teamReplies,signal);
    if (signal=="cancelled") return {reply,"The agreement ended without a penalty."};
    if (signal=="broken") return {reply,"The team did not return the promised place."};
    if (signal=="kept") return {reply,"The team kept its word. Trust has improved."};
    if (state.trust(seat)<.45 || signal.starts_with("refuse_"))
        return {reply,state.talked(seat)?"Offer to return the place or let them race.":"A swap may be refused. Clear the air first."};
    if (state.talked(seat)) return {reply,"The team has listened. A loan is easier to accept."};
    const auto& relationship=state.bond(0,1);
    if (relationship.rivalry>=.6) return {reply,"Close competition between teammates is raising tension."};
    if (relationship.respect>=.72) return {reply,"The drivers give each other room in a close fight."};
    return {reply,"No outstanding agreements."};
}
void teamCard(Front& f,Box box,int i) {
    auto& b=f.b;const auto& w=run(f);const auto& state=w.team();
    const float x=box.x,l=x+18,r=box.right()-18;
    const bool running=onTrack(f,i) && w.choice().seat!=i,mate=onTrack(f,1-i);
    const auto tactic=w.started()?w.requestedOrder(i).tactic:Tactic::race;
    const bool ahead=running && mate && w.race().cars[i].position<=w.race().cars[1-i].position;
    sheet(f,box,i);
    b.rect({x+1,194,box.w-2,117},dark);
    small(b,l,213,"TRUST IN TEAM",steel);
    b.title(l,235,trust(state.trust(i)),30,gold,258);
    b.rule({x+287,209},{x+287,263},cellLine);
    small(b,x+305,213,"LAST RADIO REPLY",steel,247);
    const auto [signal,note]=teamReply(state,i);
    b.label(x+305,235,signal,22,signal.ends_with("refused")?heat:mint,Face::bold,252);
    b.rect({l,273,542,28},0x20393b);
    b.rect({l,273,3,28},gold);
    b.label(l+10,279,note,15,card,Face::body,524);
    for (auto [at,label]:{std::pair{l+10,"NO."},{l+51,"DRIVER"},{l+255,"RELATIONSHIP"}})
        small(b,at,329,label,teal);
    small(b,r,329,"RECENT HISTORY",teal,150,Align::right);
    int row=0;
    for (auto other:{1-i,2,3,4,5}) {
        const float y=347.f+35*row++;
        const bool teammate=other<2;
        const auto& d=w.spec().grid[other];
        const auto& record=state.bond(i,other);
        if (teammate) b.rect({l,y,542,35},field);
        b.rule({l,y},{r,y},line);
        b.rect({l+6,y+5,30,24},teammate?teal:paper);
        if (!teammate) b.border({l+6,y+5,30,24},line);
        b.label(l+21,y+11,digits(d.carNumber),12,teammate?white:ink,Face::mono,29,Align::centre);
        b.label(l+51,y+(teammate?3:9),d.name,14,ink,Face::bold,194);
        if (teammate) small(b,l+51,y+20,"TEAMMATE",teal,125);
        b.label(l+255,y+10,bond(record),13,record.rivalry>=.68&&record.respect<.60?red:teal,Face::bold,158);
        b.label(r,y+11,history(record),12,dim,Face::body,134,Align::right);
    }
    b.rule({l,530},{r,530},line);
    small(b,l,546,"TEAM ORDERS",teal);
    small(b,r,546,running?"CHOOSE A CALL":"AVAILABLE IN THE RACE",dim,249,Align::right);
    constexpr std::array labels{"FREE TO RACE","HOLD","LET BY","CLEAR THE AIR","LEND PLACE"};
    constexpr std::array ids{"race","hold","yield","talk","loan"};
    const std::array enabled{running&&tactic!=Tactic::race,running&&mate&&tactic!=Tactic::hold,
        ahead&&tactic!=Tactic::yield&&(state.owed()==i||state.owed()<0),running&&!state.talked(i),
        ahead&&tactic!=Tactic::yield&&state.owed()<0&&state.loan()<0&&!state.loanSettled()};
    for (int n=0;n<5;++n) {
        auto area=n<3?Box{l,567,542,37}.column(n,3,7):Box{l,611,542,37}.column(n-3,2,7);
        control(f,"team-"+std::string(ids[n])+"-"+std::to_string(i),area,labels[n],[&f,i,n] {
            if (n==3) {order(f,Command::talk,i);return;}
            order(f,Command::order,i,journal::orderChange(OrderField::tactic,n==4?int(Tactic::yield):n,n==4));
        },enabled[n],running&&n<3&&tactic==Tactic(n));
    }
    if (liveRace(f)) {
        b.rect({x+1,656,box.w-2,30},dark);
        b.label(l,663,tactic==Tactic::yield?"Letting teammate by":orders.at(size_t(tactic)),13,card,Face::bold,302);
        if (state.talked(i)) small(b,r,665,"TALK USED",steel,123,Align::right);
    }
}

constexpr std::array replies{
    Reply{"","No private discussion yet."},Reply{"reassure","I needed to hear that."},
    Reply{"standards","Understood. I'll keep the fight clean."},Reply{"upgrade","I'll be looking for that engine on the grid."},
    Reply{"title","Then don't ask me to sacrifice my race."},Reply{"warn","I'll follow orders. I won't forget this."},
    Reply{"free","Let us settle this on the track."},Reply{"demoted","This wasn't the deal we signed."},
    Reply{"passed","I gave up my place for the team."},Reply{"queue","I lost time waiting for the other car."},
    Reply{"spec","Why is my teammate on the newer engine?"},Reply{"paid","I expect the same chances on a lower salary."},
    Reply{"loan","You kept your word about that place."},Reply{"abandoned","You promised I'd get that place back."},
    Reply{"challenger","I'm ahead on points. Why am I number two?"},Reply{"contender","I still have a chance at the title."},
    Reply{"delivered","That's the upgrade you promised."},Reply{"late","The upgrade never came."},
    Reply{"broken","That order broke our agreement."},Reply{"kept","You kept the agreement."}
};
struct Mood {std::string_view label,concern;};
Mood satisfaction(double level) {
    if (level<=.18) return {"Alienated","My agent is speaking to other teams."};
    if (level<=.35) return {"Unhappy","I want equal treatment and new terms."};
    if (level<.50) return {"Uneasy","I want a fair shot at the other car."};
    if (level<.75) return {"Content","I'm happy to work with the team."};
    return {"Committed","I'll put the team first."};
}
std::string_view role(int leader,int seat) {
    return leader<0?"Equal status":leader==seat?"Number one":"Number two";
}
std::string promise(const office::DriverSession& state,int i) {
    const auto meeting=state.meeting(i);
    const auto verdict=state.verdict(i);
    std::string current;
    if (!verdict.empty()) current="Agreement "+std::string(verdict)+".";
    else if (meeting==Meeting::title) current="Title support. No hold or permanent swap.";
    else if (meeting==Meeting::free) current="Free to race. No holds or permanent swaps.";
    if (state.target(i)) {
        std::string upgrade="Spec ";
        upgrade+=char('A'+state.target(i));
        upgrade+=" by R"+digits(state.due(i));
        if (!current.empty()) return upgrade+"   /   "+current;
        return "Race with engine "+upgrade+".";
    }
    return current.empty()?"No outstanding promise.":current;
}
void politicsCard(Front& f,Box box,int i) {
    auto& b=f.b;const auto& w=run(f);const auto& state=w.team();
    const auto* o=w.spec().setup.find("office");
    const int contracted=o?o->value("leader",-1):-1;
    const bool met=state.meeting(i)!=Meeting::none;
    const float x=box.x,l=x+18,r=box.right()-18;
    sheet(f,box,i);
    b.rect({x+1,315,box.w-2,84},dark);
    small(b,l,329,"TEAM STATUS",steel);
    b.title(l,349,role(state.leader(),i),28,gold,263);
    if (state.priority()==i) small(b,l,381,"• BACKED ON TRACK",mint);
    b.rule({x+287,329},{x+287,384},cellLine);
    small(b,x+305,329,"SATISFACTION",steel,250);
    const auto status=satisfaction(state.satisfaction(i));
    b.title(x+305,349,status.label,28,card,250);
    std::string contract=state.pay(i)?
        std::string(role(contracted,i))+"  /  "+money(state.pay(i))+"  /  "+std::to_string(state.points(i))+" pts":
        w.spec().round?std::to_string(state.points(i))+" pts":"Race weekend";
    auto concern=status.concern;
    if (state.satisfaction(i)>.35 && state.priority()==1-i && state.points(i)>state.points(1-i))
        concern="I'm ahead in the standings. Back me for the title.";
    else if (state.satisfaction(i)>.35 && contracted==i && state.leader()!=i)
        concern="You signed me as number one. Honour that.";
    constexpr std::array fields{"CONTRACT","DRIVER CONCERN","TEAM PROMISE","LAST RESPONSE"};
    const std::array values{contract,std::string(concern),promise(state,i),std::string(lookup(replies,state.reply(i)))};
    for (int n=0;n<4;++n) {
        float y=399.f+40*n;
        if (n==1 && met) b.rect({x+1,y,box.w-2,40},field);
        b.rule({l,y+40},{r,y+40},line);
        small(b,l,y+15,fields[n],teal,126);
        b.label(x+150,y+11,values[n],15,ink,Face::bold,n==1&&met?361.f:408.f);
        if (n==1 && met) {
            b.rect({r-41,y+10,41,20},teal);
            small(b,r-20,y+15,"MET",card,37,Align::centre);
        }
    }
    struct Option {Meeting meeting;std::string_view key,name,help;};
    constexpr std::array options{
        Option{Meeting::reassure,"reassure","REASSURE","Ease frustration and rebuild trust."},
        Option{Meeting::standards,"standards","DEMAND PROFESSIONALISM","Ask for clean racing and cooperation on team orders."},
        Option{Meeting::upgrade,"upgrade","PROMISE AN UPGRADE","Fit a newer engine specification within three rounds."},
        Option{Meeting::title,"title","BACK FOR THE TITLE","Back this driver without hold orders or permanent swaps."},
        Option{Meeting::warn,"warn","ISSUE A WARNING","Gain authority over team orders at a cost to trust and morale."},
        Option{Meeting::free,"free","ALLOW FREE RACING","Let both drivers race without hold orders or permanent swaps."}
    };
    const bool garage=preRace(f),race=liveRace(f);
    const auto* carRace=race?&w.race():nullptr;
    small(b,l,572,"PRIVATE MEETING",teal);
    small(b,r,572,!met&&(garage||race)?"AVAILABLE":"UNAVAILABLE",dim,175,Align::right);
    for (int n=0;n<6;++n) {
        auto opt=options[n];
        const bool allowed=(garage||race) && (opt.meeting!=Meeting::upgrade || !w.spec().entry.is_null()) &&
            state.canMeet(i,opt.meeting,w.revision(i),garage,carRace);
        control(f,"politics-"+std::string(opt.key)+"-"+std::to_string(i),{l+183*(n%3),596.f+41*(n/3),176,34},
            std::string(opt.name),[&f,i,opt]{order(f,Command::privateMeeting,i,int(opt.meeting));},allowed,
            state.meeting(i)==opt.meeting,0,std::string(opt.help));
    }
}
}

void team(Front& f) {
    heading(f,Panel::team);
    teamCard(f,leftSheet,0);teamCard(f,rightSheet,1);
    footer(f,lab(run(f),Panel::team)&&preRace(f)?"1989 RIVALRY TEST   /   07 distrusts the team. Esc then R to race.":
        "Clear the air once per driver. A loan promises to return the place.",{Panel::mind,Panel::politics});
}
void politics(Front& f) {
    heading(f,Panel::politics);
    auto& b=f.b;
    const auto& w=run(f);const auto& state=w.team();
    b.rect({48,146,1184,110},paper);b.border({48,146,1184,110},ink);
    small(b,66,158,"DRIVER HIERARCHY",teal);
    small(b,1214,158,preRace(f)?"SET BEFORE THE RACE":"HIERARCHY LOCKED",dim,244,Align::right);
    constexpr std::array hierarchy{0,-1,1};
    for (int n=0;n<3;++n) {
        const int seat=hierarchy[n];
        const auto id=seat<0?"politics-equal-0":"politics-lead-"+std::to_string(seat);
        control(f,id,{66.f+386*n,181,376,44},seat<0?"EQUAL STATUS":digits(7+seat)+"   /   NUMBER ONE",
            [&f,seat]{order(f,Command::hierarchy,0,seat);},preRace(f)&&state.leader()!=seat,state.leader()==seat,0,
            "Changing the signed hierarchy can cost trust at the race start.");
    }
    const int leader=state.priority();
    b.label(66,231,leader<0?"Both drivers have equal backing.":"Car "+digits(7+leader)+" has priority on track.",14,dim,Face::body,1100);
    politicsCard(f,{48,270,578,417},0);politicsCard(f,{654,270,578,417},1);
    footer(f,lab(w,Panel::politics)&&preRace(f)?"1991 POLITICS TEST   /   Hold one meeting per driver. Esc then R to race.":
        "One private meeting per driver each weekend.",{Panel::team});
}
} // namespace df::ui::driver_desk
