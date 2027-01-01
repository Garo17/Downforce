#include "career_internal.hpp"
#include "office.hpp"
#include "factory.hpp"
#include "federation.hpp"
#include <tuple>

namespace df::career::detail {
namespace {

constexpr std::array<std::string_view,8> agents{
    "Cora Trent","Bill Croft","Rene Kean","Jules Arlen","Celia Ruiz","Ada Shaw","Erik Linn","Guy Moss"
};
constexpr std::array<std::string_view,32> engineerNames{
    "Nora Vale","Theo Lane","Elio Rota","Franz Keller","Celeste Vidal","Tom Price","Martin Wirth","Lou Morel",
    "Ren Ito","Mick Cole","Ruth Pearce","Oscar Reyes","Anna Weiss","Leo Galli","Jean Clerc","Simon Holt",
    "Ken Tanaka","Roy Clarke","Isla Webb","Remy Blin","Vic Sutton","Paul Beard","Marco Poli","Noel Reed",
    "Sam Mercer","Clara Haas","Evan Hughes","Arne Vogel","Andre Serra","Luc Meier","Frank Wells","Robin Stone"
};
constexpr std::array<int,7> ambitionTargets{1,1,1,5,30,10,3};
constexpr std::array<Colours,4> extraPaint{{{110,73,127},{94,110,45},{127,76,31},{81,61,100}}};

Json invitationJson(const Invitation& plan) {
    const auto kind=static_cast<std::size_t>(plan.kind);
    require(kind<entryKinds.size(),"Unknown entry licence.");
    return Json::object({{"kind",entryKinds[kind]},{"driver",plan.driver},{"omitted",plan.omitted},
        {"privateer",plan.privateer},{"supported",plan.supported}});
}

Json emptyLedgers(std::initializer_list<std::string_view> lists) {
    auto data=Json::object();
    for (auto key:lists) data[key]=Json::array();
    return data;
}

int regDriver(Json& reg,const Json& person) {
    const auto uid=integer(person,"id");
    auto& ids=reg["drivers"].as_array();
    const auto found=std::ranges::find(ids,Json(uid));
    if (found!=ids.end()) return static_cast<int>(found-ids.begin());
    const auto index=static_cast<int>(ids.size());
    ids.emplace_back(uid);
    reg["names"].push_back(person["name"]);
    return index;
}

int regTeam(Json& reg,std::string name) {
    auto& teams=reg["teams"].as_array();
    const auto found=std::ranges::find(teams,Json(name));
    if (found!=teams.end()) return static_cast<int>(found-teams.begin());
    const auto index=static_cast<int>(teams.size());
    require(index<32,"The constructor register is full.");
    reg["colours"].push_back(toArray(extraPaint[static_cast<std::size_t>(index-3)%extraPaint.size()]));
    teams.emplace_back(std::move(name));
    return index;
}

std::vector<int> prospects(const Json& data) {
    std::vector<int> result;
    const auto& world=data["campaign"];
    const auto& m=data["market"];
    const auto& duty=world["contracts"]["substitutes"];
    for (const auto& driver:array(m,"drivers")) {
        const auto uid=integer(driver,"id");
        if (!flag(driver,"retired") && existingSeat(m,uid)<0 && !has(duty,uid) && medicallyFit(data,uid)) result.push_back(uid);
    }
    return result;
}

int host(const Json& data) {
    const auto& s=season(data);
    const auto& circuit=item(s["register"]["calendar"],count(s["records"])).as_string();
    return integer(data["campaign"]["config"]["venues"],circuit);
}

std::string investor(const Json& bank) {
    const std::array names{"Motor Union","National Bank","Club Holdings"};
    return integer(bank,"founder")>50 ? "Founder" : names.at(static_cast<std::size_t>(integer(bank,"backer")));
}

Json* agreement(Json& contracts,int seat) {
    auto& rows=contracts["agreements"].as_array();
    const auto selected=std::find_if(rows.rbegin(),rows.rend(),[&](const Json& row) {
        return integer(row,"seat")==seat && str(row,"state")=="Signed";
    });
    return selected==rows.rend() ? nullptr : &*selected;
}

Json openingClauses() {
    return Json::object({{"starts",0},{"status",0},{"tests",0},{"first",false},{"target",0}});
}

void startAgreement(Json& data,int seat,const Json& terms) {
    auto& c=data["campaign"]["contracts"];
    const auto& m=data["market"];
    const auto& deal=item(m["seats"],seat);
    const auto uid=integer(deal,"driver");
    const auto name=str(item(m["drivers"],uid),"name");
    RandomStream rng("agent/"+data["seed"].dump()+"/"+name);
    const auto agent=agents[rng.below(static_cast<unsigned>(agents.size()))];
    auto row=deal;
    row["year"]=year(data);
    row["seat"]=seat;
    row["name"]=name;
    row["agent"]=agent;
    row["terms"]=terms;
    row["state"]="Signed";
    for (auto key:{"starts","excused","laps","award"}) row[key]=0;
    c["agreements"].push_back(std::move(row));
    if (const auto status=integer(terms,"status")) data["market"]["leader"]=status==1 ? -1 : status==2 ? seat : 1-seat;
}

bool started(const Classification& result,std::size_t car) {
    const auto& reason=result.reasons[car];
    return result.finish[car] || result.laps[car] || (reason!="Boycott" && reason!="Withdrawn" && reason!="No start" && reason!="DNS");
}

void openResearchCatalogue(Json& data) {
    auto& world=data["campaign"];
    auto& innovation=world["innovation"];
    auto& concepts=innovation["concepts"];
    if (concepts.empty()) concepts=world["config"]["technology"];
    const auto y=year(data);
    if (y<=lastHistoricalYear && (y==firstYear || y%2!=0)) return;
    constexpr std::array<std::array<std::string_view,6>,3> mechanisms{{
        {"intake","valve gear","crankshaft","exhaust","injector","cam drive"},
        {"wheel hub","upright","wishbone","dive plane","pull rod","side duct"},
        {"scavenge pump","oil trap","heat shield","fuel rail","pump drive","radiator"}
    }};
    constexpr std::array<std::string_view,8> methods{"Split","Cast","Dual","Forged","Variable","Modular","Tapered","Ceramic"};
    constexpr std::array<std::string_view,3> targets{"Power","Corners","Endurance"};
    RandomStream rng(data["seed"].dump()+"/"+std::to_string(y)+"/direction");
    const auto target=rng.below(3);
    std::vector<std::string> choices;
    for (const auto method:methods) for (const auto mechanism:mechanisms[target])
        choices.push_back(std::string(method)+" "+std::string(mechanism));
    rng.shuffle(choices);
    std::set<std::string> used;
    for (const auto& row:concepts.as_array()) used.insert(str(row,"name"));
    const auto pick=std::ranges::find_if(choices,[&](const std::string& name) { return !used.contains(name); });
    const auto name=pick!=choices.end() ? *pick : std::string(mechanisms[target][0])+" "+std::to_string(y);
    const auto lift=integer(rng,9,25), cost=integer(rng,2,8);
    const auto wear=integer(rng,3,13), cornerWear=integer(rng,-2,6), enduranceGrip=integer(rng,1,6);
    const std::array<std::array<int,4>,3> options{{{lift,cost,-3,wear},{-4,cost,lift,cornerWear},{-cost,1,enduranceGrip,-lift}}};
    const auto& choice=options[target];
    concepts.push_back(Json::object({{"name",name},{"target",targets[target]},
        {"hp",choice[0]},{"kg",choice[1]},{"grip",choice[2]},{"wear",choice[3]}}));
    const auto news=std::to_string(y)+" R00   The engineering institutes report new work on "+name+".";
    innovation["bulletins"].push_back(news);
    note(data,news);
}

void staffRoll(Json& data) {
    const auto& s=season(data);
    auto& roll=data["campaign"]["archive"]["staff"];
    auto people=Json::array();
    const auto record=[&](std::string_view name,const Json& team,std::string_view role,int salary=0,int term=0) {
        people.push_back(Json::object({{"name",name},{"team",team},{"role",role},{"salary",salary},{"term",term}}));
    };
    if (const auto& staff=optional(s,"staff"); staff.is_object() && staff.contains("people") && staff.contains("seats")) {
        const auto& seats=staff["seats"];
        for (int i=0;i<std::min(2,count(seats));++i) {
            const auto& engineer=item(staff["people"],item(seats,i).get<int>());
            const auto name=engineer.contains("name") ? str(engineer,"name") :
                std::string(engineerNames.at(static_cast<std::size_t>(integer(engineer,"uid"))));
            record(name,item(data["teams"],0),i==0 ? "Race engineer 07" : "Race engineer 08",
                   engineer.value("salary",0),engineer.value("years",0));
        }
    }
    for (int i=0;i<3;++i) {
        const auto& team=item(data["teams"],i);
        const auto& office=item(s["technical"],i);
        record(str(office["director"],"name"),team,"Technical director");
        record(str(office["designer"],"name"),team,"Chief designer");
    }
    if (present(s,"strategist")) record(str(s["strategist"],"name"),item(data["teams"],0),"Race strategist");
    if (!roll.empty()) {
        auto& last=roll.as_array().back();
        if (integer(last,"year")==year(data) && last["people"]==people) return;
        if (integer(last,"year")==year(data) && integer(last,"round")==count(s["records"])) roll.as_array().pop_back();
    }
    roll.push_back(Json::object({{"year",year(data)},{"round",count(s["records"])},{"people",std::move(people)}}));
}

} // namespace

Json newWorld(Json& data,const Founding& options,const Config& config) {
    const auto& cfg=config.document();
    require(in(options.base,0,count(cfg["countries"])-1) && in(options.ambition,0,6),"Invalid founding charter.");
    require(!has(cfg["rivals"],item(data["teams"],0)),"Another team has that name.");
    for (int i=0;i<count(cfg["roster"]);++i) item(data["market"]["drivers"],i)["name"]=item(cfg["roster"],i);
    auto history=makeCup(data,config,false,{});
    auto juniors=makeCup(data,config,true,history);
    auto world=Json::object({{"config",cfg},{"base",options.base},{"ambition",options.ambition},{"ironman",options.ironman},
        {"past",std::move(history)},{"academy",std::move(juniors)},{"founded",false},{"invitation",invitationJson({})},
        {"memories",Json::object()},{"legacy",Json::object({{"retired",false},{"target",ambitionTargets[static_cast<std::size_t>(options.ambition)]},
            {"holdings",Json::array()},{"own_engine",Json::array()}})}});
    world["treasury"]=Json::object({{"companies",Json::array()},{"founder",100},{"backer",-1},{"debt",0},{"arrears",0},
        {"years_due",0},{"reserve",0},{"prize",0},{"payroll",0},{"expenses",0},{"protection",false},
        {"bankruptcies",0},{"goodwill",50},{"income",0},{"equity_log",Json::array()}});
    world["motors"]=Json::object({{"mode","Standard"},{"development",0},{"customer",-1},{"contribution",0},
        {"sponsor_rights",false},{"royalties",0},{"contracts",Json::array()}});
    world["venues"]=Json::object({{"operators",Json::object()},{"year",0},{"endorsement",""}});
    world["archive"]=emptyLedgers({"races","companies","staff"});
    world["contracts"]=emptyLedgers({"agreements","claims","bids"});
    world["contracts"]["substitutes"]=Json::array({-1,-1});
    world["safety"]=emptyLedgers({"cases","disruptions","funded"});
    for (auto field:{"minutes","petitions","boycotts","withdrawn","research","credits","reinforcements","voted"}) world["safety"][field]=0;
    world["safety"]["reserve"]=Json::array({-1,-1});
    world["federation"]=emptyLedgers({"clubs","allies","motions","campaigns","disabled","log"});
    world["federation"]["extra_tests"]=0;
    world["federation"]["power"]=0;
    world["federation"]["maximum"]=0.;
    world["federation"]["override"]=nullptr;
    world["tribunal"]=emptyLedgers({"cases","sheets","findings"});
    world["rubber"]=Json::object({{"supplier","shityear"}});
    world["chassis"]=emptyLedgers({"frames","fleet","starts","supplied"});
    world["chassis"]["delivered"]=Json::object();
    world["chassis"]["deliveries"]=0;
    world["sponsors"]=emptyLedgers({"contracts","active","visits","fulfilled"});
    world["sponsors"]["reputation"]=Json::object();
    world["sponsors"]["earnings"]=0;
    world["press"]=emptyLedgers({"reporters","archive"});
    world["press"]["interview"]=nullptr;
    world["press"]["morale"]=0;
    world["briefs"]=emptyLedgers({"files"});
    world["briefs"]["assigned"]=0;
    world["briefs"]["seat"]=-1;
    world["innovation"]=emptyLedgers({"concepts","labs","patents","operations","bulletins","wing_pioneers","deployments"});
    world["innovation"]["costs"]=0;
    world["innovation"]["hire_year"]=0;
    world["profiles"]=Json::object({{"people",Json::object()},{"bonds",Json::object()},{"opened",false}});
    return world;
}

int nationality(const Json& data,int driver) {
    const auto& world=data["campaign"];
    for (const auto& person:array(world["academy"],"people"))
        if (integer(person,"market_id")==driver) return integer(person,"country");
    const auto countries=world["config"]["countries"].size();
    return static_cast<int>((data["seed"].as_unsigned()*89+(std::uint64_t(driver)+1)*31+unsigned(driver)/7)%countries);
}

bool medicallyFit(const Json& data,int driver) {
    constexpr std::array absence{0,1,4,8,-1,-1};
    const auto& cases=array(data["campaign"]["safety"],"cases");
    for (auto iter=cases.rbegin();iter!=cases.rend();++iter) {
        if (integer(*iter,"driver")!=driver) continue;
        const auto type=integer((*iter)["report"],"medical");
        if (!type) continue;
        const auto duration=absence.at(static_cast<std::size_t>(type));
        const auto date=(year(data)-firstYear)*seasonRounds+count(season(data)["records"]);
        return duration>=0 && date>=integer(*iter,"date")+duration;
    }
    return true;
}

void fileInvitation(Json& data,const Invitation& plan) {
    auto& world=data["campaign"];
    auto& reg=season(data)["register"];
    const auto& market=data["market"];
    const auto& drivers=market["drivers"];
    auto people=Positions{};
    Positions owners{0,0,1,1,2,2};
    std::array<bool,6> nominated{true,true,true,true,true,true};
    for (int i=0;i<6;++i) people[static_cast<std::size_t>(i)]=regDriver(reg,item(drivers,integer(item(market["seats"],i),"driver")));
    if (plan.kind!=EntryKind::Regular) {
        const auto available=prospects(data);
        require(std::ranges::find(available,plan.driver)!=available.end(),"That guest is unavailable.");
        people[5]=regDriver(reg,item(drivers,plan.driver));
        switch (plan.kind) {
        case EntryKind::Guest:
            require(plan.omitted==0 || plan.omitted==1 || plan.omitted==5,"Choose one of the three factory cars to omit.");
            owners[5]=0;
            nominated[static_cast<std::size_t>(plan.omitted)]=false;
            break;
        case EntryKind::Factory:
            owners[5]=1;
            nominated[5]=false;
            break;
        case EntryKind::Local:
        case EntryKind::Customer: {
            std::string name=plan.privateer;
            if (plan.kind==EntryKind::Local) {
                const auto nation=host(data);
                require(nationality(data,plan.driver)==nation,"The local driver must represent the host club.");
                name=str(item(world["config"]["countries"],nation),"name").substr(0,13)+" Club";
            }
            require(label(name,20),"Invalid entrant name.");
            for (int i=0;i<3;++i) if (item(reg["teams"],i).as_string()==name) {
                name=name.substr(0,14)+" II";
                break;
            }
            owners[5]=regTeam(reg,std::move(name));
            break;
        }
        default: throw std::runtime_error("Unknown entry licence.");
        }
    }
    auto spare=prospects(data);
    std::erase(spare,plan.driver);
    for (int i=0;i<6;++i) {
        const int assigned=integer(item(market["seats"],i),"driver");
        if (i==5 && plan.kind!=EntryKind::Regular) continue;
        const auto substitute=i<2 ? item(world["contracts"]["substitutes"],i).get<int>() : -1;
        if (substitute>=0) {
            require(in(substitute,0,count(drivers)-1) && existingSeat(market,substitute)<0 && medicallyFit(data,substitute) &&
                    !flag(item(drivers,substitute),"retired"),"The designated substitute is unavailable.");
            people[static_cast<std::size_t>(i)]=regDriver(reg,item(drivers,substitute));
        } else if (!medicallyFit(data,assigned) || flag(item(drivers,assigned),"retired")) {
            const auto nominatedReserve=i<2 ? item(world["safety"]["reserve"],i).get<int>() : -1;
            require(!spare.empty(),"The medical commission needs a substitute.");
            const auto selection=std::ranges::max_element(spare,{},[&](int uid) {
                const auto& p=item(drivers,uid);
                return std::tuple{uid==nominatedReserve,integer(p,"podiums"),integer(p,"starts"),-integer(p,"ask"),-uid};
            });
            people[static_cast<std::size_t>(i)]=regDriver(reg,item(drivers,*selection));
            spare.erase(selection);
        }
    }
    auto entry=Json::object({{"kind",entryKinds.at(static_cast<std::size_t>(plan.kind))},{"owners",toArray(owners)},
        {"nominated",toArray(nominated)},{"people",toArray(people)},{"scale",reg["scale"]}});
    validateEntry(reg,entry);
    reg["filed"]=std::move(entry);
    world["invitation"]=invitationJson(plan);
}

void defaultInvitation(Json& data) {
    auto& s=season(data);
    const auto n=count(s["records"]);
    Invitation plan;
    if (n==2 || n==5 || n==8 || n==11) {
        const int nation=host(data);
        auto choices=prospects(data);
        if (!choices.empty()) {
            auto local=choices;
            std::erase_if(local,[&](int uid) { return nationality(data,uid)!=nation; });
            RandomStream rng(std::uint64_t(roundSeed(s["seed"].get<std::uint32_t>(),n))+static_cast<unsigned>(nation)*19);
            const auto& pool=local.empty() ? choices : local;
            plan.driver=pool[rng.below(static_cast<unsigned>(pool.size()))];
            if ((n==2 || n==8) && !local.empty()) plan.kind=EntryKind::Local;
            else {
                plan.kind=EntryKind::Customer;
                plan.privateer=n%2 ? "Fjord Club" : "Palmer Sport";
            }
        }
    }
    fileInvitation(data,plan);
}

void signWorldAgreement(Json& data,int seat) {
    auto& contracts=data["campaign"]["contracts"];
    const auto& deal=item(data["market"]["seats"],seat);
    auto terms=openingClauses();
    if (auto* old=agreement(contracts,seat)) {
        const auto same=integer(*old,"driver")==integer(deal,"driver");
        if (same) {
            terms=(*old)["terms"];
            if (integer(*old,"salary")==integer(deal,"salary") && integer(*old,"bonus")==integer(deal,"bonus") &&
                integer(*old,"years")==integer(deal,"years")) return;
        }
        (*old)["state"]=same ? "Superseded" : "Released";
        for (auto& bid:contracts["bids"].as_array()) if (integer(bid,"driver")==integer(*old,"driver") && str(bid,"state")=="Open")
            bid["state"]="Withdrawn";
    }
    startAgreement(data,seat,terms);
}

void registerWorldContracts(Json& data) {
    auto& contracts=data["campaign"]["contracts"];
    for (auto& bid:contracts["bids"].as_array()) if (str(bid,"state")=="Open") bid["state"]="Expired";
}

void openWorldSeason(Json& data,const std::filesystem::path& assets,const std::filesystem::path& home) {
    auto& world=data["campaign"];
    const auto& cfg=world["config"];
    auto& s=season(data);
    const auto y=year(data);
    if (y>firstYear) promoteChampion(data);
    worldAccountsWinter(data);
    auto colours=cfg["liveries"];
    if (colours.empty()) colours=Json::array({toArray(playerPaint.at(static_cast<std::size_t>(integer(data,"paint")))),
                                           Json::array({175,54,29}),Json::array({33,79,148})});
    s["register"]=Json::object({{"calendar",cfg["calendar"]},{"scale",cfg["rules"]["points"]},{"drop",cfg["rules"]["drop"]},
        {"teams",data["teams"]},{"colours",std::move(colours)},{"drivers",Json::array()},{"names",Json::array()},
        {"filed",nullptr},{"layouts",Json::object()},{"excluded",Json::array()}});
    world["invitation"]=invitationJson({});
    world["safety"]["reserve"]=Json::array({-1,-1});
    federation::replenishSafety(data);
    world["contracts"]["substitutes"]=Json::array({-1,-1});
    openVenues(data,assets,home);
    openCongress(data);
    openChassisArchive(data);
    openResearchCatalogue(data);
    factory::openInnovation(data);
    if (y==firstYear) {
        const auto& base=item(cfg["countries"],integer(world,"base"));
        note(data,"Base   "+str(base,"capital")+"    /    "+std::string(ambitions[static_cast<std::size_t>(integer(world,"ambition"))]));
    }
    if (y>firstYear) {
        auto& c=world["contracts"];
        for (int i=0;i<2;++i) {
            const auto& deal=item(data["market"]["seats"],i);
            if (deal.is_null()) continue;
            auto terms=openingClauses();
            const auto& rows=c["agreements"].as_array();
            const auto saved=std::find_if(rows.rbegin(),rows.rend(),[&](const Json& a) {
                return str(a,"state")=="Closed" && integer(a,"driver")==integer(deal,"driver");
            });
            if (saved!=rows.rend()) terms=(*saved)["terms"];
            startAgreement(data,i,terms);
        }
    }
    const auto& bank=world["treasury"];
    auto owners=Json::array({investor(bank)});
    auto nations=Json::array({world["base"]});
    for (const auto& firm:array(bank,"companies")) {
        owners.push_back(firm["owner"]);
        nations.push_back(firm["base"]);
    }
    world["archive"]["companies"].push_back(Json::object({{"year",y},{"teams",data["teams"]},
        {"owners",std::move(owners)},{"countries",std::move(nations)}}));
    office::winter(data);
    staffRoll(data);
}

void closeWorldSeason(Json& data,bool retiring) {
    auto& c=data["campaign"]["contracts"];
    for (int i=0;i<2;++i) if (auto* deal=agreement(c,i)) (*deal)["state"]="Closed";
    closeCongress(data,retiring);
    factory::amendInnovation(data);
}

void finishWorldRound(Json& data,const RaceRecord& result,const Classification& classification) {
    auto& world=data["campaign"];
    auto& s=season(data);
    const auto n=count(s["records"]);
    world.as_object().erase("interruption");
    const auto& reg=s["register"];
    const auto people=toFixed<int>(result.entry["people"]);
    for (std::size_t i=0;i<gridSize;++i) {
        if (!classification.learning[i].is_null()) world["memories"][item(reg["names"],people[i]).as_string()]=classification.learning[i];
        if (i>=2) continue;
        auto& c=world["contracts"];
        auto* terms=agreement(c,static_cast<int>(i));
        if (!terms) continue;
        const auto uid=item(reg["drivers"],people[i]).get<int>();
        if (integer(*terms,"driver")==uid) {
            if (started(classification,i)) add(*terms,"starts",1);
        } else if (!medicallyFit(data,integer(*terms,"driver"))) add(*terms,"excused",1);
    }
    world["contracts"]["substitutes"]=Json::array({-1,-1});
    world["safety"]["reserve"]=Json::array({-1,-1});
    auto archive=classification.archive.is_object() ? classification.archive : Json::object();
    archive["year"]=year(data);
    archive["round"]=n;
    archive["seed"]=result.seed;
    recordChassis(data,result,classification,archive);
    worldAccountsRound(data,result,classification);
    federation::finishSafety(data,classification);
    congressRound(data,result,classification);
    if (!archive.contains("exposures")) archive["exposures"]=Json::array();
    world["archive"]["races"].push_back(std::move(archive));
    staffRoll(data);
    if (n==seasonRounds) {
        world["legacy"]["holdings"].push_back(world["treasury"]["founder"]);
        if (str(world["motors"],"mode")=="In-house") world["legacy"]["own_engine"].push_back(year(data));
    } else defaultInvitation(data);
}

void sponsorAcademy(Json& data,int club) {
    require(data.contains("campaign") && flag(data["campaign"],"founded"),"Complete the historical seasons first.");
    require(!lockActive(data) && in(club,0,2),"Choose an available junior club between weekends.");
    auto& world=data["campaign"];
    auto& cup=world["academy"];
    require(cupYear(cup)==year(data),"Junior championship is over for the year.");
    auto& team=item(cup["clubs"],club);
    const auto name=str(team,"name");
    if (integer(cup,"patron")==club) {
        cup["patron"]=-1;
        note(data,"Junior contract released   "+name);
        return;
    }
    require(integer(cup,"patron")<0,"End the existing partnership first.");
    const auto& countries=world["config"]["countries"];
    const auto& nation=item(countries,integer(team,"country"));
    const auto sameBloc=nation["bloc"]==item(countries,integer(world,"base"))["bloc"];
    const auto cost=20-integer(nation,"tradition")-(sameBloc ? 3 : 0);
    require(integer(data,"funds")-reserves(data)>=cost,"Insufficient uncommitted funds.");
    cup["patron"]=club;
    add(data,"funds",-cost);
    add(team,"cash",cost);
    auto& proteges=cup["proteges"];
    for (const auto& uid:array(team,"members")) {
        const auto& person=item(cup["people"],uid.get<int>());
        if (!has(proteges,person["name"])) proteges.push_back(person["name"]);
    }
    note(data,"Junior team   "+name+"   -£"+std::to_string(cost)+"k");
}

} // namespace df::career::detail
