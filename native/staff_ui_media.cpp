#include "staff_ui_internal.hpp"
#include "career_internal.hpp"

namespace df::ui::personnel {
namespace {

using career::detail::count;
using career::detail::integer;
using career::detail::item;
using career::detail::str;
constexpr std::array mediaPages{"staff-press","staff-interviews","staff-press-archive"};
constexpr std::array constructorPages{"paddock","paddock-entries","staff-academy","staff-junior-results","staff-tyres"};
constexpr std::array<std::string_view,4> sources{"Club stewards","Mechanics' benches","Sponsor hospitality","Pit lane marshals"};
constexpr std::array<std::string_view,4> descriptions{"Checks the paperwork and asks for evidence.","Looks for the human story inside the works.",
    "Writes about money and prefers an on-record answer.","Follows the drivers and trusts a clear account."};

template <std::size_t N>
void tabKeys(Sheet& ui,const std::array<const char*,N>& options) {
    const int tab=int(std::ranges::find(options,ui.f.page)-options.begin());
    ui.hotkey("desk-prev-tab",VK_UP,[&f=ui.f,options,tab]{f.go(options[wrap(tab-1,int(N))]);});
    ui.hotkey("desk-next-tab",VK_DOWN,[&f=ui.f,options,tab]{f.go(options[wrap(tab+1,int(N))]);});
}

void mediaTabs(Sheet& ui,std::string_view title,std::string_view reference={}) {
    ui.literature("Media",title,reference,{{mediaPages[0],"Newsroom"},{mediaPages[1],"Interviews"},
        {mediaPages[2],"Press archive"}},"paddock");
    tabKeys(ui,mediaPages);
}

void constructorTabs(Sheet& ui,std::string_view title,std::string_view reference={}) {
    if (ui.c.retired()) ui.literature("Constructor",title,reference,{{constructorPages[3],"Junior results"}},"paddock");
    else {
        ui.literature("Constructor",title,reference,{{constructorPages[0],"Home & freight"},{constructorPages[1],"Race entries"},
            {constructorPages[2],"Junior team"},{constructorPages[3],"Junior results"},{constructorPages[4],"Tyre suppliers"}},"paddock");
        tabKeys(ui,constructorPages);
    }
}

std::string signedNumber(int n) {return (n>=0?"+":"")+std::to_string(n);}

const Json& country(const Book& c,int which) {return item(c.campaign()["config"]["countries"],which);}

float editionText(Sheet& ui,const Json& page,Box box,int size=17) {
    std::string prose;
    for (const auto& text:page["body"].as_array()) {
        if (!prose.empty()) prose+="\n";
        prose+=text.as_string();
    }
    return ui.b.body(box,prose,size,ink,Face::body,23);
}

void newsroom(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto& press=c.campaign()["press"];
    mediaTabs(ui,"Newsroom",std::to_string(c.year())+"   /   GP1 ACCREDITATION");
    std::vector<const Json*> reporters;
    for (const auto& person:press["reporters"].as_array()) if (integer(person,"since")<=c.year() && c.year()<integer(person,"until"))
        reporters.push_back(&person);
    if (reporters.empty()) {
        ui.text(317,268,"Press credentials are issued when the GP1 entry book opens.",20,ink,Face::bold,892);
        return;
    }
    s.pressReporter=wrap(s.pressReporter,int(reporters.size()));
    const auto& reporter=*reporters[s.pressReporter];
    const auto& nation=country(c,integer(reporter,"country"));
    const auto source=integer(reporter,"source");
    constexpr std::array mastheads{"Motor Gazette","Motoring Wire","Grand Prix Desk"};
    const auto outlet=str(nation,"capital")+" "+mastheads[(c.year()>=1978)+(c.year()>=1990)];
    ui.cycle("press-reporter",{317,244,409,40},str(reporter,"name"),s.pressReporter,int(reporters.size()),true);
    ui.title(317,314,outlet,23,ink,408);
    ui.field(317,359,409,"Allegiance",str(nation,"name"));
    ui.field(317,399,409,"Main contacts",sources.at(source));
    ui.field(317,439,409,"Reputation",reporter["reputation"].dump()+" / 100");
    ui.field(317,479,409,"Team access",signedNumber(integer(reporter,"relationship")));
    ui.field(317,519,409,"Verification record",reporter["verified"].dump()+" upheld · "+reporter["errors"].dump()+" corrected");
    ui.text(317,565,descriptions.at(source),17,ink,Face::body,409);
    ui.text(317,605,"On the beat since "+reporter["since"].dump(),16,dim,Face::mono,409);
    b.rect({748,243,1,394},line);
    const auto& editions=press["archive"].as_array();
    if (!editions.empty()) {
        const auto& page=editions.back();
        ui.text(772,264,upper(str(page,"kind")),15,teal,Face::mono,449,Align::left,1);
        ui.title(772,302,str(page,"headline"),29,ink,449);
        ui.text(772,338,str(page,"outlet")+"   ·   "+str(page,"author"),16,dim,Face::body,449);
        const float y=editionText(ui,page,{772,367,448,151},16);
        b.body({772,y+7,449,std::max(0.f,542-y)},str(page,"impact"),16,teal,Face::body,20);
    }
    ui.metric({772,553,211,82},"Crew morale",signedNumber(integer(press,"morale")));
    ui.metric({998,553,223,82},"Team goodwill",c.campaign()["treasury"]["goodwill"].dump()+" / 100");
}

void interviews(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto& press=c.campaign()["press"];
    const auto& pending=press["interview"];
    const auto& editions=press["archive"].as_array();
    mediaTabs(ui,"Interviews","POST-RACE PRESS");
    if (pending.is_null()) {
        ui.text(317,263,"No interview is awaiting an answer.",22,ink,Face::bold,898);
        ui.text(317,308,"Interview requests follow rounds 1, 4, 7 and 10.",18,ink,Face::body,898);
        const auto latest=std::find_if(editions.rbegin(),editions.rend(),[](const Json& edition){
            const auto kind=str(edition,"kind");
            return kind=="Interview" || kind=="Confirmation" || kind=="Correction";
        });
        if (latest!=editions.rend()) {
            ui.lineAt(354,317);
            ui.text(317,387,(*latest)["year"].dump()+"   /   R"+digits(integer(*latest,"round"))+"   /   "+str(*latest,"outlet"),16,teal);
            ui.title(317,430,str(*latest,"headline"),29,ink,899);
            const float y=editionText(ui,*latest,{317,465,892,121});
            ui.text(317,y+13,str(*latest,"impact"),17,teal,Face::mono,898);
        }
        return;
    }
    const auto& edition=editions.at(integer(pending,"edition"));
    const auto& person=item(press["reporters"],integer(pending,"reporter"));
    ui.text(317,254,str(edition,"author")+"   /   "+str(edition,"outlet"),17,teal,Face::mono,900);
    ui.title(317,302,str(pending,"question"),28,ink,907);
    auto y=editionText(ui,edition,{317,338,900,70});
    const auto sponsor=str(pending,"sponsor");
    if (edition["kind"]==Json("Rumour") && !sponsor.empty()) {
        const auto rep=c.campaign()["sponsors"]["reputation"].value(sponsor,0);
        ui.text(317,std::min(402.f,y+8),sponsor+" is following the story. Current standing "+signedNumber(rep)+".",17,red,Face::body,900);
    }
    if (!str(pending,"reply").empty()) {
        ui.text(317,491,"Answer filed. Verification is due after the next race.",20,ink,Face::bold,900);
        const auto latest=std::find_if(editions.rbegin(),editions.rend(),[](const Json& row){return row["kind"]==Json("Interview");});
        if (latest!=editions.rend()) {
            ui.text(317,537,(*latest)["body"].as_array().back().as_string(),18,ink,Face::body,900);
            ui.text(317,582,str(*latest,"impact"),17,teal,Face::mono,900);
        }
        return;
    }
    constexpr std::array labels{"RELEASE THE RECORDS","BACK THE CREW","DECLINE INTERVIEW"};
    constexpr std::array ids{"press-reply-records","press-reply-crew","press-reply-decline"};
    constexpr std::array notes{"Let the garage log settle the claim.","Praise the crew publicly and keep the log private.",
        "Keep the team out of the interview. The outlet can still file."};
    constexpr std::array replies{office::InterviewReply::records,office::InterviewReply::crew,office::InterviewReply::decline};
    for (int i=0;i<3;++i) {
        const float row=420.f+60.f*i;
        ui.button(ids[i],{317,row,275,42},labels[i],0,[&f,reply=replies[i]]{
            f.edit([reply](Book& book){office::answerPress(book,reply);},"Interview response filed.");
        },locked(c) || c.retired()?Style::inactive:Style::soft);
        ui.text(614,row+21,notes[i],17,ink,Face::body,607);
    }
    ui.text(317,631,locked(c)?"The interview desk is locked while a weekend is in progress.":edition["kind"]==Json("Rumour")?
        "Garage log scheduled for release after the next race.":descriptions.at(integer(person,"source")),16,teal,Face::mono,904);
}

void pressArchive(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    mediaTabs(ui,"Press archive");
    const auto& editions=c.campaign()["press"]["archive"].as_array();
    if (editions.empty()) {
        ui.text(317,269,"No editions have been filed.",22,ink,Face::bold,898);
        return;
    }
    std::vector<int> years;
    for (const auto& edition:editions) {
        const int year=integer(edition,"year");
        if (years.empty() || years.back()!=year) years.push_back(year);
    }
    s.pressYear=wrap(s.pressYear,int(years.size()));
    std::vector<const Json*> issues;
    for (const auto& row:editions) if (row["year"]==Json(years[s.pressYear])) issues.push_back(&row);
    s.pressIssue=wrap(s.pressIssue,int(issues.size()));
    const auto& page=*issues[s.pressIssue];
    ui.cycle("press-year",{317,236,266,40},page["year"].dump(),s.pressYear,int(years.size()),false,[&s]{s.pressIssue=-1;});
    ui.cycle("press-edition",{603,236,618,40},std::to_string(s.pressIssue+1)+" of "+std::to_string(issues.size())+
        "  ·  "+str(page,"kind"),s.pressIssue,int(issues.size()),true);
    const int year=integer(page,"year");
    const bool terminal=year>=1978 && year<1990,workstation=year>=1990;
    const auto fg=terminal?mint:workstation?Colour(0x0b1c35):ink;
    const auto dimText=terminal?card:workstation?Colour(0x2d4355):dim,accent=terminal?brass:workstation?Colour(0x0f407c):teal;
    b.rect({317,297,904,342},terminal?dark:workstation?Colour(0xc6d0d6):card);
    b.border({317,297,904,342},line);
    if (terminal) for (int y=300;y<636;y+=4) ui.lineAt(float(y),320,1218,0x152c2e);
    if (workstation) b.rect({318,298,902,60},accent);
    else ui.lineAt(319,348,1190,fg);
    const auto date=page["year"].dump()+"   /   "+(integer(page,"round")?"ROUND "+digits(integer(page,"round")):"WINTER");
    ui.title(348,344,str(page,"outlet"),30,workstation?card:fg,541);
    ui.text(1190,344,date,17,workstation?card:accent,Face::mono,277,Align::right);
    ui.lineAt(367,348,1190,fg);
    ui.text(348,390,upper(str(page,"kind"))+"   /   "+upper(str(page,"venue")),15,accent,Face::mono,838);
    ui.title(348,425,str(page,"headline"),29,fg,835);
    ui.text(348,461,str(page,"author"),16,dimText,Face::bold,838);
    float y=480;
    for (const auto& row:page["body"].as_array())
        y=b.body({348,y,838,std::max(0.f,588-y)},row.as_string(),16,fg,terminal?Face::mono:Face::body,22)+2;
    if (!str(page,"impact").empty()) {
        ui.lineAt(593,348,1190,fg);
        ui.text(348,614,str(page,"impact"),16,accent,Face::mono,838);
    }
}

void academy(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto& cup=c.campaign()["academy"];
    const auto& club=item(cup["clubs"],s.juniorClub);
    const int year=career::detail::cupYear(cup),patron=integer(cup,"patron");
    const auto& nation=country(c,integer(club,"country"));
    const auto& home=country(c,integer(c.campaign(),"base"));
    constructorTabs(ui,"Junior programme",std::to_string(year)+"   /   "+std::to_string(count(cup["races"])%3)+" OF 3 HEATS");
    ui.cycle("club",{317,240,414,40},str(club,"name"),s.juniorClub,3,true);
    ui.text(1220,260,upper(str(nation,"name")),18,teal,Face::mono,386,Align::right);
    ui.metric({317,300,284,82},"Team balance",money(integer(club,"cash")));
    ui.metric({620,300,284,82},"Principal",str(club,"manager"));
    ui.metric({923,300,298,82},"Engineer",str(club,"engineer"));
    for (int i=0;i<2;++i) {
        const auto& person=item(cup["people"],item(club["members"],i).get<int>());
        const float y=420.f+43.f*i;
        ui.text(317,y,str(person,"name"),19,ink,Face::bold,228);
        ui.text(560,y,str(country(c,integer(person,"country")),"name"),16,ink,Face::mono,143);
        ui.text(713,y,std::to_string(year-integer(person,"born"))+" yr    "+person["starts"].dump()+" starts    "+person["wins"].dump()+
            " wins    "+item(club["contract"],i).dump()+" yr deal",16,ink,Face::mono,503);
        ui.lineAt(y+19,317);
    }
    const int fee=20-integer(nation,"tradition")-(nation["bloc"]==home["bloc"]?3:0);
    ui.text(317,518,"Heats before rounds 2, 6 and 10. Champions can graduate into the GP1 market.",17,ink,Face::body,905);
    ui.text(317,552,"A partnership funds the workshop and its two young drivers. "+money(fee)+" to establish, £9k per year.",17,ink,Face::body,905);
    const bool release=patron==s.juniorClub;
    const bool active=(release || (patron<0 && c.available()>=fee)) && !locked(c) && !c.retired() && year==c.year();
    ui.button("sponsor-junior",{317,591,373,47},release?"END PARTNERSHIP":"SPONSOR CLUB   "+money(fee),VK_RETURN,[&f,team=s.juniorClub,release]{
        f.edit([team](Book& book){book.sponsorJunior(team);},release?"Junior partnership ended.":"Junior partnership signed.");
    },active?release?Style::soft:Style::accept:Style::inactive);
    ui.text(1220,615,patron<0?"No active programme":"Partner    "+str(item(cup["clubs"],patron),"name"),17,teal,Face::mono,493,Align::right);
}

void juniorResults(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto& cup=c.campaign()["academy"];
    const auto& races=cup["races"].as_array();
    if (races.empty()) {
        constructorTabs(ui,"Junior results","ENTRY OPEN");
        ui.text(317,267,"The first junior heat precedes round 2.",20,ink,Face::bold,904);
        ui.text(317,315,"Each junior runs a full car on the Grand Prix circuit.",18,ink,Face::body,904);
        return;
    }
    s.juniorResult=wrap(s.juniorResult,int(races.size()));
    const auto& event=races[s.juniorResult];
    constructorTabs(ui,"Junior results",std::to_string(s.juniorResult+1)+" OF "+std::to_string(races.size())+" HEATS");
    ui.cycle("academy-race",{317,241,518,40},event["year"].dump()+"    /    "+readable(str(event,"track")),s.juniorResult,int(races.size()),true);
    ui.button("cup-entries",{944,241,276,40},s.entryPapers?"E   CLASSIFICATION":"E   ENTRY PAPERS",'E',[&s]{s.entryPapers=!s.entryPapers;});
    if (s.entryPapers) {
        const auto& entry=item(cup["grids"],s.juniorResult/3);
        ui.text(317,310,"OPENING ACCOUNTS     /     PERSONNEL AND DRIVER CONTRACTS",15,teal,Face::mono,900,Align::left,1);
        for (int i=0;i<3;++i) {
            const float x=317.f+306.f*i;
            const auto& club=item(entry,i);
            ui.lineAt(331,x,x+287,ink);
            ui.title(x,359,str(club,"name"),25,ink,276);
            ui.text(x,389,str(club,"partner")+"   /   "+str(country(c,integer(club,"country")),"name"),16,teal,Face::mono,276);
            ui.field(x,433,282,"Balance",money(integer(club,"cash")));
            ui.field(x,466,282,"Principal",str(club,"manager"));
            ui.field(x,499,282,"Engineer",str(club,"engineer"));
            for (int j=0;j<2;++j) {
                const auto& person=item(cup["people"],item(club["members"],j).get<int>());
                ui.field(x,551.f+36.f*j,282,str(person,"name"),item(club["contract"],j).dump()+" yr");
            }
        }
        ui.text(317,633,"Terms and cash at the first heat of the season. Balances are before race income.",16,ink,Face::body,904);
        return;
    }
    constexpr std::array<std::pair<float,std::string_view>,5> labels{{{317.f,"POS"},{385.f,"DRIVER"},{668.f,"TEAM"},{940.f,"TIME"},{1140.f,"POINTS"}}};
    for (auto [x,label]:labels) ui.text(x,310,label,15,dim,Face::mono,219,Align::left,1);
    for (int i=0;i<6;++i) {
        const int car=item(event["order"],i).get<int>();
        const auto& time=item(event["times"],car);
        const float y=348.f+40.f*i;
        ui.title(317,y,digits(i+1),20,ink,52);
        ui.text(385,y,item(event["names"],car).as_string(),19,ink,Face::bold,255);
        ui.text(668,y,item(event["teams"],car/2).as_string(),16,ink,Face::body,245);
        ui.text(940,y,time.is_number()?fixed(time.as_number(),3)+" s":"Retired",16,ink,Face::mono,173);
        ui.text(1181,y,item(event["scores"],car).dump(),16,ink,Face::mono,81,Align::centre);
        ui.lineAt(y+19,317,1220);
    }
    const auto& champions=event["titles"].as_array();
    std::string titles;
    for (const auto& name:champions) titles+=(titles.empty()?"CHAMPIONS     ":"    /    ")+name.as_string();
    ui.text(317,618,titles.empty()?event["contacts"].dump()+" contacts recorded by the stewards.   /   "+
        event["clocks"].dump()+" physics steps":titles,titles.empty()?18:20,titles.empty()?ink:teal,Face::bold,903);
}

void tyres(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto available=office::tyreSuppliers(c);
    const auto current=str(c.campaign()["rubber"],"supplier");
    constructorTabs(ui,"Tyre suppliers","GP1   /   "+std::to_string(c.year())+" CONTRACTS");
    const auto teams=c.teams();
    ui.text(317,250,teams[1]+" on "+std::string(available[1].name)+"    /    "+teams[2]+" on "+
        std::string(available.size()==3?available[2].name:available[0].name),18,ink,Face::body,904);
    const bool change=!locked(c) && !c.retired() && !c.rounds();
    constexpr std::array details{"Long life, predictable balance.","Fast in the dry, wears sooner.","Improved wet grip and drainage."};
    for (int i=0;i<int(available.size());++i) {
        const float x=317.f+306.f*i;
        const auto& offer=available[i];
        const bool signedContract=offer.key==current;
        ui.metric({x,277,291,82},signedContract?"Contracted":"Supplier",offer.name);
        ui.field(x,386,291,"Dry grip",(offer.dryGrip>=0?"+":"")+fixed(offer.dryGrip,3));
        ui.field(x,420,291,"Dry wear",rating(offer.dryWear)+" of standard");
        ui.field(x,454,291,"Wet grip",(offer.wetGrip>=0?"+":"")+fixed(offer.wetGrip,3));
        ui.field(x,488,291,"Wet wear",rating(offer.wetWear)+" of standard");
        ui.text(x,527,details.at(i),16,ink,Face::body,291);
        if (i==2) ui.text(x,553,"For when it gets wet.",15,teal,Face::body,291);
        if (signedContract) {
            b.rect({x,576,291,40},teal);
            ui.text(x+145.5f,596,"SIGNED",15,card,Face::mono,277,Align::centre);
        } else ui.button("tyre-sign-"+std::string(offer.key),{x,576,291,40},"SIGN FOR BOTH CARS",
            available.size()==2?VK_RETURN:0,[&f,key=offer.key]{
                f.edit([key](Book& book){office::signTyres(book,key);},"Tyre contract signed.");
            },change?Style::soft:Style::inactive);
    }
    ui.text(317,641,change?"Both cars keep the same supplier from the opening weekend until winter.":
        "Contracts reopen in winter.",16,teal,Face::body,904);
}

} // namespace

void mediaPage(Sheet& ui) {
    if (ui.f.page=="staff-press") newsroom(ui);
    else if (ui.f.page=="staff-interviews") interviews(ui);
    else pressArchive(ui);
}

void constructorPage(Sheet& ui) {
    if (ui.f.page=="staff-academy") academy(ui);
    else if (ui.f.page=="staff-junior-results") juniorResults(ui);
    else tyres(ui);
}

} // namespace df::ui::personnel
