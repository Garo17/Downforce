#include "office_internal.hpp"
#include "factory.hpp"
#include <tuple>

namespace df::office {
namespace {
using namespace detail;

constexpr std::array<std::string_view,3> panelNames{"Nose","Side panels","Tail"};
constexpr std::array<std::string_view,3> bonusNames{"Retainer","Podiums","Wins"};
constexpr std::array<std::string_view,2> buyers{"Palmer Sport","Fjord Club"};
constexpr std::array<TyreSupply,3> tyres{{
    {"shityear","SHITYEAR",0,0,.91,.96,1},
    {"slick_willies","Slick Willies",.024,.004,1.14,1.09,.96},
    {"rubber_johnny","Rubber Johnny",.006,.018,1.02,.82,1.12}
}};

const Json& config(const Json& data) { return world(data)["config"]; }
const Json& country(const Json& data,int n) { return item(config(data)["countries"],n); }
const Json& advertiser(const Json& data,int n) { return item(config(data)["sponsors"],n); }
bool neighbours(const Json& data,int a,int b) { return country(data,a)["bloc"]==country(data,b)["bloc"]; }
bool hasPanel(const Json& data,int panel) {
    return std::ranges::any_of(sponsors(data)["active"].as_array(),[&](const Json& x) { return integer(x,"panel")==panel; });
}

void equityNote(Json& data,std::string text) {
    treasury(data)["equity_log"].push_back(std::to_string(year(data))+"  "+roundTag(rounds(data))+"   "+text);
    note(data,std::move(text));
}

Equity equityAt(const Json& data,int investor,bool sell) {
    require(in(investor,0,2),"Choose a valid investor.");
    const auto& book=treasury(data);
    const auto founder=integer(book,"founder");
    const auto shares=std::min(10,sell ? founder-10 : 100-founder);
    const auto price=12+integer(book,"goodwill")/5+std::min(14,integer(book,"reserve")/80)+investor*2+5*!sell;
    return {shares,(price*shares+9)/10};
}

int acquisitionAt(const Json& data,int rival,bool hostile) {
    require(in(rival,0,1),"Choose a rival constructor.");
    const auto& company=item(treasury(data)["companies"],rival);
    const auto stake=hostile ? 60 : 20;
    if (integer(company,"shares")>=60 || (!hostile && integer(company,"capital")>85)) return 0;
    const auto valuation=45+divFloor(integer(company,"capital"),2)+2*integer(company,"successes");
    return std::max(12,divFloor(valuation*stake,100))+18*hostile;
}

std::vector<factory::Supplier> engineCatalogue(const Json& data) {
    auto result=factory::suppliers(currentRules(data).year,false);
    auto turbo=factory::suppliers(currentRules(data).year,true);
    result.insert(result.end(),turbo.begin(),turbo.end());
    std::erase_if(result,[](const auto& offer) { return offer.works; });
    return result;
}

std::optional<factory::Supplier> signedEngine(const Json& data) {
    const auto& rows=optional(data,"suppliers");
    if (rows.is_null() || rows.at(0).is_null()) return {};
    return factory::supplier(currentRules(data).year,rows.at(0).as_string());
}

std::string sponsorshipIssue(const Json& data,const SponsorOffer& offer) {
    const auto& sponsor=advertiser(data,offer.sponsor);
    const auto& ledger=sponsors(data);
    const auto& name=sponsor["name"].as_string();
    if (rounds(data) || lockActive(data)) return "The advertising book reopens next winter.";
    if (flag(world(data)["motors"],"sponsor_rights") && offer.panel==2) return "Tail reserved by the works engine supplier.";
    if (ledger["reputation"].value(name,0)<=-30) return "The sponsor has suspended talks over missed obligations.";
    for (const auto& deal:array(ledger,"active")) {
        if (integer(deal,"sponsor")==offer.sponsor) return "Contract already signed for this year.";
        if (integer(deal,"panel")==offer.panel) return "Panel already occupied.";
        if ((flag(deal,"exclusive") || offer.exclusive) && advertiser(data,integer(deal,"sponsor"))["trade"]==sponsor["trade"])
            return "Exclusive "+str(sponsor,"trade")+" rights conflict.";
    }
    return {};
}

SponsorOffer sponsorshipAt(const Json& data,int n,int panel,bool exclusive,int bonus,bool alternative) {
    require(in(n,0,count(config(data)["sponsors"])-1) && in(panel,0,2) && in(bonus,0,2),"Invalid sponsor terms.");
    const auto& sponsor=advertiser(data,n);
    const auto base=integer(world(data),"base"), nation=integer(sponsor,"nation");
    const int standing=sponsors(data)["reputation"].value(str(sponsor,"name"),0)+integer(treasury(data),"goodwill")-50;
    constexpr std::array panelPremium{0,9,-2};
    constexpr std::array bonusDiscount{0,5,9};
    SponsorOffer offer;
    offer.sponsor=n;
    offer.panel=panel;
    offer.exclusive=exclusive;
    offer.bonus=bonus;
    offer.alternative=alternative;
    offer.year=year(data);
    offer.retainer=std::max(4,integer(sponsor,"retainer")+7*(nation==base)+2*neighbours(data,nation,base)+divFloor(standing,6)
        +panelPremium.at(static_cast<std::size_t>(panel))+6*exclusive-bonusDiscount.at(static_cast<std::size_t>(bonus)));
    offer.condition=str(sponsor,"condition");
    if (alternative) {
        offer.condition=offer.condition=="appearance" ? "entry" : "appearance";
        offer.retainer=std::max(4,offer.retainer*3/4);
    }
    if (offer.condition=="entry") {
        const auto& tracks=array(season(data)["register"],"calendar");
        const auto at=std::ranges::find_if(tracks,[&](const Json& track) { return integer(config(data)["venues"],track.as_string())==nation; });
        offer.target=at==tracks.end() ? n%seasonRounds : static_cast<int>(at-tracks.begin());
        offer.demand="Start both cars at "+display(tracks.at(static_cast<std::size_t>(offer.target)).as_string());
    } else if (offer.condition=="supplier") {
        const auto engines=engineCatalogue(data);
        require(!engines.empty(),"No power-unit supplier is offering engines this year.");
        offer.target=(nation+offer.year)%static_cast<int>(engines.size());
        offer.demand="Use "+std::string(engines.at(static_cast<std::size_t>(offer.target)).name)+" engines";
    } else if (offer.condition=="driver" || offer.condition=="person") {
        const auto& people=array(market(data),"drivers");
        const auto score=[&](const Json& person) {
            return std::tuple{flag(person,"retired"),nationality(data,integer(person,"id"))!=nation,-integer(person,"podiums"),integer(person,"ask")};
        };
        const auto& choice=*std::ranges::min_element(people,{},score);
        if (offer.condition=="person") {
            offer.target=integer(choice,"id");
            offer.demand="Enter "+str(choice,"name");
        } else {
            offer.target=nationality(data,integer(choice,"id"));
            offer.demand="Enter a driver from "+str(country(data,offer.target),"name");
        }
    } else {
        offer.target=1+exclusive;
        offer.demand=exclusive ? "Attend two appearances" : "Attend one appearance";
    }
    offer.issue=sponsorshipIssue(data,offer);
    return offer;
}

Json sponsorRecord(const SponsorOffer& offer) {
    return Json::object({{"sponsor",offer.sponsor},{"panel",offer.panel},{"exclusive",offer.exclusive},{"bonus",offer.bonus},
        {"condition",offer.condition},{"demand",offer.demand},{"retainer",offer.retainer},{"target",offer.target},{"year",offer.year}});
}

std::array<std::string,3> panelsAt(const Json& data) {
    std::array<std::string,3> result;
    if (flag(world(data)["motors"],"sponsor_rights")) if (const auto engine=signedEngine(data)) result[2]=engine->name;
    for (const auto& deal:array(sponsors(data),"active"))
        result.at(static_cast<std::size_t>(integer(deal,"panel")))=str(advertiser(data,integer(deal,"sponsor")),"name");
    return result;
}

std::size_t tyreCount(const Json& data) {
    RandomStream rng(data["seed"].as_unsigned()^0x426126u);
    const auto debut=integer(rng,1976,1995);
    return year(data)>=debut && rng.below(4)!=0 ? 3 : 2;
}

int kitCost(const Json& data) { return 19-integer(country(data,integer(world(data),"base")),"industry")-5*(integer(data,"origin")==1); }

std::string frameSerial(const Json& frame) {
    const auto y=integer(frame,"year")%100, n=integer(frame,"number");
    return "GP"+std::string(y<10 ? "0" : "")+std::to_string(y)+"-"+(n<10 ? "00" : n<100 ? "0" : "")+std::to_string(n);
}

Json buildFrame(const Json& data,int number) {
    const auto& team=item(data["teams"],0);
    const auto& design=item(data["designs"],0);
    const auto chassis=integer(design,"chassis");
    return Json::object({{"number",number},{"year",year(data)},{"factory",team},{"owner",team},
        {"power",440+8*integer(design,"engine")},{"mass",600-4*chassis},{"grip",1000+6*chassis},
        {"wear",100-7*integer(design,"reliability")},{"paint",item(season(data)["register"]["colours"],0)},
        {"condition",100},{"alias",""},{"changes",Json::array({std::to_string(year(data))+"   Built by "+team.as_string()+" for "+team.as_string()})},
        {"engine",nullptr},{"invention",-1},{"wing",Json::object({{"stage",0},{"front",0},{"rear",0},{"quality",100}})},{"floor",nullptr}});
}

void catalogue(Json& data,Json& frame,int seat) {
    const auto law=currentRules(data);
    const auto engine=signedEngine(data);
    const auto& motors=world(data)["motors"];
    const auto mode=str(motors,"mode");
    const auto development=integer(motors,"development");
    const auto& cfg=config(data)["engines"];
    const auto extra=mode=="In-house" ? 2*integer(country(data,integer(world(data),"base")),"industry")+4*development :
        mode=="Works" ? integer(cfg,"works_hp") : mode=="Lease" ? -3 : 0;
    const auto wear=mode=="In-house" ? std::min(135,integer(cfg,"wear_percent")+6-development) :
        mode=="Works" ? integer(cfg,"wear_percent") : mode=="Lease" ? 94 : 100;
    const auto team=item(data["teams"],0).as_string();
    const auto name=mode=="In-house" ? team+" S"+std::to_string(development+1) : engine ? std::string(engine->name) : team+" standard";
    frame["power"]=roundEven(integer(frame,"power")*(engine ? engine->power : 1.)+extra);
    frame["engine"]=Json::object({{"year",law.year},{"source",0},{"turbo",data["turbo"]},
        {"supplier",engine ? Json(engine->key) : Json()},{"name",name},{"wear",(engine ? engine->wear : 1.)*wear/100.}});
    frame["wing"]=item(data["aero"]["wings"],seat);
    if (present(data,"ground")) frame["floor"]=Json::object({{"year",law.year},{"active",data["ground"]["tunnels"]},
        {"ride",item(data["ground"]["ride"],seat)}});
    const auto& labs=world(data)["innovation"]["labs"];
    if (!labs.empty()) frame["invention"]=item(labs,0).value("fitted",-1);
}

bool sponsorMet(const Json& data,const Json& contract,const career::SessionSpec& session,const career::Classification& result) {
    const auto& condition=contract["condition"].as_string();
    const auto target=integer(contract,"target");
    if (condition=="appearance") return std::ranges::count(sponsors(data)["visits"].as_array(),contract["sponsor"])>=target;
    if (condition=="entry") return session.round==target && started(result,0) && started(result,1);
    if (condition=="supplier") {
        const auto current=signedEngine(data);
        const auto pool=engineCatalogue(data);
        return current && in(target,0,static_cast<int>(pool.size())-1) && current->name==pool.at(static_cast<std::size_t>(target)).name;
    }
    for (std::size_t i=0;i<career::gridSize;++i) {
        const auto& entry=session.grid[i];
        if (entry.team==0 && entry.nominated && started(result,i) &&
            ((condition=="person" && entry.uid==target) || (condition=="driver" && entry.nation==target))) return true;
    }
    return false;
}

} // namespace

int interestRate(const career::Career& book) {
    const auto& data=book.document();
    gp1(data);
    return 9-3*(integer(data,"origin")==0)+3*(integer(treasury(data),"goodwill")<33)+4*integer(treasury(data),"bankruptcies");
}

Freight freight(const career::Career& book,int host) {
    const auto& data=book.document();
    gp1(data);
    require(in(host,0,count(config(data)["countries"])-1),"Choose a valid host country.");
    const auto base=integer(world(data),"base");
    const auto distance=career::Config(config(data)).distance(base,host);
    return {1+distance/4500,(distance+2399)/2400+!neighbours(data,base,host)};
}

void bank(career::Career& book,BankAction action) {
    book.mutate([&](Json& data) {
        gp1(data);
        unlocked(data);
        auto& book=treasury(data);
        const auto debt=integer(book,"debt"), arrears=integer(book,"arrears");
        switch (action) {
        case BankAction::borrow:
            require(debt<120 && integer(book,"years_due")!=1,"Settle the current loan first.");
            add(book,"debt",40);
            book["years_due"]=3;
            credit(data,40,"Bank loan",false);
            break;
        case BankAction::repay: {
            require(debt+arrears>0,"No outstanding payments.");
            const auto amount=std::min(40,debt+arrears);
            require(available(data)>=amount,"Insufficient funds after reserving wages.");
            const auto settlement=std::min(arrears,amount);
            add(book,"arrears",-settlement);
            add(book,"debt",settlement-amount);
            add(data,"funds",-amount);
            if (!integer(book,"debt")) book["years_due"]=0;
            note(data,"Debt repaid   -£"+std::to_string(amount)+"k");
            break;
        }
        case BankAction::withdraw: {
            const auto amount=std::min(40,integer(book,"reserve"));
            require(amount>0,"No capital held in reserve.");
            add(book,"reserve",-amount);
            credit(data,amount,"Capital withdrawn",false);
            break;
        }
        case BankAction::defend:
            require(!flag(book,"protection"),"The voting agreement is already in force.");
            draw(data,12,"Voting agreement");
            book["protection"]=true;
            break;
        default:
            throw std::runtime_error("Invalid bank instruction.");
        }
    });
}

Equity equityQuote(const career::Career& book,int investor,bool sell) { gp1(book.document()); return equityAt(book.document(),investor,sell); }

void trade(career::Career& book,int investor,bool sell) {
    book.mutate([&](Json& data) {
        gp1(data);
        unlocked(data);
        auto& ledger=treasury(data);
        const auto offer=equityAt(data,investor,sell);
        require(in(integer(ledger,"backer"),-1,2) && (integer(ledger,"backer")==-1 || integer(ledger,"backer")==investor),
            "Settle with your current investor first.");
        require(offer.shares>0,sell ? "The founder must retain a stake." : "You already own all shares.");
        const auto name=std::string(funds.at(static_cast<std::size_t>(investor)));
        if (sell) {
            add(ledger,"founder",-offer.shares);
            ledger["backer"]=investor;
            credit(data,offer.price,name+"   "+std::to_string(offer.shares)+"% sold",false);
        } else {
            draw(data,offer.price,name+"   "+std::to_string(offer.shares)+"% repurchased");
            add(ledger,"founder",offer.shares);
            if (integer(ledger,"founder")==100) ledger["backer"]=-1;
        }
        equityNote(data,name+" holds "+std::to_string(100-integer(ledger,"founder"))+"% of "+item(data["teams"],0).as_string()+".");
    });
}

int acquisitionQuote(const career::Career& book,int rival,bool hostile) { gp1(book.document()); return acquisitionAt(book.document(),rival,hostile); }

void acquire(career::Career& book,int rival,bool hostile) {
    book.mutate([&](Json& data) {
        gp1(data);
        unlocked(data);
        require(!flag(market(data),"locked") && integer(treasury(data),"founder")>50,"Only an independent board can bid in winter.");
        const auto price=acquisitionAt(data,rival,hostile);
        require(price>0,"The board will not sell at present.");
        auto& company=item(treasury(data)["companies"],rival);
        const auto name=item(data["teams"],rival+1).as_string();
        const auto founder=item(data["teams"],0).as_string();
        draw(data,price,name+" share purchase");
        goodwill(data,hostile ? -8 : 2);
        company["shares"]=std::min(100,integer(company,"shares")+(hostile ? 60 : 20));
        const auto shares=integer(company,"shares");
        if (shares<60) {
            equityNote(data,founder+" owns "+std::to_string(shares)+"% of "+name+".");
            return;
        }
        company["owner"]=founder;
        add(company,"capital",price/3);
        equityNote(data,name+" merged with "+founder+". The second constructor keeps its licence.");
        auto& car=item(data["designs"],0);
        const auto& rivalCar=item(data["designs"],rival+1);
        for (auto part:{"chassis","engine","reliability"}) if (integer(rivalCar,part)>integer(car,part)) {
            add(car,part,1);
            note(data,"Acquisition   "+name+" tooling improves our "+part+".");
            break;
        }
    });
}

SponsorOffer sponsorQuote(const career::Career& book,int sponsor,int panel,bool exclusive,int bonus,bool alternative) {
    gp1(book.document());
    return sponsorshipAt(book.document(),sponsor,panel,exclusive,bonus,alternative);
}

void signSponsor(career::Career& book,const SponsorOffer& offer) {
    book.mutate([&](Json& data) {
        gp1(data);
        const auto current=sponsorshipAt(data,offer.sponsor,offer.panel,offer.exclusive,offer.bonus,offer.alternative);
        require(current.issue.empty(),current.issue);
        require(current==offer,"The sponsor has revised its offer. Review the current terms.");
        auto& ledger=sponsors(data);
        ledger["active"].push_back(sponsorRecord(offer));
        ledger["contracts"].push_back(sponsorRecord(offer));
        add(ledger,"earnings",offer.retainer);
        credit(data,offer.retainer,str(advertiser(data,offer.sponsor),"name")+"   "+std::string(panelNames.at(static_cast<std::size_t>(offer.panel))));
    });
}

void appearance(career::Career& book,int sponsor) {
    book.mutate([&](Json& data) {
        gp1(data);
        editable(data);
        auto& ledger=sponsors(data);
        require(std::ranges::any_of(array(ledger,"active"),[&](const Json& deal) { return integer(deal,"sponsor")==sponsor; }),
            "Sign a contract before the appearance.");
        require(std::ranges::count(array(ledger,"visits"),Json(sponsor))<2,"Two appearances completed.");
        const auto name=str(advertiser(data,sponsor),"name");
        draw(data,2,name+"   Appearance costs");
        ledger["visits"].push_back(sponsor);
        reputation(data,name,3);
        goodwill(data,1);
    });
}

std::array<std::string,3> sponsorPanels(const career::Career& book) { gp1(book.document()); return panelsAt(book.document()); }

std::vector<TyreSupply> tyreSuppliers(const career::Career& book) {
    gp1(book.document());
    return {tyres.begin(),tyres.begin()+static_cast<std::ptrdiff_t>(tyreCount(book.document()))};
}

void signTyres(career::Career& book,std::string_view key) {
    book.mutate([&](Json& data) {
        gp1(data);
        unlocked(data);
        require(!rounds(data),"The tyre contract runs until winter.");
        const auto active=std::span(tyres).first(tyreCount(data));
        const auto pick=std::ranges::find(active,key,&TyreSupply::key);
        require(pick!=active.end(),"This supplier has yet to enter GP1.");
        auto& current=world(data)["rubber"]["supplier"];
        if (current==Json(key)) return;
        current=key;
        note(data,std::string(pick->name)+" will supply both cars for "+std::to_string(year(data))+".");
    });
}

TyreSupply tyreSupply(const career::SessionSpec& session,std::size_t entry) {
    const auto& rows=optional(optional(session.setup,"office"),"tyre_suppliers");
    if (rows.is_null()) return {"","",0,0,1,1,1};
    const auto key=rows.at(entry).as_string();
    const auto found=std::ranges::find(tyres,key,&TyreSupply::key);
    require(found!=tyres.end(),"Invalid fitted tyre supply.");
    return *found;
}

int chassisReplacementCost(const career::Career& book) { gp1(book.document()); return kitCost(book.document()); }

void sellChassis(career::Career& book,int seat,std::string_view buyer) {
    book.mutate([&](Json& data) {
        gp1(data);
        editable(data);
        require(in(seat,0,1) && std::ranges::find(buyers,buyer)!=buyers.end(),"Choose a car and a customer constructor.");
        auto& garage=world(data)["chassis"];
        require(!has(garage["supplied"],Json(buyer)),"A customer already owns this year's car.");
        auto& frames=garage["frames"];
        auto& entry=item(garage["fleet"],seat);
        auto& frame=item(frames,entry.get<int>());
        require(frame["owner"]==item(data["teams"],0),"This chassis belongs to another constructor.");
        const auto price=10+integer(frame,"condition")/7+std::min(8,integer(item(data["designs"],0),"chassis"));
        draw(data,kitCost(data),"Replacement tub 0"+std::to_string(7+seat));
        if (!present(frame,"engine")) catalogue(data,frame,seat);
        frame["owner"]=buyer;
        const auto alias=std::string(1,buyer.front())+"-Special "+std::to_string(integer(frame,"number"));
        frame["alias"]=alias;
        frame["changes"].push_back(std::to_string(year(data))+"   Sold to "+std::string(buyer)+" as "+alias+".");
        credit(data,price,std::string(buyer)+"   "+frameSerial(frame)+" and engine");
        garage["delivered"][buyer]=entry;
        garage["supplied"].push_back(buyer);
        entry=count(frames);
        frames.push_back(buildFrame(data,count(frames)+1));
        add(garage,"deliveries",1);
    });
}

void rebuildChassis(career::Career& book,std::size_t index) {
    book.mutate([&](Json& data) {
        gp1(data);
        editable(data);
        auto& garage=world(data)["chassis"];
        const auto& delivered=garage["delivered"].as_object();
        require(garage["fleet"].at(0)==Json(index) || garage["fleet"].at(1)==Json(index) ||
            std::ranges::any_of(delivered,[&](const auto& entry) { return entry.second==Json(index); }),"That chassis is in storage.");
        auto& frame=garage["frames"].at(index);
        const auto condition=integer(frame,"condition");
        require(condition<100,"This chassis is already in full working order.");
        draw(data,4+(100-condition)/10,"Rebuild   "+frameSerial(frame));
        frame["condition"]=100;
        frame["changes"].push_back(std::to_string(year(data))+" "+roundTag(rounds(data))+"   Rebuilt by "+
            item(data["teams"],0).as_string()+" for "+str(frame,"owner")+".");
    });
}

namespace detail {

void validateCommercial(const Json& data) {
    if (!isFounded(data)) return;
    const auto& ledger=sponsors(data);
    const auto& bank=treasury(data);
    const auto y=year(data), founder=integer(bank,"founder"), backer=integer(bank,"backer");
    require(in(founder,10,100) && founder%5==0 && in(backer,-1,2) && (founder==100)==(backer==-1),"Invalid board ownership.");
    require(in(integer(bank,"goodwill"),0,100) && in(integer(bank,"years_due"),0,3),"Invalid bank standing.");
    for (auto key:{"debt","arrears","reserve","prize","payroll","expenses","bankruptcies","income"})
        require(integer(bank,key)>=0,"Invalid cash register.");
    flag(bank,"protection");
    for (const auto& firm:array(bank,"companies")) {
        require(label(str(firm,"owner"),20) && in(integer(firm,"base"),0,count(config(data)["countries"])-1) &&
            in(integer(firm,"shares"),0,100) && integer(firm,"capital")>=-5000 && integer(firm,"successes")>=0,"Invalid rival company.");
    }
    const auto sponsorCount=count(config(data)["sponsors"]);
    for (const auto& contract:array(ledger,"contracts")) {
        const auto condition=str(contract,"condition");
        require(in(integer(contract,"sponsor"),0,sponsorCount-1) && in(integer(contract,"panel"),0,2) &&
            in(integer(contract,"bonus"),0,2) && in(integer(contract,"year"),career::firstYear,y) && integer(contract,"retainer")>0 &&
            integer(contract,"target")>=0 && label(str(contract,"demand"),96) &&
            (condition=="entry" || condition=="supplier" || condition=="person" || condition=="driver" || condition=="appearance"),
            "Invalid sponsorship contract.");
        flag(contract,"exclusive");
    }
    std::set<int> panels, active;
    for (const auto& deal:array(ledger,"active"))
        require(has(ledger["contracts"],deal) && integer(deal,"year")==y && panels.insert(integer(deal,"panel")).second &&
            active.insert(integer(deal,"sponsor")).second,"Invalid current sponsorship.");
    for (const auto& id:array(ledger,"visits")) require(active.contains(id.get<int>()) && std::ranges::count(array(ledger,"visits"),id)<=2,
        "Invalid sponsor appearances.");
    for (const auto& id:array(ledger,"fulfilled")) require(active.contains(id.get<int>()) && std::ranges::count(array(ledger,"fulfilled"),id)==1,
        "Invalid sponsorship fulfilment.");
    for (const auto& [name,reputation]:ledger["reputation"].as_object())
        require(in(reputation.get<int>(),-40,40) && std::ranges::any_of(array(config(data),"sponsors"),[&](const Json& s) { return s["name"]==Json(name); }),
            "Invalid sponsor relationship.");
    require(integer(ledger,"earnings")>=0,"Invalid sponsorship earnings.");
    const auto key=str(world(data)["rubber"],"supplier");
    const auto activeTyres=std::span(tyres).first(tyreCount(data));
    require(std::ranges::find(activeTyres,key,&TyreSupply::key)!=activeTyres.end(),"Invalid championship tyre supplier.");
}

void winterCommercial(Json& data) {
    if (year(data)==career::firstYear) return;
    auto& ledger=sponsors(data);
    for (auto key:{"active","visits","fulfilled"}) ledger[key]=Json::array();
}

void prepareCommercial(const Json& data,career::SessionSpec& session) {
    auto& setup=session.setup["office"];
    setup["gp1"]=true;
    setup["sponsor_panels"]=toArray(panelsAt(data));
    const auto availableTyres=std::span(tyres).first(tyreCount(data));
    const std::array<std::string_view,3> standard{world(data)["rubber"]["supplier"].as_string(),tyres[1].key,
        availableTyres.size()==3 ? tyres[2].key : tyres[0].key};
    auto fitted=Json::array();
    for (const auto& car:session.grid) fitted.push_back(car.team<3 ? standard.at(static_cast<std::size_t>(car.team)) :
        availableTyres[static_cast<std::size_t>(car.team-3)%availableTyres.size()].key);
    setup["tyre_suppliers"]=std::move(fitted);
}

void classifyCommercial(Json& data,const career::SessionSpec& session,const career::Classification& result) {
    if (session.entry.value("kind","")=="Guest") {
        if (!world(data)["chassis"]["delivered"].contains("Works 0")) draw(data,kitCost(data),"Third works car",true);
        draw(data,4,"Number 12   Licence and entry fee",true);
    }
    auto& ledger=sponsors(data);
    for (const auto& deal:array(ledger,"active")) {
        const auto name=str(advertiser(data,integer(deal,"sponsor")),"name");
        if (!has(ledger["fulfilled"],deal["sponsor"]) && sponsorMet(data,deal,session,result)) ledger["fulfilled"].push_back(deal["sponsor"]);
        const auto bonus=integer(deal,"bonus");
        for (std::size_t i=0;i<career::gridSize;++i) if (session.grid[i].team==0 && session.grid[i].nominated && result.finish[i]) {
            const auto position=rank(result,static_cast<int>(i));
            const auto payment=bonus==1 && position<=2 ? 1 : bonus==2 && position==0 ? 4 : 0;
            add(ledger,"earnings",payment);
            credit(data,payment,name+"   "+std::string(bonusNames.at(static_cast<std::size_t>(bonus))));
        }
        if (rounds(data)==seasonRounds) {
            if (has(ledger["fulfilled"],deal["sponsor"])) {
                reputation(data,name,6);
                goodwill(data,2);
            } else {
                reputation(data,name,-18);
                draw(data,(integer(deal,"retainer")*2+2)/3,name+" breach   "+str(deal,"demand"),true);
                goodwill(data,-4);
            }
        }
    }
    if (rounds(data)==seasonRounds) for (const auto& [name,value]:ledger["reputation"].as_object())
        if (value.get<int>()<-5 && std::ranges::none_of(array(ledger,"active"),[&](const Json& deal) {
            return advertiser(data,integer(deal,"sponsor"))["name"]==Json(name);
        })) reputation(data,name,5);
}

} // namespace detail
} // namespace df::office
