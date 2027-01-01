#include "gl.hpp"
#include "paddock_ui_internal.hpp"
#include "staff_ui_internal.hpp"
#include <algorithm>

namespace df::ui::paddock {
namespace {
using career::detail::RaceRecord;
using career::firstYear;

std::string surname(std::string_view name) {
    const auto last=name.find_last_of(' ');
    return std::string(last==name.npos?name:name.substr(last+1));
}
int completedYears(const Book& book) {return book.year()-firstYear+book.complete();}

career::Retrospective review(const Book& book) {
    if (book.mode()==Mode::GP1) return book.retrospective();
    career::Retrospective report;
    report.seasons=completedYears(book);
    for (int y=firstYear;y<=book.year();++y) {
        const auto& records=book.season(y)["records"].as_array();
        report.rounds+=int(records.size());
        for (int n=0;n<int(records.size());++n) {
            const auto result=RaceRecord::load(records[n]);
            if (const auto pole=result.pole()) report.poles+=*pole<2;
            for (int p=0;p<3;++p) {
                const auto car=result.result.order[p];
                report.podiums+=car<2 && result.result.finish[car].has_value();
            }
            if (const auto winner=result.winner();winner && *winner<2) {
                ++report.wins;
                if (!report.firstWin) {
                    report.firstWin=career::Start{career::SessionKind::Championship,y,n,*winner+7,1,result.result.laps[*winner],
                        result.track,book.names(y).at(*winner),book.teams(y).front(),{},result.result.finish[*winner],{}};
                }
            }
        }
        if (records.size()!=career::detail::seasonRounds) continue;
        const auto table=book.standings(true,{},y);
        const auto rank=int(std::ranges::find(table,0,&career::Standing::index)-table.begin())+1;
        report.positions.push_back(rank);
        if (rank==1) report.constructorTitles.push_back(y);
        const auto champion=book.standings(false,{},y).front();
        if (champion.index<2) report.driverTitles.push_back(champion.name);
    }
    report.cash=book.funds()-book.due();
    return report;
}

void oldHistory(Sheet& s) {
    const auto& c=s.c;
    const auto seasons=completedYears(c);
    const auto r=review(c);
    s.b.header("CAREER HISTORY",c.year(),"SEASON "+digits(c.year()-firstYear+1));
    personnel::Desks keys;
    personnel::Sheet old{s.f,keys,c,s.b,c.mode()==Mode::GP1};
    personnel::careerTabs(old,"archive");
    s.text(51,192,"CAREER HISTORY",34,ink,Face::title,850);
    s.text(1221,192,upper(c.teams().front()),13,teal,Face::mono,331,Align::right,1);
    const std::array values{seasons,r.wins,int(r.driverTitles.size()),int(r.constructorTitles.size())};
    constexpr std::array labels{"Seasons","Team wins","Driver titles","Team titles"};
    for (int i=0;i<4;++i) s.metric({51.f+292.5f*i,230,292.5f,91},labels[i],std::to_string(values[i]));
    constexpr std::array xs{54.f,166.f,440.f,672.f,1044.f,1137.f};
    constexpr std::array headers{"YEAR","DRIVERS' CHAMPION","CONSTRUCTOR","OUR DRIVERS","POS","PTS"};
    for (int i=0;i<int(xs.size());++i) s.text(xs[i],350,headers[i],12,dim);
    const int pages=(seasons+7)/8;
    const int first=seasons-1-8*std::clamp(s.v.historyPage,0,std::max(0,pages-1));
    if (seasons==0) s.text(640,484,"Complete your first season to open the records.",20,teal,Face::bold,1160,Align::centre);
    for (int i=0;i<8 && i<=first;++i) {
        const auto y=firstYear+first-i;
        const auto table=c.standings(true,{},y);
        const auto driver=c.standings(false,{},y).front();
        const auto self=std::ranges::find(table,0,&career::Standing::index);
        const int rank=int(self-table.begin())+1;
        const auto names=c.names(y);
        const float row=389.f+35*i;
        if (rank==1) s.b.rect({51,row-16,1170,33},tint);
        s.text(xs[0],row,std::to_string(y),15,teal);
        s.text(xs[1],row,driver.name,15,ink,Face::bold,264);
        s.text(xs[2],row,table.front().name,15,teal,Face::bold,222);
        s.text(xs[3],row,surname(names.at(0))+" / "+surname(names.at(1)),14,ink,Face::body,356);
        s.text(xs[4],row,"P"+std::to_string(rank),14);
        s.text(xs[5],row,std::to_string(self->points),14);
        s.text(1190,row,"›",16,teal);
        s.lineAt(row+17,51,1221);
        s.link("past-"+std::to_string(y),{51,row-16,1170,33},[&f=s.f,&v=s.v,y]{
            v.year=y;v.round=-1;v.historyOrigin="archive";v.choices["history-detail"]=0;f.go("paddock-year");
        });
    }
    s.back(c.retired()?"retrospective":"office","OFFICE");
    s.text(246,708,"Select a year to open the original standings and results.",12,teal,Face::mono,595);
    if (s.v.historyPage>0) s.action("later",{865,687,171,43},"NEWER",[&v=s.v]{--v.historyPage;});
    if (s.v.historyPage+1<pages) s.action("earlier",{1050,687,171,43},"OLDER",[&v=s.v]{++v.historyPage;});
    s.files();
}

void oldYear(Sheet& s) {
    const auto& c=s.c;
    const auto y=std::clamp(s.v.year,firstYear,c.year());
    const auto& season=c.season(y);
    const auto& rounds=season["records"];
    const int total=count(rounds);
    const auto names=c.names(y);
    const auto teams=c.teams(y);
    const auto where=s.selection("history-detail",3);
    s.b.header("CAREER HISTORY",y,"SEASON FILE");
    s.text(51,126,std::to_string(y)+" GRAND PRIX SEASON",31,ink,Face::title,945);
    constexpr std::array labels{"STANDINGS","ROUND RESULTS","CONTRACTS & LEDGER"};
    for (int i=0;i<int(labels.size());++i) s.action("history-detail-"+std::to_string(i),{51.f+257*i,166,244,43},labels[i],
        [&v=s.v,i]{v.choices["history-detail"]=i;},'1'+i,where==i?Style::selected:Style::soft);
    if (where==0) {
        for (int column=0;column<2;++column) {
            const float x=51.f+597*column;
            const auto placing=c.standings(column!=0,{},y);
            const int pages=(int(placing.size())+7)/8;
            const std::string key=column?"history-entrants":"history-drivers";
            const auto p=s.selection(key,pages);
            s.b.rect({x,239,573,40},dark);
            s.text(x+17,259,column?"CONSTRUCTORS":"DRIVERS",13,card,Face::mono,350,Align::left,1);
            s.text(x+465,259,"WINS",11,card,Face::mono,64,Align::centre);
            s.text(x+536,259,"POINTS",11,card,Face::mono,68,Align::centre);
            for (int i=0;i<8 && i+8*p<int(placing.size());++i) {
                const auto rank=i+8*p;
                const auto& row=placing[rank];
                const float top=284.f+i*38;
                s.b.rect({x,top,573,37},i%2?field:card);
                s.text(x+17,top+18,digits(rank+1),13,teal);
                s.text(x+77,top+18,row.name,15,ink,Face::bold,345);
                s.text(x+465,top+18,std::to_string(row.wins),13,ink,Face::mono,64,Align::centre);
                s.text(x+536,top+18,row.excluded?"EXCL":std::to_string(row.points),14,teal,Face::bold,68,Align::centre);
            }
            if (pages>1) s.cycle(key,{x+220,601,353,38},"Page "+std::to_string(p+1)+" of "+std::to_string(pages),pages);
        }
    } else if (where==1 && total) {
        const int n=wrap(s.v.round,total);
        const auto race=RaceRecord::load(item(rounds,n));
        s.cycle("history-round",{51,230,613,43},"R"+digits(n+1)+"   /   "+readable(race.track),s.v.round,total,true);
        s.text(1221,252,race.result.weather,14,teal,Face::mono,390,Align::right);
        s.b.rect({51,294,1170,37},dark);
        for (auto [x,label]:std::array<std::pair<float,const char*>,6>{{{67.f,"POS"},{129.f,"NO."},{214.f,"DRIVER"},
                 {549.f,"ENTRANT"},{893.f,"TIME / STATUS"},{1130.f,"POINTS"}}}) s.text(x,312,label,12,card);
        for (int p=0;p<6;++p) {
            const int car=race.result.order[p];
            const int uid=race.entry.is_null()?car:item(race.entry["people"],car).get<int>();
            const int entrant=race.entry.is_null()?car/2:item(race.entry["owners"],car).get<int>();
            const auto finish=race.result.finish[car];
            const float row=351.f+p*44;
            s.text(67,row,finish?digits(p+1):"—",15,teal);
            s.text(129,row,digits(car+7),13);
            s.text(214,row,names.at(uid),16,ink,Face::bold,311);
            s.text(549,row,teams.at(entrant),15,ink,Face::body,313);
            s.text(893,row,finish?time(finish):race.result.reasons[car],14,ink,Face::mono,230);
            s.text(1130,row,std::to_string(race.points(car)),14,teal);
            s.lineAt(row+21,51,1221);
        }
        if (c.mode()==Mode::GP1) s.action("history-archive-result",{871,624,350,36},"PERIOD CLASSIFICATION",[&f=s.f,&v=s.v,y,n]{
            v.year=y;v.round=n;v.archiveView=0;f.issue("paddock-archives");
        });
    } else if (where==2) {
        const auto& history=c.document()["history"];
        const auto& current=c.document();
        const auto& year=y==c.year()?current:item(history,y-firstYear);
        const auto& contracts=y==c.year()?current["market"]["seats"]:year["contracts"];
        const auto& roster=current["market"]["drivers"];
        for (int i=0;i<count(contracts);++i) {
            const auto& contract=item(contracts,i);
            const auto& car=item(year["designs"],i/2);
            const float row=250.f+i*35;
            const auto name=contract.is_null()?std::string("Open seat"):str(item(roster,integer(contract,"driver")),"name");
            s.text(67,row,digits(i+7),13,teal);
            s.text(129,row,name,15,ink,Face::bold,316);
            if (!contract.is_null()) s.text(473,row,money(integer(contract,"salary"))+" / yr    "+money(integer(contract,"bonus"))+
                " / win    "+contract["years"].dump()+" yr",13,ink,Face::mono,403);
            s.text(922,row,std::to_string(440+8*integer(car,"engine"))+" hp   /   "+std::to_string(600-4*integer(car,"chassis"))+" kg",13,teal);
            s.lineAt(row+17,51,1221);
        }
        const auto& journal=year["journal"];
        const int pages=(count(journal)+3)/4;
        const auto which=s.selection("history-ledger",pages);
        s.text(51,481,"FROM THE LEDGER",13,teal,Face::mono,360,Align::left,1);
        for (int i=0;i<4 && 4*which+i<count(journal);++i) s.text(51,519.f+31*i,item(journal,which*4+i).as_string(),13,ink,Face::mono,1160);
        if (pages>1) s.cycle("history-ledger",{875,626,346,35},"Ledger page "+std::to_string(which+1)+" of "+std::to_string(pages),pages,true);
    } else s.text(51,270,"No rounds classified.",18,ink,Face::bold);
    s.back(s.v.historyOrigin,"HISTORY");
    s.files();
}

void chart(Sheet& s,const career::Retrospective& r) {
    constexpr Box area{733,452,488,132};
    s.b.rect(area,dark);
    if (r.positions.empty()) {
        s.text(750,483,"CONSTRUCTORS' CHAMPIONSHIP",12,0x96e8c5,Face::mono,450,Align::left,1);
        s.text(750,534,"The first result is filed after round 12.",15,card,Face::body,449);
        return;
    }
    const int n=std::min(33,int(r.positions.size()));
    s.text(749,474,"CONSTRUCTORS' FINISHES",12,0x96e8c5,Face::mono,302,Align::left,1);
    s.text(1204,474,std::to_string(firstYear+r.seasons-n)+" – "+std::to_string(firstYear+r.seasons-1),12,card,Face::mono,144,Align::right);
    for (int rank=1;rank<=3;++rank) {
        const float y=482.f+25*rank;
        s.text(749,y,"P"+std::to_string(rank),12,rank==1?gold:0x96e8c5);
        s.lineAt(y,787,1202,0x324f4d);
    }
    for (int i=0;i<n;++i) {
        const auto rank=r.positions[r.positions.size()-n+i];
        const auto x=794.f+i*399.f/std::max(n-1,17);
        const auto y=482.f+25*std::min(3,rank);
        if (rank>3) s.text(x,y+9,std::to_string(rank),10,gold,Face::mono,18,Align::centre);
        else s.b.rect({x-4,y-4,9,9},rank==1?gold:card);
    }
}

void confirmDecision(Sheet& s,const career::Retrospective& r) {
    const bool retire=s.v.decision==1;
    const auto next=s.c.year()+1;
    s.text(51,130,retire?"RETIRE FROM GP1?":"ENTER THE "+std::to_string(next)+" CHAMPIONSHIP?",30,ink,Face::title,914);
    s.text(1221,130,"PRINCIPAL'S DECISION",12,teal,Face::mono,331,Align::right,1);
    s.b.rect({51,187,1170,134},dark);
    s.text(76,231,upper(s.c.teams().front()),36,card,Face::title,1092);
    s.text(77,286,"1967 – "+std::to_string(s.c.year())+"    /    "+std::to_string(r.seasons)+" SEASONS    /    "+
        std::to_string(r.wins)+" RACE WINS",15,0x96e8c5);
    const std::array<std::string_view,3> lines=retire?std::array<std::string_view,3>{
        "The rolling save becomes a permanent, read-only archive.",
        "You can revisit results, drawings, photographs, people, contracts and the press.",
        s.c.ironman()?"Ironman ends here. This career cannot be reopened for competition.":"Make a copy in Career Files before retiring if you want to race again from here."}:
        std::array<std::string_view,3>{"The historical formula gives way to a new generation of drivers and constructors.",
        "Engineers will propose new technology and the national clubs will keep voting on rules.",
        "Your contracts, results, factories, ownership and outstanding debts carry forward."};
    for (int i=0;i<3;++i) s.text(53,375.f+46*i,lines[i],i?16:18,ink,i?Face::body:Face::bold,1160);
    s.text(53,535,"Outstanding hearings, votes, bonuses and contract disputes will be settled.",14,teal,Face::mono,1160);
    if (retire && !s.c.ironman()) s.navigate("files",{51,598,286,48},"CAREER FILES   F12",VK_F12);
    s.action("confirm-decision",{781,598,440,48},retire?"CONFIRM RETIREMENT   ENTER":"START "+std::to_string(next)+"   ENTER",
        [&f=s.f,&v=s.v,retire,next]{
            if (retire) f.edit([](Book& book){book.retire();},"Principal retired. The archives are open.");
            else f.edit([&f](Book& book){book.advance(f.root/"circuits",f.home);},"The "+std::to_string(next)+" market is open.");
            v.decision=0;
            if (!retire) f.landing();
        },VK_RETURN,Style::accept);
    s.action("keep-reviewing",{51,687,223,43},"CANCEL   ESC",[&v=s.v]{v.decision=0;},VK_ESCAPE);
    s.text(317,709,"Return to the review without making a decision.",12,teal);
}

void goal(Sheet& s,const career::Retrospective& report) {
    constexpr std::array<std::string_view,7> descriptions{
        "Win the constructors’ title while holding more than half the shares.",
        "Win Grands Prix in your own car with an engine built in your workshop.",
        "Bring drivers from a junior team you backed to the GP1 drivers’ title in your car.",
        "Fund investigations, secure safer restarts or help pass crash protection rules.",
        "Keep a controlling stake at consecutive season finales.",
        "Win Grands Prix as a constructor, including wins by your guest cars.",
        "Be the first team in GP1 to develop a new engineering concept."};
    const auto& world=s.c.campaign();
    const auto current=integer(world,"ambition"),target=integer(world["legacy"],"target");
    if (s.v.goal<0 || s.c.retired()) {s.v.goal=current;s.v.target=target;}
    const auto i=s.v.goal,value=report.progress().at(i);
    const bool same=i==current && s.v.target==target;
    s.text(733,186,same?"PRINCIPAL'S AMBITION":"PROPOSED AMBITION",12,teal,Face::mono,304,Align::left,1);
    s.text(1221,186,value>=s.v.target?"ACHIEVED":s.c.retired()?"UNMET":"IN PROGRESS",12,teal,Face::mono,167,Align::right);
    if (s.c.retired()) s.text(733,233,career::ambitions.at(i),20,ink,Face::bold,484);
    else s.cycle("ambition",{733,211,488,44},std::string(career::ambitions.at(i)),s.v.goal,int(descriptions.size()),true,
        [&v=s.v,current,target]{v.target=v.goal==current?target:targetDefaults.at(v.goal);});
    s.b.body({734,269,485,64},descriptions[i],15,ink,Face::body,21);
    s.b.meter({733,350,488,8},double(value)/std::max(1,s.v.target),s.tone(teal),s.tone(line));
    if (s.c.retired()) {
        s.text(733,397,std::to_string(value)+" achieved    /    Target "+std::to_string(s.v.target),15,ink,Face::bold,484);
        return;
    }
    auto step=[&v=s.v](int amount){v.target=std::clamp(v.target+amount,1,999);};
    s.action("target-",{733,381,45,40},"<",[step]{step(-1);},VK_DOWN,s.v.target==1?Style::inactive:Style::soft);
    s.action("target+",{933,381,45,40},">",[step]{step(1);},VK_UP,s.v.target==999?Style::inactive:Style::soft);
    s.text(855,401,std::to_string(value)+"   /   "+std::to_string(s.v.target),14,ink,Face::bold,140,Align::centre);
    auto caption=std::string(career::ambitions.at(i));
    s.action("set-goal",{991,381,230,40},same?"CURRENT GOAL":"SET GOAL    G",[&f=s.f,i,target=s.v.target,caption] {
        const auto note="Principal’s objective   /   "+caption+"   × "+std::to_string(target);
        f.edit([&](Book& book){book.mutate([&](Json& data){
            data["campaign"]["ambition"]=i;data["campaign"]["legacy"]["target"]=target;
            career::detail::note(data,std::to_string(book.year())+"   "+note);
        });},note);
    },'G',same?Style::inactive:Style::accept);
}
}

void historyPage(Sheet& s) {
    if (s.f.page=="archive") oldHistory(s);
    else oldYear(s);
}

void retrospective(Sheet& s) {
    const auto& c=s.c;
    const auto r=review(c);
    const bool gp=c.mode()==Mode::GP1;
    const bool finale=c.complete() && c.year()>=career::lastHistoricalYear;
    s.header(upper(c.teams().front())+"   /   "+(c.retired()?"ARCHIVED":"CAREER REVIEW"),
        std::string(gp?"GP1":"QUICK CAREER")+"   /   1967 – "+std::to_string(c.year()));
    s.lineAt(670,23,1257,ink);
    if (s.v.decision && c.decisionDue()) {confirmDecision(s,r);return;}
    s.text(51,126,finale?"RETROSPECTIVE":"PRINCIPAL'S REPORT",31,ink,Face::title,683);
    s.text(1221,126,std::to_string(r.seasons)+" SEASONS   /   "+std::to_string(r.rounds)+" GRANDS PRIX",13,teal,Face::mono,487,Align::right,1);
    const auto competition=std::to_string(r.wins)+" wins    /    "+std::to_string(r.constructorTitles.size())+" team titles    /    "+
        std::to_string(r.driverTitles.size())+" drivers’ titles";
    const auto first=r.firstWin ? "First win     "+std::to_string(r.firstWin->year)+"   "+readable(r.firstWin->track)+"   /   "+r.firstWin->driver:
        std::to_string(r.poles)+" pole positions    /    "+std::to_string(r.podiums)+" podiums";
    const auto metric=[&](int i,std::string label,const std::string& headline,const std::string& detail) {
        const auto y=178.f+i*105;
        s.lineAt(y,51,696,i?line:ink);
        s.text(51,y+21,digits(i+1)+"   /   "+upper(label),12,teal,Face::mono,644,Align::left,2);
        s.text(51,y+51,headline,18,ink,Face::bold,644);
        s.text(51,y+80,detail,14,dim,Face::body,644);
    };
    metric(0,"Competition",competition,first);
    if (gp) {
        const auto& world=c.campaign();
        const auto& bank=world["treasury"];
        const auto& safety=world["safety"];
        const auto& briefs=world["briefs"]["files"].as_array();
        const auto drawings=std::ranges::count_if(briefs,[](const Json& row){return !row["batch"].is_null();});
        metric(1,"Financial survival",money(r.cash)+" net funds    /    "+bank["founder"].dump()+"% founder ownership",
            money(integer(bank,"arrears")+integer(bank,"debt"))+" owed    /    "+bank["bankruptcies"].dump()+" rescues    /    "+std::to_string(r.bestIndependentRun)+" seasons in control");
        metric(2,"Engineering",std::to_string(r.firsts)+" GP1 firsts    /    "+std::to_string(r.patents)+" designs    /    "+std::to_string(drawings)+" prototypes",
            std::to_string(r.engineWins)+" wins with our engines    /    "+std::to_string(r.winningDesigns)+" race-winning inventions");
        metric(3,"Safety",std::to_string(safety["funded"].size())+" research grants    /    "+std::to_string(r.support)+" safety votes won",
            std::to_string(r.injuries)+" team injuries    /    "+safety["petitions"].dump()+" protests    /    Protection level "+std::to_string(c.rules().safety)+" of 5");
        goal(s,r);
    } else metric(1,"Finances",money(r.cash)+" net funds",money(c.reserved())+" reserved for contracts");
    chart(s,r);
    s.navigate(gp?"paddock-archives":"archive",{51,606,287,46},gp?"EXPLORE ARCHIVES   H":"CAREER HISTORY   H",'H');
    s.navigate("files",{353,606,273,46},"CAREER FILES   F12",VK_F12);
    if (c.retired()) {
        s.action("found",{911,606,310,46},"NEW CAREER",[&f=s.f]{
            f.founder=career::defaultsFor(Mode::Quick);
            f.founder.seed=unsigned(std::chrono::steady_clock::now().time_since_epoch().count())&0x7fffffff;
            f.go("found");
        },'N');
        s.key("retired-archives",VK_RETURN,[&f=s.f]{f.issue("paddock-archives");});
        s.back("garage","GARAGE");
        s.text(317,709,"Your career is archived. Enter opens the records.",12,teal);
    } else {
        if (c.decisionDue()) {
            s.action("retire",{733,606,173,46},"RETIRE   R",[&v=s.v]{v.decision=1;},'R');
            if (c.year()<9999) s.action("future",{918,606,303,46},"ENTER "+std::to_string(c.year()+1)+"   RETURN",[&v=s.v]{v.decision=2;},VK_RETURN,Style::accept);
        } else s.navigate("office",{883,606,338,46},"TEAM OFFICE   ENTER",VK_RETURN,Style::accept);
        s.back("office","OFFICE");
        if (r.pendingCases) s.text(317,709,"Provisional results. Open cases may change the championship.",12,teal);
        else if (gp) s.text(317,709,"← →   Ambition      ↑ ↓   Target      G   Set goal",12,teal);
    }
}
}
