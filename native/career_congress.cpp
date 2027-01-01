#include "career_internal.hpp"
#include "federation.hpp"
#include "track_probe.hpp"
#include <numeric>
#include <format>
#include <tuple>

namespace df::career::detail {
namespace {

std::string displayName(std::string stem) {
    std::ranges::replace(stem,'_',' ');
    return stem;
}

std::string roundTag(int n) { return "R"+std::string(n<10 ? "0" : "")+std::to_string(n)+"   "; }

std::string bankOwner(const Json& bank) {
    constexpr std::array names{"Motor Union","National Bank","Club Holdings"};
    const auto index=integer(bank,"backer");
    return index>=0 ? names.at(static_cast<std::size_t>(index)) : "Founder";
}

void cashEntry(Json& data,int amount,std::string reason,bool credit,bool revenue=true) {
    if (!amount) return;
    require(amount>=0,"Invalid treasury charge.");
    auto& bank=data["campaign"]["treasury"];
    if (credit) {
        const auto payment=std::min(integer(bank,"arrears"),amount);
        add(bank,"arrears",-payment);
        add(data,"funds",amount-payment);
        if (revenue) add(bank,"income",amount);
        note(data,reason+"   +£"+std::to_string(amount)+"k"+(payment ? "   £"+std::to_string(payment)+"k to creditors" : ""));
    } else {
        const auto covered=std::clamp(integer(data,"funds")-reserves(data),0,amount);
        add(data,"funds",-covered);
        add(bank,"expenses",amount);
        add(bank,"arrears",amount-covered);
        note(data,reason+"   -£"+std::to_string(covered)+"k"+(covered<amount ? "   £"+std::to_string(amount-covered)+"k overdue" : ""));
    }
}

void goodwill(Json& bank,int direction) { bank["goodwill"]=std::clamp(integer(bank,"goodwill")+direction,0,100); }

void equityNote(Json& data,std::string text) {
    data["campaign"]["treasury"]["equity_log"].push_back(std::to_string(year(data))+"  "+roundTag(count(season(data)["records"]))+text);
    note(data,std::move(text));
}

bool sameBloc(const Config& cfg,int a,int b) {
    return item(cfg.document()["countries"],a)["bloc"]==item(cfg.document()["countries"],b)["bloc"];
}

std::pair<int,int> travel(const Config& cfg,int base,int host) {
    const int km=cfg.distance(base,host);
    return {1+km/4500,(km+2399)/2400+!sameBloc(cfg,base,host)};
}

int constructorPoints(const RaceRecord& race,int team) {
    const auto owners=toFixed<int>(race.entry["owners"]);
    const auto nominated=toFixed<bool>(race.entry["nominated"]);
    int score=0;
    for (std::size_t i=0;i<gridSize;++i) if (owners[i]==team && nominated[i]) score+=race.points(static_cast<int>(i));
    return score;
}

void settleBank(Json& data) {
    auto& world=data["campaign"];
    auto& bank=world["treasury"];
    const auto debt=integer(bank,"debt");
    if (debt) {
        add(bank,"years_due",-1);
        if (integer(bank,"years_due")<=0) {
            cashEntry(data,debt,"Loan matured",false);
            bank["debt"]=0;
        }
    }
    if (integer(bank,"backer")>=0) {
        const auto dividend=(100-integer(bank,"founder"))*std::max(0,integer(data,"funds")-payroll(data))/500;
        cashEntry(data,dividend,bankOwner(bank)+" dividend",false);
    }
    const auto origin=integer(data,"origin");
    if (origin==0) {
        if (integer(bank,"debt")>80 || integer(bank,"arrears")) cashEntry(data,10,"Bank covenant breached",false);
        else if (integer(bank,"founder")==100) goodwill(bank,3);
    }
    if (origin==1 && !integer(world["chassis"],"deliveries")) cashEntry(data,14,"Customer chassis obligation missed",false);
    if (origin==2 && !present(data,"engine_lab") && str(world["motors"],"mode")!="In-house")
        cashEntry(data,12,"Engine royalties",false);
    auto& companies=bank["companies"];
    for (int i=0;i<count(companies);++i) {
        auto& firm=item(companies,i);
        const auto dividend=std::max(0,integer(firm,"capital")-45)*integer(firm,"shares")/250;
        add(firm,"capital",-dividend);
        cashEntry(data,dividend,item(data["teams"],i+1).as_string()+" dividend",true);
    }
    add(bank,"payroll",payroll(data));
}

Json enterprise(std::string owner,int base,int capital) {
    return Json::object({{"owner",std::move(owner)},{"base",base},{"capital",capital},{"shares",0},{"successes",0}});
}

void successor(Json& data,int team) {
    const auto y=year(data);
    RandomStream rng(data["seed"].as_unsigned()^static_cast<unsigned>(y*7267+team));
    constexpr std::array names{"Argent","Marlow","Coburn","Oriel","Lion","Sable","Ibis","Kite","Calder","Linden"};
    std::set<std::string> used;
    for (const auto& name:strings(data["teams"])) used.insert(name);
    for (const auto& season:array(data,"history"))
        for (const auto& name:strings(season["season"]["register"]["teams"])) used.insert(name);
    std::vector<std::string> candidates;
    for (auto brand:names) for (auto suffix:{"GP","Auto","Sport","Works"}) {
        auto name=std::string(brand)+" "+suffix;
        if (!used.contains(name)) candidates.push_back(std::move(name));
    }
    auto name=candidates.empty() ? "Racing "+std::to_string(y)+std::to_string(team)
        : candidates[rng.below(static_cast<unsigned>(candidates.size()))];
    auto& world=data["campaign"];
    std::vector<int> weights;
    int total=0;
    for (const auto& c:array(world["config"],"countries")) {
        total+=integer(c,"industry");
        weights.push_back(total);
    }
    const auto base=static_cast<int>(std::ranges::upper_bound(weights,rng.unit()*total)-weights.begin());
    item(world["treasury"]["companies"],team-1)=enterprise(names[rng.below(static_cast<unsigned>(names.size()))],base,58);
    const auto former=item(data["teams"],team).as_string();
    item(data["teams"],team)=name;
    const auto engine=integer(rng,1,4), chassis=integer(rng,1,4), reliability=integer(rng,1,4);
    item(data["designs"],team)=stockDesign(engine,chassis,reliability);
    equityNote(data,name+" takes over the entry and existing contracts of "+former+".");
}

void venueBook(Json& operatorData,int income,int cost) {
    add(operatorData,"revenue",income);
    add(operatorData,"expenses",cost);
    add(operatorData,"cash",income-cost);
}

Json newVenue(std::string name,int cash,int facilities) {
    return Json::object({{"name",std::move(name)},{"cash",cash},{"facilities",facilities},{"works",0},{"mandate",0},
        {"report_year",0},{"incidents",0},{"revenue",0},{"expenses",0},{"race_year",0},{"contract",0},
        {"fee",0},{"grant",0},{"score",0},{"backing",0},{"pledged",""},{"contribution",0},{"news",""}});
}

struct VenueProject {
    std::string_view name;
    int cost, works, relief;
};

constexpr VenueProject medicalFacilities{"Facilities",30,0,18};
constexpr VenueProject runoff{"Runoff",25,1,34};
constexpr VenueProject chicane{"Chicane",55,2,62};

std::optional<bool> surveyVenue(const std::filesystem::path& path,unsigned installed=0) {
    try {
        const auto course=Course::load(path,path.stem()=="Adelaide_1995",installed ? std::optional(installed) : std::nullopt);
        const auto& circuit=*course.physics->circuit;
        drivers::startingGrid(course.nodes,course.physics.get(),gridSize,circuit.length);
        return installed || circuit.canBuildChicane();
    } catch (const std::runtime_error&) {
        return {};
    } catch (const std::invalid_argument&) {
        return {};
    }
}

void siteWorks(Json& data,Json& venue,const Json& nation,bool incumbent,std::string_view stem,
               const std::filesystem::path& path,std::optional<bool> suitable) {
    const auto facilities=integer(venue,"facilities");
    venueBook(venue,10+3*integer(nation,"industry")+2*integer(nation,"tradition"),16+2*facilities);
    const auto pledged=str(venue,"pledged");
    const auto mandate=integer(venue,"mandate");
    const auto fund=[&](const VenueProject& project,int contribution,bool committed) {
        const auto cost=project.cost+(project.works ? 0 : 7*facilities);
        const auto works=integer(venue,"works");
        if ((project.works ? (works&project.works)!=0 : facilities==3) ||
            integer(venue,"cash")+contribution<cost+(committed ? 0 : 9)) return false;
        if (project.works==chicane.works) {
            // Assetless ledgers retain their former co-funded works behavior.
            if (path.empty() && !committed) return false;
            if (!path.empty()) {
                if (!suitable.has_value()) suitable=surveyVenue(path).value_or(false);
                if (!*suitable) return false;
            }
        }
        venueBook(venue,contribution,cost);
        if (project.works) venue["works"]=works|project.works;
        else add(venue,"facilities",1);
        venue["mandate"]=std::max(0,mandate-project.relief);
        venue["news"]=std::string(project.name)+" certified for the new season.";
        return true;
    };
    if (!pledged.empty()) {
        const auto contribution=integer(venue,"contribution");
        venue["pledged"]="";
        venue["contribution"]=0;
        for (const auto& project:{medicalFacilities,runoff,chicane})
            if (pledged==project.name && fund(project,contribution,true)) return;
        cashEntry(data,contribution,displayName(std::string(stem))+" works deposit refunded",true,false);
        venue["news"]="Co-funded project could not be commissioned.";
    }
    if (mandate) {
        if (mandate>=55 && fund(chicane,0,false)) return;
        if (fund(runoff,0,false) || fund(medicalFacilities,0,false)) return;
    } else if (!incumbent || integer(venue,"cash")>=95) {
        if (fund(medicalFacilities,0,false) || fund(runoff,0,false)) return;
    } else return;
    const auto relief=std::min({mandate,24,std::max(0,integer(venue,"cash")-12)*2});
    if (relief && integer(venue,"works")) {
        venueBook(venue,0,(relief+1)/2);
        add(venue,"mandate",-relief);
        venue["news"]="Barrier and recovery equipment repairs passed inspection.";
    }
}

using federation::tableMotion;
} // namespace

void worldAccountsRound(Json& data,const RaceRecord& result,const Classification& classification) {
    auto& world=data["campaign"];
    auto& bank=world["treasury"];
    const Config cfg(world["config"]);
    const auto n=count(season(data)["records"]);
    const auto host=cfg.host(result.track);
    const auto base=integer(world,"base");
    const auto& nation=item(cfg.document()["countries"],host);
    const auto [people,freight]=travel(cfg,base,host);
    const auto tag=roundTag(n);
    cashEntry(data,people,tag+"Travel to "+str(nation,"name"),false);
    cashEntry(data,freight,tag+"Freight",false);
    const auto damage=classification.archive.value("damage",0.);
    require(damage>=0 && damage<=1000,"Invalid damage assessment.");
    cashEntry(data,roundEven(4*damage)+2*(!classification.finish[0]+!classification.finish[1]),tag+"Repairs and recovery",false);
    const auto placed=constructorPoints(result,0);
    goodwill(bank,placed>=item(result.entry["scale"],1).get<int>() ? 1 : placed==0 ? -1 : 0);
    if (host==base) cashEntry(data,integer(nation,"tradition"),tag+"Home appearances",true);
    if (n%4==0) {
        const auto rate=9-3*(integer(data,"origin")==0)+3*(integer(bank,"goodwill")<33)+4*integer(bank,"bankruptcies");
        cashEntry(data,(integer(bank,"debt")*rate+299)/300,"Loan interest",false);
    }
    const auto owners=toFixed<int>(result.entry["owners"]);
    const auto winner=result.winner();
    for (int i=1;i<3;++i) {
        auto& firm=item(bank["companies"],i-1);
        const auto [staff,shipping]=travel(cfg,integer(firm,"base"),host);
        add(firm,"capital",constructorPoints(result,i)-staff-shipping);
        add(firm,"successes",winner && owners[static_cast<std::size_t>(*winner)]==i ? 1 : 0);
        for (std::size_t car=0;car<gridSize;++car) if (!classification.finish[car] && owners[car]==i) add(firm,"capital",-3);
    }
    if (n==seasonRounds) settleBank(data);
    if (integer(bank,"arrears")>=45) {
        add(bank,"bankruptcies",1);
        bank["backer"]=1;
        bank["founder"]=25;
        for (auto field:{"debt","arrears","years_due","reserve"}) bank[field]=0;
        bank["goodwill"]=20;
        cashEntry(data,30,"Rescue loan converted to equity",true,false);
        equityNote(data,"Bankruptcy. National Bank takes 75% to settle creditors. Your job is retained.");
    }
    const auto founder=integer(bank,"founder");
    if (!flag(bank,"protection") && integer(bank,"backer")>=0 && founder>50 && founder<=70 &&
        (integer(bank,"arrears")>=10 || integer(bank,"goodwill")<30 || integer(bank,"debt")>=100)) {
        bank["founder"]=40;
        cashEntry(data,20,"Takeover capital",true,false);
        equityNote(data,"Hostile takeover. "+bankOwner(bank)+" now controls the board.");
    }
    if (integer(bank,"arrears")) goodwill(bank,-2);
    auto& venue=world["venues"]["operators"][result.track];
    if (integer(venue,"race_year")!=year(data)) {
        const auto facilities=integer(venue,"facilities");
        const auto gates=37+4*integer(nation,"tradition")+5*facilities-5*(classification.weather!="DRY")-12*!winner;
        const auto closing=39+2*facilities+std::min(12,integer(venue,"mandate")/8);
        venueBook(venue,gates,closing);
        venue["race_year"]=year(data);
        venue["news"]="Grand Prix accounts   £"+std::to_string(gates)+"k receipts   £"+std::to_string(closing)+"k operating cost.";
    }
}

void worldAccountsWinter(Json& data) {
    auto& world=data["campaign"];
    auto& bank=world["treasury"];
    auto& companies=bank["companies"];
    const auto& countries=world["config"]["countries"];
    const auto y=year(data);
    if (y==firstYear) {
        const auto& base=item(countries,integer(world,"base"));
        bank["goodwill"]=48+integer(base,"tradition");
        RandomStream rng(data["seed"].as_unsigned()^34821u);
        const auto& rank=world["native_founding_clubs"];
        for (int i=0;i<2;++i) {
            const auto& club=item(world["past"]["clubs"],item(rank,i).get<int>());
            companies.push_back(enterprise(str(club,"partner"),integer(club,"country"),32+integer(club,"cash")+integer(rng,3,30)));
        }
        constexpr std::array charters{"independent","coachbuilder","engine works"};
        equityNote(data,item(data["teams"],0).as_string()+" founded with a "+charters.at(static_cast<std::size_t>(integer(data,"origin")))+" charter.");
        for (int i=0;i<2;++i) equityNote(data,str(item(companies,i),"owner")+" enters "+item(data["teams"],i+1).as_string()+".");
        return;
    }
    const auto& previous=data["history"].as_array().back();
    add(bank,"prize",integer(previous,"prize"));
    add(bank,"reserve",std::max(0,integer(previous,"balance")-100));
    bank["protection"]=false;
    if (const auto amount=std::max(0,std::min(integer(bank,"arrears"),integer(data,"funds")-reserves(data)))) {
        add(bank,"arrears",-amount);
        cashEntry(data,amount,"Settlement of outstanding bills",false);
    }
    for (int team=1;team<3;++team) {
        auto& firm=item(companies,team-1);
        add(firm,"capital",18+6*integer(item(countries,integer(firm,"base")),"industry")-52);
        firm["successes"]=integer(firm,"successes")/2;
        if (integer(firm,"capital")<-24 || (y>=2000 && (y-2000)%4==0 && team==1+y/4%2)) successor(data,team);
    }
    auto& motors=world["motors"];
    if (str(motors,"mode")!="In-house") motors["mode"]="Standard";
    world["sponsors"]["active"]=Json::array();
    if (integer(world["academy"],"patron")>=0) cashEntry(data,9,"Junior programme",false);
    if (integer(bank,"founder")<=50) note(data,bankOwner(bank)+" controls the board. Regain a majority to buy another team.");
}

void openVenues(Json& data,const std::filesystem::path& assets,const std::filesystem::path& home) {
    auto& world=data["campaign"];
    auto& reg=season(data)["register"];
    auto& venues=world["venues"];
    auto& operators=venues["operators"];
    const auto config=Config(world["config"]);
    const auto& declared=config.document()["venues"].as_object();
    const auto& nations=config.document()["countries"];
    const int y=year(data), base=integer(world,"base");
    const auto backing=[&](int host,const std::string& stem) {
        int total=0;
        const auto endorsed=str(venues,"endorsement")==stem;
        for (int i=0;i<count(nations);++i) total+=sameBloc(config,i,host) || (endorsed &&
            (sameBloc(config,i,base) || has(world["federation"]["allies"],i)));
        return total;
    };
    if (operators.empty()) {
        for (const auto& [stem,place]:declared) {
            const auto host=place.get<int>();
            const auto& country=item(nations,host);
            RandomStream rng(data["seed"].dump()+"/"+stem+"/promoter");
            const auto industry=integer(country,"industry");
            const int cash=23+5*industry+4*integer(country,"tradition")+integer(rng,0,20);
            auto venue=newVenue(displayName(stem)+" Motor Club",cash,integer(rng,0,2)==0);
            venue["backing"]=backing(host,stem);
            if (has(reg["calendar"],stem)) {
                venue["contract"]=y;
                venue["fee"]=6+industry;
                venue["grant"]=10-industry;
                venue["news"]="UBV contract ratified.";
                venueBook(venue,10-industry,6+industry);
            } else venue["news"]="Available as a reserve.";
            operators[stem]=std::move(venue);
        }
        venues["year"]=y;
        return;
    }
    if (integer(venues,"year")==y) return;
    const auto& previous=data["history"].as_array().back()["season"]["register"]["calendar"];
    std::vector<std::tuple<bool,int,std::string>> bids;
    for (auto& [stem,venue]:operators.as_object()) {
        const auto host=config.host(stem);
        const auto& nation=item(nations,host);
        const bool incumbent=has(previous,stem);
        std::filesystem::path path;
        std::optional<bool> suitable;
        if (!assets.empty() || !home.empty()) {
            try { path=circuitPath(assets,stem,home); }
            catch (const std::runtime_error&) { continue; }
            const auto works=integer(venue,"works");
            if (!incumbent || (works&chicane.works)) {
                suitable=surveyVenue(path,(works&chicane.works) ? works : 0);
                if (!suitable.has_value()) continue;
            }
        }
        siteWorks(data,venue,nation,incumbent,stem,path,suitable);
        const auto allies=backing(host,stem);
        const auto cash=integer(venue,"cash");
        const auto industry=integer(nation,"industry"), tradition=integer(nation,"tradition");
        const auto mandate=integer(venue,"mandate"), facilities=integer(venue,"facilities");
        const auto acceptable=7+std::min((y-firstYear)/8,5)+std::max(0,mandate-28)/10;
        const auto fee=std::min({26,5+industry+tradition+std::max(0,cash-26)/14,std::max(0,cash-8)});
        const auto demand=10-industry+std::min(8,config.distance(base,host)/1600);
        const auto grant=std::min(demand,5+2*allies+facilities);
        const auto liquidity=std::clamp(static_cast<int>(std::floor((cash-fee+grant-12)/3.)),-16,14);
        const auto works=integer(venue,"works");
        const auto score=8*tradition+6*facilities+8*((works&1)!=0)+8*((works&2)!=0)+5*allies+
                         liquidity+10*incumbent+fee-acceptable-grant/2-2*mandate;
        venue["backing"]=allies;
        venue["fee"]=fee;
        venue["grant"]=grant;
        venue["score"]=score;
        bids.emplace_back(fee<acceptable || mandate>=45,-score,stem);
    }
    std::ranges::sort(bids);
    require(bids.size()>=seasonRounds,"The host register needs twelve circuit licences.");
    bids.resize(seasonRounds);
    std::set<std::string> hosts;
    std::vector<std::string> newcomers;
    for (const auto& [provisional,score,stem]:bids) {
        static_cast<void>(score);
        hosts.insert(stem);
        auto& venue=operators[stem];
        venue["contract"]=y;
        venueBook(venue,integer(venue,"grant"),integer(venue,"fee"));
        const bool newcomer=!has(previous,stem);
        if (newcomer) newcomers.push_back(stem);
        if (provisional) venue["news"]="Provisional licence. The UBV requires further safety or funding guarantees.";
        else if (newcomer) {
            const auto news=displayName(stem)+" wins a Grand Prix contract";
            venue["news"]=news+".";
            note(data,news);
        }
    }
    auto ordered=previous;
    std::size_t change=0;
    for (auto& race:ordered.as_array()) if (!hosts.contains(race.as_string())) {
        const auto news=displayName(race.as_string())+" loses its Grand Prix contract";
        operators[race.as_string()]["news"]=news+".";
        note(data,news);
        race=newcomers.at(change++);
    }
    reg["calendar"]=std::move(ordered);
    for (const auto& stem:hosts) if (const auto works=integer(operators[stem],"works")) reg["layouts"][stem]=works;
    venues["year"]=y;
    venues["endorsement"]="";
}

void openCongress(Json& data) {
    auto& world=data["campaign"];
    auto& chamber=world["federation"];
    auto& clubs=chamber["clubs"];
    auto& allies=chamber["allies"];
    const auto cfg=Config(world["config"]);
    const auto& nations=cfg.document()["countries"];
    const auto base=integer(world,"base"), y=year(data);
    if (clubs.empty()) for (int i=0;i<count(nations);++i) {
        clubs.push_back(Json::object({{"name",str(item(nations,i),"name")+" Motoring Club"},{"nation",i},{"interest",i==base ? 30 :
            sameBloc(cfg,base,i) ? 14 : -4},{"since",y},{"delegate","Pending election"},{"meetings",0}}));
    }
    chamber["maximum"]=0.;
    chamber["campaigns"]=Json::array();
    allies=Json::array();
    for (auto& club:clubs.as_array()) {
        const auto i=integer(club,"nation");
        if (y==firstYear || (y+i)%7==0) {
            RandomStream rng(data["seed"].as_unsigned()^static_cast<unsigned>(y*727+i));
            const auto& first=firstNames().at(rng.below(static_cast<unsigned>(firstNames().size())));
            const auto& last=lastNames().at(rng.below(static_cast<unsigned>(lastNames().size())));
            club["delegate"]=first+" "+last;
            club["since"]=y;
            club["interest"]=std::clamp(integer(club,"interest")+integer(rng,-6,6),-40,48);
        }
        if (i==base || integer(club,"interest")>=12) allies.push_back(i);
    }
    RandomStream rng("agenda/"+data["seed"].dump()+"/"+std::to_string(y));
    const auto& source=clubs.at(rng.below(static_cast<unsigned>(clubs.size())));
    std::vector<std::string> orders{"Crash protection",integer(chamber,"power")<6 ? "Limit engine power" : "Extra test permits",
        currentRules(data).refuelling ? "Ban fuel stops" : "Permit fuel stops"};
    const auto addUnique=[&](auto name) { if (std::ranges::find(orders,name)==orders.end()) orders.emplace_back(name); };
    addUnique(integer(chamber,"extra_tests")>0 ? "Restrict testing" : "Extra test permits");
    if (integer(chamber,"extra_tests")>-3) addUnique("Restrict testing");
    if (integer(chamber,"extra_tests")<6) addUnique("Extra test permits");
    const auto rule=orders.at(rng.below(static_cast<unsigned>(std::min<std::size_t>(4,orders.size()))));
    tableMotion(data,rule,str(source,"delegate")+" requests a change for "+std::to_string(y+1)+".",integer(source,"nation"));
}

void closeCongress(Json& data,bool retiring) {
    auto& world=data["campaign"];
    auto& chamber=world["federation"];
    const auto& reg=season(data)["register"];
    for (auto& motion:chamber["motions"].as_array()) {
        if (integer(motion,"year")!=year(data) || !motion["voices"].empty()) continue;
        const auto rule=str(motion,"rule"), device=str(motion,"device");
        const auto name=device.empty() ? rule : "Outlaw "+device;
        const auto director=integer(motion,"vote");
        const auto& teams=reg["teams"];
        auto voices=federation::votes(data,motion);
        auto votes=Json::array();
        int sum=0,yes=0,no=0;
        for (int vote:voices) {
            votes.push_back(vote);
            sum+=vote;
            yes+=vote>0;
            no+=vote<0;
        }
        motion["electorate"]=teams;
        motion["voices"]=std::move(votes);
        motion["carried"]=sum>0;
        chamber["log"].push_back(std::to_string(year(data))+"   "+name+(sum>0 ? "   Carried   " : "   Defeated   ")+
                                 std::to_string(yes)+" to "+std::to_string(no));
        if (sum<=0) continue;
        if (rule=="Crash protection") {
            add(world["safety"],"voted",1);
            if (director>0) add(world["safety"],"credits",1);
        } else if (!retiring) {
            if (rule=="Limit engine power") chamber["power"]=std::min(6,integer(chamber,"power")+1);
            else if (rule=="Permit fuel stops" || rule=="Ban fuel stops") chamber["override"]=rule=="Permit fuel stops";
            else if (rule=="Extra test permits" || rule=="Restrict testing")
                chamber["extra_tests"]=std::clamp(integer(chamber,"extra_tests")+(rule=="Extra test permits" ? 1 : -1),-3,6);
            else if (!device.empty() && !has(chamber["disabled"],device)) chamber["disabled"].push_back(device);
        }
    }
}

void congressRound(Json& data,const RaceRecord& result,const Classification& classification) {
    auto& world=data["campaign"];
    auto& chamber=world["federation"];
    const auto& s=season(data);
    const auto host=integer(world["config"]["venues"],result.track);
    if (classification.archive.value("safetyInquiry",false))
        tableMotion(data,"Crash protection","Safety inquiry after "+displayName(result.track)+".",host);
    if (result.result.fastest && classification.archive.contains("trackLengthM")) {
        const auto speed=classification.archive["trackLengthM"].as_number()*3.6/result.result.fastest->second;
        chamber["maximum"]=std::max(chamber["maximum"].as_number(),speed);
        if (speed>std::min(208.,154.+(year(data)-firstYear)*.45))
            tableMotion(data,"Limit engine power",std::format("Lap average {:.1f} km/h at {}.",speed,result.track),host);
    }
    const auto& races=array(s,"records");
    if (races.size()<3) return;
    int team=-1;
    for (auto row=races.end()-3;row!=races.end();++row) {
        const auto race=RaceRecord::load(*row);
        const auto winner=race.winner();
        if (!winner) return;
        const auto owner=item(race.entry["owners"],*winner).get<int>();
        if (team<0) team=owner;
        if (owner!=team) return;
    }
    const auto text="Three successive victories for "+item(s["register"]["teams"],team).as_string()+".";
    const auto device=federation::leadingDevice(data,team);
    if (!device.empty() && !has(chamber["disabled"],device)) tableMotion(data,"Review a device",text,host,device);
    else tableMotion(data,"Limit engine power",text,host);
}

} // namespace df::career::detail
