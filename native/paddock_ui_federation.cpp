#include "gl.hpp"
#include "paddock_ui_internal.hpp"
#include "federation.hpp"
#include "office_internal.hpp"
#include <algorithm>
#include <set>

namespace df::ui::paddock {
namespace {
namespace ubv=df::federation;
using career::detail::has;

std::string motionName(const Json& motion) {
    const auto device=str(motion,"device");
    return device.empty()?str(motion,"rule"):"Outlaw "+device;
}
void clubs(Sheet& s) {
    const auto& world=s.c.campaign();
    const auto& congress=world["federation"];
    const auto& nations=world["config"]["countries"];
    const auto& register_=congress["clubs"];
    s.title("National clubs","UBV   /   MOTORING FEDERATION");
    if (register_.empty()) {s.text(317,310,"The motoring federation has yet to convene.",18);return;}
    const auto& club=item(register_,s.selection("delegate",count(register_)));
    const auto index=integer(club,"nation");
    const auto& nation=item(nations,index);
    s.cycle("delegate",{317,240,520,40},str(club,"name"),count(register_),true);
    s.text(1220,259,upper(str(nation,"bloc"))+" BLOC",13,teal,Face::mono,337,Align::right);
    s.row(317,328,457,"Delegate",str(club,"delegate"));
    s.row(317,371,457,"Elected",club["since"].dump());
    s.row(317,414,457,"Our meetings",club["meetings"].dump());
    s.row(317,457,457,"Alliance",has(congress["allies"],index)?"Member":"Neutral");
    s.b.rect({804,303,414,176},dark);
    const auto& allies=congress["allies"];
    const auto total=count(allies);
    const int pages=(total+7)/8;
    const auto p=s.selection("allies",pages);
    if (pages>1) s.cycle("allies",{825,312,371,35},"ALLIED CLUBS   "+std::to_string(p+1)+" / "+std::to_string(pages),pages);
    else s.text(825,326,"ALLIED CLUBS",12,card,Face::mono,371,Align::left,1);
    for (int i=0;i<std::min(8,total-8*p);++i)
        s.text(826.f+(i/4)*186,362.f+(i%4)*30,str(item(nations,item(allies,p*8+i).get<int>()),"name"),14,card,Face::bold,172);
    s.text(317,523,"Allied clubs support your host proposals and open talks with registered teams.",15,ink,Face::body,902);
    s.text(317,556,"Each registered entrant has one ballot, including customer teams and privateers.",15,ink,Face::body,902);
    const bool allowed=!locked(s.c) && s.c.available()>=4 && !has(congress["campaigns"],club["name"]);
    s.action("meet",{317,592,466,49},"INVITE DELEGATION   £4k",[&f=s.f,index] {
        std::string note;
        f.edit([&](Book& book){note=ubv::persuade(book,index);});
        f.notify(std::move(note));
    },VK_RETURN,allowed?Style::soft:Style::inactive);
    s.text(1218,615,std::to_string(total)+" allies / "+std::to_string(count(register_))+" clubs",14,teal,Face::mono,422,Align::right);
}

void motions(Sheet& s) {
    const auto y=s.c.year();
    const auto& d=s.c.document();
    const auto& congress=s.c.campaign()["federation"];
    const auto& teams=s.c.season()["register"]["teams"];
    const auto ready=ubv::activeMotions(s.c);
    const bool frozen=locked(s.c);
    s.title("Congress   /   "+std::to_string(y+1),"SIMPLE MAJORITY   /   TIES FAIL");
    if (!ready.empty()) {
        const auto id=ready[s.selection("ballot",int(ready.size()))];
        const auto& motion=congress["motions"].at(id);
        const auto& author=item(congress["clubs"],integer(motion,"club"));
        const auto voices=ubv::votes(d,motion);
        const auto position=integer(motion,"vote");
        const bool closed=!motion["voices"].empty();
        s.cycle("ballot",{317,241,455,40},motionName(motion),int(ready.size()),true);
        s.text(1219,261,str(author,"name"),13,teal,Face::mono,429,Align::right);
        s.text(317,311,str(motion,"cause"),15,ink,Face::bold,901);
        const auto forecast=std::to_string(std::ranges::count(voices,1))+" for    "+
            std::to_string(std::ranges::count(voices,-1))+" against    "+std::to_string(std::ranges::count(voices,0))+" abstain";
        const auto status=closed?(motion["carried"].as_bool()?"Carried    ":"Defeated    "):"Forecast    ";
        s.text(317,350,status+forecast,13,teal,Face::mono,901);
        constexpr std::array labels{"AGAINST","ABSTAIN","FOR"};
        for (int i=0;i<3;++i) {
            const auto style=frozen || closed || !motion["canvassed"].empty()?Style::inactive:i-1==position?Style::selected:Style::soft;
            s.action("vote-"+std::to_string(i),{317.f+165*i,379,155,39},labels.at(i),[&f=s.f,id,i] {
                std::string note;
                f.edit([&](Book& book){note=ubv::cast(book,id,i-1);});
                f.notify(std::move(note));
            },0,style);
        }
        s.text(1218,398,closed?"Voting closed.":"Voting closes at year end.",14,ink,Face::body,423,Align::right);
        const int voters=count(teams)-1;
        if (voters>0) {
            const int i=1+s.selection("lobby",voters);
            const auto& team=item(teams,i);
            const int cost=ubv::lobbyCost(d,i);
            const bool invited=has(motion["canvassed"],team);
            s.cycle("lobby",{317,443,423,42},team.as_string(),voters);
            s.action("seek",{757,443,461,42},invited?"TALKS HELD":"SEEK SUPPORT   "+money(cost),[&f=s.f,id,i] {
                std::string note;
                f.edit([&](Book& book){note=ubv::lobby(book,id,i);});
                f.notify(std::move(note));
            },0,!frozen && !closed && position && !invited && s.c.available()>=cost?Style::soft:Style::inactive);
        }
    } else s.text(317,323,"No motion is on the order paper.",18,ink,Face::bold,901);
    s.lineAt(504);
    const auto choices=ubv::availableMeasures(d);
    if (!choices.empty()) {
        const auto plan=choices[s.selection("measure",int(choices.size()))];
        const bool tabled=std::ranges::any_of(ready,[&](auto id){return congress["motions"].at(id)["rule"].as_string()==plan;});
        s.cycle("measure",{317,526,423,42},std::string(plan),int(choices.size()));
        s.action("propose",{757,526,461,42},tabled?"ALREADY ON THE ORDER PAPER":"NEW MOTION   £3k",[&f=s.f,&v=s.v,plan] {
            std::size_t filed=0;
            f.edit([&](Book& book){filed=ubv::propose(book,plan);},"Motion submitted. Cast your vote before year end.");
            const auto motions=ubv::activeMotions(*f.book);
            v.choices["ballot"]=int(std::ranges::find(motions,filed)-motions.begin());
        },0,!frozen && !tabled && s.c.available()>=3?Style::soft:Style::inactive);
    }
    const auto rules=s.c.rules();
    s.text(317,600,std::string(rules.refuelling?"Fuel stops allowed":"Fuel stops banned")+"    /    "+
          std::to_string(rules.testingLimit)+" tests    /    "+fixed(1.5*rules.powerLimit)+"% power reduction",13,teal,Face::mono,901);
    const auto& log=congress["log"].as_array();
    if (!log.empty()) s.text(317,638,log.back().as_string(),12,dim,Face::mono,903);
}

void protest(Sheet& s) {
    s.title("Technical protest","DEPOSIT    £4k");
    if (s.c.winter()) {
        s.text(317,302,"The technical inspector accepts protests once the grid is registered.",16,ink,Face::body,901);
        return;
    }
    const auto& book=s.c.season();
    const auto& reg=book["register"];
    const auto& caseList=s.c.campaign()["tribunal"]["cases"];
    const bool previous=s.c.complete() || (s.c.rounds()>0 && s.selection("protest-context",2)==1);
    const auto n=s.c.rounds()+!previous;
    for (int i=0;i<2;++i) s.action("context-"+std::to_string(i),{317.f+225*i,245,215,42},i?"LAST RESULT":"NEXT RACE",
        [&v=s.v,i]{v.choices["protest-context"]=i;v.choices["accused"]=0;},0,
        !s.c.rounds() || s.c.complete()?Style::inactive:previous==bool(i)?Style::selected:Style::soft);
    const auto& row=previous?item(book["records"],n-1)["entry"]:reg["filed"];
    std::set<int> unique;
    for (const auto& owner:row["owners"].as_array()) if (owner.get<int>()!=0) unique.insert(owner.get<int>());
    const std::vector suspects(unique.begin(),unique.end());
    const int team=suspects.at(s.selection("accused",int(suspects.size())));
    const auto ground=ubv::grounds[s.selection("suspect",int(ubv::grounds.size()))];
    s.text(1220,265,"R"+digits(n)+"    "+readable(s.c.calendar().at(n-1)),15,teal,Face::mono,420,Align::right);
    s.cycle("accused",{317,327,444,42},item(reg["teams"],team).as_string(),int(suspects.size()),true);
    s.cycle("suspect",{775,327,445,42},std::string(ground),int(ubv::grounds.size()));
    s.lineAt(397);
    s.text(317,431,"The entrant keeps its place while inspectors check the sealed parts.",15,ink,Face::body,901);
    s.text(317,465,"The result stays provisional until the stewards rule. You can request a second inspection.",15,ink,Face::body,901);
    s.text(317,499,"A successful protest returns your deposit. New wording goes to the clubs for a vote.",15,ink,Face::body,901);
    const auto duplicate=std::ranges::any_of(caseList.as_array(),[&](const Json& row){
        return integer(row,"year")==s.c.year() && integer(row,"round")==n && row["plaintiff"]==reg["teams"][0];
    });
    s.action("lodge",{317,554,443,50},"FILE PROTEST    ENTER",[&f=s.f,&v=s.v,team,ground,previous] {
        std::size_t docket=0;
        f.edit([&](Book& b){docket=ubv::lodge(b,team,ground,previous);},"Technical protest filed.");
        v.choices["docket"]=int(docket);
        f.go("paddock-hearings");
    },VK_RETURN,!locked(s.c) && s.c.available()>=4 && !duplicate?Style::accept:Style::inactive);
    const bool pending=ubv::pending(s.c.document(),s.c.year(),n);
    s.text(1220,579,pending?"PROVISIONAL":"UNCONTESTED",13,pending?red:teal,Face::mono,398,Align::right);
}

void hearings(Sheet& s) {
    const auto& cases=s.c.campaign()["tribunal"]["cases"];
    s.title("Stewards' hearings",std::to_string(count(cases))+" CASES");
    if (cases.empty()) {s.text(317,302,"No protests or technical investigations on file.",18,ink,Face::bold,902);return;}
    const auto i=s.selection("docket",count(cases),-1);
    const auto& docket=item(cases,i);
    const auto y=integer(docket,"year"),n=integer(docket,"round"),stage=integer(docket,"stage");
    const auto team=s.c.teams(y).at(integer(docket,"team"));
    s.cycle("docket",{317,243,520,40},std::to_string(y)+"    /    R"+digits(n)+"    /    "+team,count(cases),true,-1);
    s.text(1219,263,upper(ubv::stages.at(stage)),13,teal,Face::mono,360,Align::right);
    s.row(317,325,432,"Applicant",str(docket,"plaintiff"));
    s.row(780,325,439,"Subject",str(docket,"grounds"));
    const auto value=[&](std::string_view key,std::string fallback){const auto label=str(docket,key);return label.empty()?fallback:label;};
    s.row(317,374,432,"First ruling",value("initial","Pending"));
    s.row(780,374,439,"Appeal",value("appeal","—"));
    s.text(317,430,str(docket,"note"),15,ink,Face::body,902);
    s.text(317,489,value("ruling","Awaiting the stewards"),27,teal,Face::title,902);
    s.text(317,535,"Unresolved cases proceed after each race. Winter closes the appeal period.",14,ink,Face::body,902);
    const bool editable=!locked(s.c) && y==s.c.year();
    const auto perform=[&f=s.f,i](auto operation) {
        std::string note;
        f.edit([&](Book& book){note=operation(book,i);});
        f.notify(std::move(note));
    };
    if (stage==1) s.action("hear",{317,579,448,49},"HOLD HEARING   ENTER",[perform]{perform(ubv::hear);},
                            VK_RETURN,editable?Style::accept:Style::inactive);
    if (stage==2) {
        s.action("appeal",{317,579,448,49},"APPEAL   £7k",[perform]{perform(ubv::appeal);},0,editable && s.c.available()>=7?Style::soft:Style::inactive);
        s.action("accept",{779,579,440,49},"ACCEPT RULING",[perform]{perform(ubv::confirm);},VK_RETURN,editable?Style::soft:Style::inactive);
    }
    if (stage==3) s.text(317,600,(integer(docket,"amount")?money(integer(docket,"amount"))+" fine":"No fine")+
                         "    /    Official championship record updated",14,ink,Face::bold,902);
}

void safety(Sheet& s) {
    const auto& world=s.c.campaign();
    const auto& safetyBook=world["safety"];
    const auto& cases=safetyBook["cases"];
    const auto level=s.c.rules().safety;
    const auto& people=s.c.document()["market"]["drivers"];
    constexpr std::array levels{"Open cockpit","Harness and fire suit","Protected fuel cell","Survival cell","Impact testing","Raised cockpit sides"};
    s.title("Safety commission","ON TRACK   /   DEL   RACE CONTROL");
    s.text(317,261,"Grade "+std::to_string(level)+"    "+levels.at(level),18,teal,Face::bold,507);
    s.action("grant",{845,241,374,42},"FUND ACCIDENT STUDIES   £12k",[&f=s.f] {
        std::string note;
        f.edit([&](Book& book){note=ubv::sponsorSafety(book);});
        f.notify(std::move(note));
    },0,!locked(s.c) && !s.c.complete() && s.c.available()>=12 && !has(safetyBook["funded"],s.c.year())?Style::soft:Style::inactive);
    s.text(317,322,std::to_string(count(cases))+" reports   /   "+safetyBook["minutes"].dump()+" min stopped   /   "+
        safetyBook["boycotts"].dump()+" boycotts   /   "+safetyBook["withdrawn"].dump()+" withdrawals",13,ink,Face::mono,904);
    s.lineAt(349);
    if (!cases.empty()) {
        const auto& row=item(cases,s.selection("injury",count(cases),-1));
        const auto& report=row["report"];
        const auto date=integer(row,"date")-1,driver=integer(row,"driver"),medical=integer(report,"medical");
        s.cycle("injury",{317,375,443,40},std::to_string(career::firstYear+date/12)+" R"+digits(date%12+1)+
            "   "+readable(str(row,"venue")),count(cases),true,-1);
        s.text(1220,395,str(item(people,driver),"name"),21,ink,Face::title,426,Align::right);
        s.text(317,454,readable(str(report,"site"))+"   /   "+fixed(report["speed"].as_number()*3.6,0)+
            " km/h normal impact   /   "+std::string(ubv::medical.at(medical)),15,medical?red:ink,Face::bold,904);
        s.text(317,486,ubv::medicalSummary(s.c.document(),driver),13,teal,Face::mono,901);
    } else {
        s.text(317,403,"No major impacts recorded.",17,ink,Face::bold,904);
        s.text(317,460,"Three research grants or successful safety motions bring protection forward.",15,ink,Face::body,904);
    }
    s.lineAt(518);
    if (s.c.winter() || s.c.complete()) {
        s.text(317,578,"A reserve covers each absent driver once the race entry is open.",15,ink,Face::body,904);
        return;
    }
    const auto& reg=s.c.season()["register"];
    const auto lineup=career::detail::toFixed<int>(reg["filed"]["people"]);
    for (int seat=0;seat<2;++seat) {
        const auto driver=integer(item(s.c.document()["market"]["seats"],seat),"driver");
        const auto y=566.f+53*seat;
        s.text(317,y,digits(7+seat)+"   "+str(item(people,driver),"name"),15,ink,Face::bold,331);
        if (career::detail::medicallyFit(s.c.document(),driver)) {
            s.text(1220,y,ubv::medicalSummary(s.c.document(),driver),13,teal,Face::mono,543,Align::right);
            continue;
        }
        const auto current=item(reg["drivers"],lineup[seat]).get<int>();
        auto choices=eligible(s.c);
        std::erase_if(choices,[&](int id){return id!=current && std::ranges::any_of(lineup,[&](int person){return item(reg["drivers"],person).get<int>()==id;});});
        const auto pos=int(std::ranges::find(choices,current)-choices.begin());
        const auto next=choices.empty()?-1:choices.at(wrap(pos+1,int(choices.size())));
        s.action("reserve-"+std::to_string(seat),{693,y-20,526,41},"COVER   "+str(item(people,current),"name")+"   /   CHANGE",
                 [&f=s.f,seat,next]{f.edit([=](Book& book){ubv::nominateReserve(book,seat,next);},"Relief driver nominated.");},
                 0,!locked(s.c) && next>=0 && next!=current?Style::soft:Style::inactive);
    }
}
}

static void venues(Sheet& s,bool works);

void federationPage(Sheet& s) {
    const auto& page=s.f.page;
    if (page=="paddock-clubs") clubs(s);
    else if (page=="paddock-regulations") motions(s);
    else if (page=="paddock-protests") protest(s);
    else if (page=="paddock-hearings") hearings(s);
    else if (page=="paddock-safety") safety(s);
    else venues(s,page=="paddock-works");
}

static void venues(Sheet& s,bool works) {
    const auto& world=s.c.campaign();
    const auto& bureau=world["venues"];
    const auto& operators=bureau["operators"].as_object();
    s.title(works?"Circuit works":"Hosting rights",std::to_string(s.c.year())+"   /   UBV");
    if (operators.empty()) {s.text(317,270,"The host register opens with the next season.",17,ink,Face::bold);return;}
    const auto at=s.selection("venue-select",int(operators.size()));
    const auto& [stem,venue]=*std::next(operators.begin(),at);
    const auto title=readable(stem);
    const auto& config=world["config"];
    const auto& nation=item(config["countries"],integer(config["venues"],stem));
    const auto balance=integer(venue,"cash"),facilities=integer(venue,"facilities"),mandate=integer(venue,"mandate");
    const auto pledged=str(venue,"pledged");
    const bool frozen=locked(s.c);
    s.cycle("venue-select",{317,241,543,40},title,int(operators.size()),true);
    s.text(1220,261,str(nation,"name")+"   /   "+str(nation,"bloc")+" bloc",14,teal,Face::mono,345,Align::right);
    if (!works) {
        const auto calendar=s.c.calendar();
        const auto pos=std::ranges::find(calendar,stem);
        s.metric({317,307,290,82},"Operating balance",money(balance));
        s.metric({627,307,290,82},"Current calendar",pos==calendar.end()?"Reserve":"Round "+digits(int(pos-calendar.begin())+1));
        s.metric({937,307,283,82},"Bid backing",venue["backing"].dump()+" clubs");
        s.row(317,422,903,"Promoter",str(venue,"name"));
        s.row(317,460,903,"Last terms",money(integer(venue,"fee"))+" sanction fee   /   "+money(integer(venue,"grant"))+" grant");
        s.row(317,498,903,"Accounts to date",money(integer(venue,"revenue"))+" receipts   /   "+money(integer(venue,"expenses"))+" costs");
        s.text(317,548,str(venue,"news"),14,ink,Face::body,901);
        const auto endorsement=str(bureau,"endorsement");
        const bool chosen=endorsement==stem;
        s.action("venue-endorse",{317,589,367,47},chosen?"WITHDRAW ENDORSEMENT":"ENDORSE HOST BID",[&f=s.f,stem,chosen,title] {
            const auto notice=title+(chosen?" hosting endorsement withdrawn.":" hosting endorsement filed for next season.");
            f.edit([&](Book& book) {book.mutate([&](Json& data) {
                data["campaign"]["venues"]["endorsement"]=chosen?"":stem;
                career::detail::note(data,notice);
            });},notice);
        },VK_RETURN,frozen?Style::inactive:chosen?Style::selected:Style::accept);
        s.text(716,613,endorsement.empty()?"Request backing from allied clubs.":"Backing    "+readable(endorsement),13,teal,Face::mono,495);
        return;
    }
    s.metric({317,307,290,82},"Safety facilities",std::to_string(facilities)+" / 3");
    s.metric({627,307,290,82},"Operating balance",money(balance));
    s.metric({937,307,283,82},"Safety penalty",mandate?std::to_string(mandate)+" / 100":"None");
    constexpr std::array projects{"Facilities","Runoff","Chicane"};
    constexpr std::array details{"Medical and recovery facilities","High-grip paved escape apron","Slower straight with its own timing gate"};
    const std::array costs{30+7*facilities,25,55};
    for (int i=0;i<3;++i) {
        const float y=422.f+53*i;
        const std::string project=projects.at(i);
        const int cost=costs.at(i),deposit=cost/3;
        const bool complete=i==0?facilities==3:(integer(venue,"works")&(1<<(i-1)))!=0;
        bool survey=true;
        if (i==2 && !complete && pledged.empty() && !frozen) {
            auto [entry,created]=s.v.surveys.try_emplace(stem,false);
            if (created) try {
                const auto path=career::circuitPath(s.f.root/"circuits",stem,s.f.home);
                entry->second=Circuit::load(path).canBuildChicane();
            } catch (const std::exception&) {entry->second=false;}
            survey=entry->second;
        }
        const bool operatorFunds=balance>=cost-deposit;
        const auto caption=pledged==project?"APPROVED FOR WINTER":complete?"INSTALLED":!survey?"NO SAFE CORRIDOR":
            !operatorFunds?"OPERATOR SHARE UNFUNDED":"CO-FUND    "+money(deposit);
        s.text(317,y,project,15,ink,Face::bold,140);
        s.text(470,y,details.at(i),13,ink,Face::body,392);
        s.action("venue-fund-"+project,{903,y-19,317,39},caption,[&f=s.f,stem,title,project,deposit] {
            const auto notice=project+" co-funded. Construction is due during the winter.";
            f.edit([&](Book& book) {book.mutate([&](Json& data) {
                office::detail::draw(data,deposit,title+" "+project+" contribution");
                auto& row=data["campaign"]["venues"]["operators"][stem];
                row["pledged"]=project;
                row["contribution"]=deposit;
                row["news"]=notice;
            });},notice);
        },0,!frozen && !complete && pledged.empty() && survey && operatorFunds && s.c.available()>=deposit?Style::soft:Style::inactive);
        s.lineAt(y+22);
    }
    s.text(317,603,str(venue,"news"),14,ink,Face::body,903);
    s.text(317,639,"Construction and new contracts take effect with the next calendar.",12,teal,Face::mono,903);
}
}
