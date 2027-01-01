#include "staff_ui_internal.hpp"
#include "career_internal.hpp"
#include "factory.hpp"
#include <numeric>

namespace df::ui::personnel {
namespace {

using career::detail::count;
using career::detail::integer;
using career::detail::item;
using career::detail::optional;
using career::detail::str;
constexpr std::array<std::string_view,3> investors{"Motor Union","National Bank","Club Holdings"};
constexpr std::array<std::string_view,3> panels{"Nose","Side panels","Tail"};
constexpr std::array<std::string_view,3> bonuses{"Retainer","Podiums","Wins"};
constexpr std::array<std::string_view,4> modes{"Buy","Lease","Works","In-house"};
constexpr std::array<std::string_view,2> buyers{"Palmer Sport","Fjord Club"};
constexpr std::array pages{"staff-cash","staff-equity","staff-acquisition","staff-sponsors","staff-power","staff-customers"};
constexpr std::array titles{"Cash book","Shareholders","Acquisitions","Sponsors","Power units","Customer cars"};

void commercialTabs(Sheet& ui,std::string_view title,std::string_view reference) {
    ui.literature("Commercial",title,reference,{{pages[0],titles[0]},{pages[1],titles[1]},{pages[2],titles[2]},
        {pages[3],titles[3]},{pages[4],titles[4]},{pages[5],titles[5]}},"accounts");
    const int tab=int(std::ranges::find(pages,ui.f.page)-pages.begin());
    ui.hotkey("commercial-prev",VK_UP,[&f=ui.f,tab]{f.go(pages[wrap(tab-1,int(pages.size()))]);});
    ui.hotkey("commercial-next",VK_DOWN,[&f=ui.f,tab]{f.go(pages[wrap(tab+1,int(pages.size()))]);});
}

const Json& country(const Book& c,int country) {return item(c.campaign()["config"]["countries"],country);}
const Json& base(const Book& c) {return country(c,integer(c.campaign(),"base"));}
std::string signedNumber(int n) {return (n>=0?"+":"")+std::to_string(n);}
Style enabled(bool available,Style style=Style::soft) {return available?style:Style::inactive;}

Colour paint(const Book& c,int team) {
    const auto& rgb=item(c.season()["register"]["colours"],team);
    return (rgb.at(0).get<Colour>()<<16)|(rgb.at(1).get<Colour>()<<8)|rgb.at(2).get<Colour>();
}

void cashBook(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto& t=c.campaign()["treasury"];
    const int debt=integer(t,"debt"),arrears=integer(t,"arrears"),reserve=integer(t,"reserve");
    commercialTabs(ui,"Cash book","PAYROLL HELD   "+money(c.reserved()));
    ui.metric({317,240,294,82},"Bank balance",money(c.funds()));
    ui.metric({622,240,294,82},"Capital reserve",money(reserve));
    ui.metric({927,240,294,82},"Debt / overdue",money(debt)+" / "+money(arrears));
    const int round=std::min(11,c.rounds());
    const auto venue=c.calendar().at(round);
    const auto freight=office::freight(c,integer(c.campaign()["config"]["venues"],venue));
    ui.field(317,358,901,"R"+digits(round+1)+"   "+readable(venue),"Travel "+money(freight.staff)+"   /   Freight "+money(freight.shipping));
    ui.field(317,397,901,"Bank terms",std::to_string(office::interestRate(c))+"% p.a.   /   "+
        (debt?"due in "+t["years_due"].dump()+" yr":"£120k limit"));
    const bool change=!locked(c) && !c.retired();
    constexpr std::array captions{"BORROW   £40k","REPAY UP TO £40k","DRAW RESERVE"};
    constexpr std::array ids{"bank-borrow","bank-repay","bank-reserve"};
    constexpr std::array actions{office::BankAction::borrow,office::BankAction::repay,office::BankAction::withdraw};
    const std::array room{debt<=80,debt+arrears>0,reserve>0};
    for (int i=0;i<3;++i) ui.button(ids[i],{317.f+305.f*i,432,293,43},captions[i],0,[&f,action=actions[i]]{
        f.edit([action](Book& book){office::bank(book,action);},"Cash book updated.");
    },enabled(change && room[i]));
    const auto& rows=c.document()["journal"].as_array();
    for (int i=0;i<std::min(4,int(rows.size()));++i) {
        ui.text(320,509.f+30.f*i,rows[rows.size()-1-i].as_string(),16,ink,Face::mono,893);
        ui.lineAt(524.f+30.f*i,317,1220);
    }
    ui.text(317,641,"£45k in overdue bills triggers bank rescue. Retained profit above £100k goes into reserves.",
        16,arrears?red:dim,Face::mono,902);
}

void ownership(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto& t=c.campaign()["treasury"];
    const int founder=integer(t,"founder"),backer=integer(t,"backer");
    if (s.investor<0) s.investor=std::max(0,backer);
    const int buyer=s.investor;
    commercialTabs(ui,"Share register","VOTING CONTROL   /   "+(founder>50?std::string("FOUNDER"):upper(investors.at(backer))));
    ui.cycle("backer",{317,242,502,40},std::string(investors.at(buyer)),s.investor,3,true);
    ui.text(1220,262,"GOODWILL   "+t["goodwill"].dump()+" / 100",17,teal,Face::mono,270,Align::right);
    b.rect({317,308,901,69},dark);
    for (int i=0;i<20;++i) b.rect({333.f+43.f*i,326,39,33},i*5<founder?brass:mint);
    ui.text(317,400,"FOUNDER   "+std::to_string(founder)+"%",17);
    ui.text(1219,400,(backer<0?"INVESTORS":upper(investors.at(backer)))+"   "+std::to_string(100-founder)+"%",
        17,teal,Face::mono,412,Align::right);
    const auto sell=office::equityQuote(c,buyer,true),buy=office::equityQuote(c,buyer,false);
    const bool change=!locked(c) && !c.retired();
    const auto trade=[&f,buyer](bool sellShares) {
        f.edit([buyer,sellShares](Book& book){office::trade(book,buyer,sellShares);},"Share register updated.");
    };
    ui.button("sell",{317,431,293,44},"SELL "+std::to_string(sell.shares)+"%   +"+money(sell.price),0,[trade]{trade(true);},
        enabled(change && sell.shares>0 && (backer<0 || backer==buyer)));
    ui.button("purchase",{622,431,293,44},"BUY "+std::to_string(buy.shares)+"%   -"+money(buy.price),0,[trade]{trade(false);},
        enabled(change && buy.shares>0 && backer==buyer && c.available()>=buy.price));
    const bool protect=t["protection"].get<bool>();
    ui.button("defend",{927,431,293,44},protect?"PROTECTED":"VOTE PACT   £12k",0,[&f]{
        f.edit([](Book& book){office::bank(book,office::BankAction::defend);},"Voting pact filed.");
    },enabled(change && !protect && c.available()>=12));
    ui.text(317,507,"Below 75%, a creditor or investor can force a takeover if results or liquidity collapse.",18,ink,Face::body,898);
    ui.text(317,538,"A voting pact lasts until winter. A minority founder loses acquisition rights.",18,ink,Face::body,898);
    const auto& rows=t["equity_log"].as_array();
    for (int i=0;i<std::min(2,int(rows.size()));++i) ui.text(317,588.f+36.f*i,rows[rows.size()-1-i].as_string(),16,teal,Face::mono,892);
}

void acquisitions(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto& t=c.campaign()["treasury"];
    const auto team=c.teams().at(s.rival+1);
    const auto& firm=item(t["companies"],s.rival);
    commercialTabs(ui,"Acquisitions",t["bankruptcies"].dump()+" BANK RESCUES");
    ui.cycle("firm",{317,245,420,40},team,s.rival,2,true);
    ui.text(1220,265,upper(str(country(c,integer(firm,"base")),"name")),17,teal,Face::mono,380,Align::right);
    ui.field(317,329,435,"Controlling owner",str(firm,"owner"));
    ui.field(317,371,435,"Cash",money(integer(firm,"capital")));
    ui.field(317,413,435,"Our holding",firm["shares"].dump()+"%");
    ui.field(317,455,435,"Recent wins",firm["successes"].dump());
    b.rect({782,306,438,184},dark);
    Plate plate{9+2*s.rival,paint(c,s.rival+1)};plate.yaw=0;
    carPlan(b,{1001,400},73,plate);
    ui.text(317,516,"A 60% holding merges the workshops. Each constructor keeps its licence and federation vote.",18,ink,Face::body,902);
    ui.text(317,545,"End-of-year dividends depend on the team's cash. A hostile bid damages goodwill.",18,ink,Face::body,902);
    for (int i=0;i<2;++i) {
        const auto price=office::acquisitionQuote(c,s.rival,i!=0);
        const std::string caption=i?"HOSTILE BID":"20% STAKE";
        ui.button("buy-firm-"+std::to_string(i),{317.f+455.f*i,588,446,50},price?caption+"   "+money(price):"NO OFFER",0,
            [&f,rival=s.rival,hostile=i!=0,team,caption,price]{
                f.confirm(caption+" in "+team+" for "+money(price)+"?","SUBMIT BID",[&f,rival,hostile]{
                    f.edit([rival,hostile](Book& book){office::acquire(book,rival,hostile);},"Acquisition entered in the share register.");
                });
            },enabled(price && c.winter() && !locked(c) && !c.retired() && integer(t,"founder")>50 && c.available()>=price));
    }
}

void sponsors(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto& cfg=c.campaign()["config"];
    const auto& ledger=c.campaign()["sponsors"];
    const auto& active=ledger["active"].as_array();
    const auto& catalogue=cfg["sponsors"];
    const auto& buyer=item(catalogue,s.sponsor);
    const auto brand=str(buyer,"name");
    const auto signedDeal=std::ranges::find_if(active,[&s](const Json& deal){return deal["sponsor"]==Json(s.sponsor);});
    const bool signedContract=signedDeal!=active.end();
    const auto quote=office::sponsorQuote(c,s.sponsor,s.panel,s.exclusive,s.sponsorBonus,s.alternative);
    const auto panel=signedContract?integer(*signedDeal,"panel"):quote.panel;
    const auto pay=signedContract?integer(*signedDeal,"retainer"):quote.retainer;
    const auto bonus=signedContract?integer(*signedDeal,"bonus"):quote.bonus;
    const auto demand=signedContract?str(*signedDeal,"demand"):quote.demand;
    commercialTabs(ui,"Livery rights",std::to_string(active.size())+" OF 3 PANELS LET");
    ui.cycle("brand",{317,240,441,40},brand,s.sponsor,count(catalogue),true);
    ui.text(1220,259,str(country(c,integer(buyer,"nation")),"name")+"   /   "+str(buyer,"trade")+"   /   "+
        signedNumber(ledger["reputation"].value(brand,0)),17,teal,Face::mono,430,Align::right);
    b.rect({317,305,441,186},dark);
    auto signage=office::sponsorPanels(c);
    Plate plate{7,paint(c,0)};plate.yaw=0;plate.sponsors=signage;
    carPlan(b,{541,400},73,plate);
    constexpr std::array<float,3> callouts{667,550,404};
    for (int i=0;i<3;++i) {
        const float x=callouts[i],y=i==1?472.f:328.f;
        b.rule({x,y+(i==1?-13.f:13.f)},{x,i==1?427.f:374.f},i==panel?brass:mint);
        const auto label=signage[i].empty()?i==panel?brand:std::string(panels[i]):signage[i];
        ui.text(x,y,label,14,i==panel?brass:card,Face::mono,145,Align::centre);
        ui.button("let-"+std::to_string(i),{317.f+149.f*i,507,143,36},upper(panels[i]),0,[&s,i]{s.panel=i;},
            enabled(!signedContract,panel==i?Style::selected:Style::soft));
    }
    if (signedContract) {
        ui.field(787,317,431,"Rights",(*signedDeal)["exclusive"].get<bool>()?"Exclusive":"Shared");
        ui.field(787,369,431,"Bonuses",bonuses.at(bonus));
    } else {
        ui.cycle("bonus",{787,305,433,40},std::string(bonuses.at(bonus)),s.sponsorBonus,3);
        ui.button("exclusive",{787,356,433,37},s.exclusive?"EXCLUSIVE TRADE":"SHARED TRADE",0,[&s]{s.exclusive=!s.exclusive;},
            s.exclusive?Style::selected:Style::soft);
        ui.button("alternative",{787,507,433,36},s.alternative?"ORIGINAL TERMS":"REQUEST A DIFFERENT CLAUSE",0,[&s]{s.alternative=!s.alternative;});
    }
    constexpr std::array terms{"No bonuses","£1k per podium","£4k per win"};
    ui.title(785,430,money(pay)+"   /   "+terms.at(bonus),26,ink,429);
    ui.text(787,469,demand,19,teal,Face::bold,432);
    const auto issue=signedContract?std::string():quote.issue;
    ui.text(317,579,issue.empty()?"A missed obligation costs two thirds of the retainer and reputation.":issue,16,
        issue.empty()?dim:red,Face::mono,904);
    if (signedContract) {
        const auto visits=std::ranges::count(ledger["visits"].as_array(),Json(s.sponsor));
        const bool met=std::ranges::find(ledger["fulfilled"].as_array(),Json(s.sponsor))!=ledger["fulfilled"].as_array().end();
        ui.text(787,524,met?"Fulfilled":"Pending   /   "+std::to_string(visits)+" appearances",17,ink,Face::mono,430);
        ui.text(1220,625,"CONTRACT SIGNED",17,teal,Face::mono,332,Align::right,2);
        ui.button("appearance",{317,604,440,43},"ATTEND PRESS DAY   £2k",VK_RETURN,[&f,who=s.sponsor]{
            f.edit([who](Book& book){office::appearance(book,who);},"Sponsor appearance recorded.");
        },enabled(!locked(c) && !c.complete() && !c.retired() && visits<2 && c.available()>=2));
    } else {
        ui.button("accept-ad",{787,604,433,43},"SIGN CONTRACT   ENTER",VK_RETURN,[&f,quote]{
            f.edit([quote](Book& book){office::signSponsor(book,quote);},"Sponsorship signed.");
        },enabled(issue.empty() && !c.retired(),Style::accept));
    }
}

void power(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto& motors=c.campaign()["motors"];
    const auto installed=str(motors,"mode");
    const bool signedContract=installed!="Standard";
    const auto mode=signedContract?installed:std::string(modes.at(s.powerMode));
    const bool rights=signedContract?motors["sponsor_rights"].get<bool>():s.powerRights;
    const auto modelYear=c.rules().year;
    auto offerings=factory::suppliers(modelYear,c.document()["turbo"].get<bool>());
    std::erase_if(offerings,[](const auto& offer){return offer.works;});
    s.powerOffer=wrap(s.powerOffer,int(offerings.size()));
    auto offer=offerings.at(s.powerOffer);
    const auto& supplies=optional(c.document(),"suppliers");
    if (signedContract && supplies.is_array() && supplies.at(0).is_string())
        offer=factory::supplier(modelYear,supplies.at(0).as_string());
    commercialTabs(ui,"Power units",std::to_string(c.year())+"   /   "+upper(installed));
    for (int i=0;i<4;++i) ui.button("engine-mode-"+std::to_string(i),{317.f+228.f*i,240,219,41},upper(modes[i]),0,
        [&s,i]{s.powerMode=i;},mode==modes[i]?Style::selected:enabled(!signedContract));
    const auto dev=integer(motors,"development");
    const bool change=!c.complete() && !c.retired() && !locked(c);
    if (mode=="In-house") {
        const auto industry=integer(base(c),"industry");
        ui.metric({317,312,430,82},"Our engine","Series "+std::to_string(dev+1));
        ui.metric({775,312,445,82},"Design gain","+"+std::to_string(2*industry+4*dev)+" hp");
        ui.text(317,431,"Fund a works engine for the season. Development carries into later years.",19,ink,Face::body,902);
        if (signedContract) {
            ui.button("tune-engine",{317,463,431,44},"DEVELOP   "+money(18+3*dev)+"   /   +4 hp",0,[&f]{
                f.edit([](Book& book){factory::developMotor(book);},"Engine development completed.");
            },enabled(change && dev<8 && c.available()>=18+3*dev));
            const int customer=integer(motors,"customer");
            if (customer<0) for (int i=1;i<3;++i)
                ui.button("client-"+std::to_string(i),{317.f+458.f*(i-1),535,445,43},"SUPPLY   "+upper(c.teams().at(i)),0,[&f,i]{
                    f.edit([i](Book& book){factory::supplyMotor(book,i);},"Customer engine supply signed.");
                },enabled(change && c.rounds()==0));
            else ui.text(317,546,"Exclusive customer    "+c.teams().at(customer),21,ink,Face::bold,902);
            ui.text(317,617,"Customer fee   "+money(integer(c.campaign()["config"]["engines"],"customer_fee")+dev),17);
            return;
        }
    } else {
        if (signedContract) ui.title(317,326,offer.name,28,ink,403);
        else ui.cycle("engine",{317,306,431,40},std::string(offer.name)+"   /   "+std::string(offer.layout),s.powerOffer,int(offerings.size()),true);
        const auto& countries=c.campaign()["config"]["countries"];
        auto key=offer.key;
        if (key.ends_with("-w")) key.resize(key.size()-2);
        const auto nationIndex=std::accumulate(key.begin(),key.end(),0)%count(countries);
        const auto& nation=item(countries,nationIndex);
        ui.text(1219,326,str(nation,"name")+"   /   Industry "+nation["industry"].dump()+"   /   "+
            (nation["bloc"]==base(c)["bloc"]?"Ally":"Import"),17,teal,Face::mono,438,Align::right);
        const auto effective=mode=="Works"&&!signedContract?factory::supplier(modelYear,key+"-w"):offer;
        ui.field(317,383,431,"Specification",std::string(effective.layout)+(effective.turbo?" Turbo":" Atmospheric"));
        ui.field(776,383,443,"Engine supply",fixed(100*effective.power)+"% power   /   "+fixed(100*effective.wear)+"% wear");
        ui.field(317,428,431,"Replacement",money(effective.price));
        ui.field(776,428,443,"Delivery",std::to_string(effective.days)+" days");
        if (mode=="Lease") ui.text(317,491,money(2+offer.fee/20)+" per round. Conservative tune   /   -3 hp, 6% less engine wear.",18,ink,Face::bold,900);
        else if (mode=="Works") {
            ui.button("rights",{317,469,430,43},rights?"SUPPLIER ON TAIL":"NO ADVERTISING RIGHTS",0,[&s]{s.powerRights=!s.powerRights;},
                enabled(!signedContract,rights?Style::selected:Style::soft));
            ui.text(777,490,"Works   +"+c.campaign()["config"]["engines"]["works_hp"].dump()+" hp. Branding saves £12k.",18,ink,Face::body,439);
        } else ui.text(317,491,"You own the power units and pay for replacement engines.",18,ink,Face::body,900);
    }
    if (signedContract) {
        ui.text(317,609,"Signed for both cars. Open F8 in the team office to manage engine stock.",18,teal,Face::bold,895);
        return;
    }
    const int fee=factory::motorPrice(c,mode,offer.key,rights);
    ui.text(317,598,"Up-front fee",18,ink,Face::body,161);
    ui.title(498,598,money(fee),34,teal,201);
    ui.button("sign-motor",{776,571,444,53},"SIGN FOR THE SEASON   ENTER",VK_RETURN,[&f,mode,key=offer.key,rights]{
        f.edit([mode,key,rights](Book& book){factory::commissionMotor(book,mode,key,rights);},"Season engine programme signed.");
    },enabled(change && c.rounds()==0 && c.available()>=fee,Style::accept));
}

std::string serial(const Json& frame) {
    return "GP"+digits(integer(frame,"year")%100)+"-"+digits(integer(frame,"number"),3);
}

void customers(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto& shop=c.campaign()["chassis"];
    const auto& fleet=shop["fleet"];
    const auto& frames=shop["frames"];
    const auto club=std::string(buyers.at(s.buyer));
    commercialTabs(ui,"Customer cars",shop["deliveries"].dump()+" DELIVERED THIS SEASON");
    ui.cycle("buyer",{317,245,436,40},club,s.buyer,int(buyers.size()),true);
    ui.text(1219,265,"CHASSIS   /   ENGINE",16,teal,Face::mono,404,Align::right,1);
    const bool change=!locked(c) && !c.complete() && !c.retired();
    const int kit=office::chassisReplacementCost(c);
    const bool supplied=std::ranges::find(shop["supplied"].as_array(),Json(club))!=shop["supplied"].as_array().end();
    const auto rebuild=[&f](int index){f.edit([index](Book& book){office::rebuildChassis(book,static_cast<std::size_t>(index));},"Chassis rebuilt.");};
    for (int i=0;i<2;++i) {
        const float x=317.f+458.f*i;
        const int index=item(fleet,i).get<int>();
        const auto& frame=item(frames,index);
        const int condition=integer(frame,"condition");
        ui.metric({x,302,445,82},"Works   /   "+digits(7+i),serial(frame)+"    "+std::to_string(condition)+"%");
        ui.button("overhaul-"+std::to_string(i),{x+290,331,143,37},"REBUILD",0,[rebuild,index]{rebuild(index);},
            enabled(change && condition<100));
        const int price=10+condition/7+std::min(8,integer(c.document()["designs"].at(0),"chassis"));
        ui.button("sell-car-"+std::to_string(i),{x,405,445,43},"SELL "+money(price)+"   /   REPLACE "+money(kit),0,[&f,i,club]{
            f.edit([i,club](Book& book){office::sellChassis(book,i,club);},"Customer chassis delivered.");
        },enabled(change && !supplied && c.available()+price>=kit));
    }
    const auto& delivered=optional(shop["delivered"],club);
    if (delivered.is_number()) {
        const int index=delivered.get<int>();
        const auto& frame=item(frames,index);
        ui.text(317,500,serial(frame)+"   /   "+str(frame,"alias")+"   /   "+frame["condition"].dump()+"%",21,ink,Face::bold,898);
        ui.button("rebuild-client",{317,540,299,44},"REBUILD CAR",0,[rebuild,index]{rebuild(index);},enabled(change && integer(frame,"condition")<100));
    } else ui.text(317,494,"You can sell a race chassis and engine package. A replacement is built immediately.",18,ink,Face::body,897);
    const auto& substitutes=c.campaign()["contracts"]["substitutes"];
    const int previous=integer(c.campaign()["invitation"],"driver");
    int guest=-1;
    for (const auto& candidate:c.roster()) if (!candidate.seat && career::detail::medicallyFit(c.document(),candidate.id) &&
        std::ranges::find(substitutes.as_array(),Json(candidate.id))==substitutes.as_array().end()) {
        if (guest<0 || candidate.id==previous) guest=candidate.id;
    }
    ui.button("invite-client",{776,540,444,44},"INVITE FOR NEXT ROUND   ENTER",VK_RETURN,[&f,club,guest]{
        career::Invitation entry;entry.kind=career::EntryKind::Customer;entry.privateer=club;entry.driver=guest;
        f.edit([entry](Book& book){book.fileEntries(entry);},"Number 12 reserved for "+club+".");
    },enabled(change && !c.winter() && guest>=0,Style::accept));
    ui.text(317,627,"An independent entrant can use another manufacturer's car until you supply one.",17,ink,Face::body,898);
}

} // namespace

void commercialPage(Sheet& ui) {
    const auto& page=ui.f.page;
    if (page=="staff-cash") cashBook(ui);
    else if (page=="staff-equity") ownership(ui);
    else if (page=="staff-acquisition") acquisitions(ui);
    else if (page=="staff-sponsors") sponsors(ui);
    else if (page=="staff-power") power(ui);
    else if (page=="staff-customers") customers(ui);
    else if (page=="staff-tyres") constructorPage(ui);
    else mediaPage(ui);
}

} // namespace df::ui::personnel
