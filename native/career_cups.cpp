#include "career_internal.hpp"
#include <numeric>
#include <tuple>

namespace df::career::detail {
namespace {

constexpr std::array<std::string_view,10> works{
    "Argent","Marlow","Coburn","Oriel","Lion","Sable","Ibis","Kite","Calder","Linden"
};
constexpr std::array<std::string_view,10> crews{
    "Mora","Bell","Lake","Grant","Bain","Tate","Lane","Yu","Perez","Holt"
};

int cupRounds(const Json& cup) { return flag(cup,"junior") ? 3 : 2; }
int cupSlot(const Json& cup) { return count(cup["races"])%cupRounds(cup); }
bool cupDone(const Json& cup) { return !flag(cup,"junior") && cupYear(cup)>=firstYear; }
std::uint32_t cupSeed(const Json& cup) { return cup["seed"].get<std::uint32_t>()+7103u*static_cast<unsigned>(cup["races"].size()); }

template<class Range> const auto& pick(RandomStream& rng,const Range& range) {
    return range.at(rng.below(static_cast<unsigned>(range.size())));
}

std::vector<int> active(const Json& clubs) {
    std::vector<int> result;
    for (const auto& club:clubs.as_array()) for (const auto& member:array(club,"members"))
        result.push_back(member.get<int>());
    return result;
}

Json names(const Json& people,const Json& clubs) {
    auto result=Json::array();
    for (int uid:active(clubs)) result.push_back(item(people,uid)["name"]);
    return result;
}

Json teamNames(const Json& clubs) {
    auto result=Json::array();
    for (const auto& club:clubs.as_array()) result.push_back(club["name"]);
    return result;
}

std::set<std::string> blockedTeams(const Json& data,const Config& config) {
    auto names=strings(data["teams"]);
    auto result=std::set<std::string>(names.begin(),names.end());
    for (const auto& name:strings(config.document()["rivals"])) result.insert(name);
    return result;
}

Json clubFor(const Json& cup,RandomStream& rng,const Config& cfg,const std::set<std::string>& blocked) {
    const auto& countries=cfg.document()["countries"];
    const int country=integer(rng,0,count(countries)-1);
    const auto junior=flag(cup,"junior");
    const auto group=junior ? std::array{"Academy","Club","Junior"} : std::array{"GP","Motors","Auto"};
    std::vector<std::string> choices;
    for (auto brand:works) for (auto suffix:group) {
        auto name=std::string(brand)+" "+suffix;
        if (name.size()<=14 && !blocked.contains(name)) choices.push_back(std::move(name));
    }
    std::string name;
    if (!choices.empty()) name=pick(rng,choices);
    else for (int i=1;i<=9 && name.empty();++i) {
        auto candidate="Works "+std::to_string(cupYear(cup))+" "+std::to_string(i);
        if (!blocked.contains(candidate)) name=std::move(candidate);
    }
    require(!name.empty(),"No workshop names available.");
    auto staffNames=crews;
    const auto first=rng.below(static_cast<unsigned>(staffNames.size()));
    const auto manager=staffNames[first];
    staffNames[first]=staffNames.back();
    const auto engineer=staffNames[rng.below(static_cast<unsigned>(staffNames.size()-1))];
    RandomStream staff("Workshop "+cup["seed"].dump()+"/"+name+"/"+std::to_string(cupYear(cup)));
    const auto managerName=pick(staff,firstNames())+" "+std::string(manager);
    const auto engineerName=pick(staff,firstNames())+" "+std::string(engineer);
    int cash=integer(rng,10,30);
    int chassis=integer(rng,0,2);
    int reliability=integer(rng,0,2);
    return Json::object({{"name",std::move(name)},{"country",country},{"manager",managerName},{"engineer",engineerName},
        {"cash",cash},{"engine",integer(item(countries,country),"industry")/2},{"chassis",chassis},{"reliability",reliability},
        {"members",Json::array()},{"contract",Json::array()},{"titles",0},{"partner",pick(rng,works)}});
}

Json personFor(std::string name,int country,int born,double skill,double scatter,double attack,int marketId=-1) {
    return Json::object({{"name",std::move(name)},{"country",country},{"born",born},{"skill",skill},
        {"scatter",scatter},{"attack",attack},{"market_id",marketId},{"starts",0},{"wins",0},{"podiums",0},
        {"points",0},{"titles",0},{"accidents",0},{"last_team",""}});
}

std::string newcomer(RandomStream& rng,const std::set<std::string>& taken,const std::set<std::string>& racing) {
    std::set<std::string> used;
    for (const auto& name:taken) used.insert(surname(name));
    std::vector<std::string> available,unseen;
    for (const auto& name:lastNames()) {
        const auto shortName=surname(name);
        if (racing.contains(shortName)) continue;
        available.push_back(name);
        if (!used.contains(shortName)) unseen.push_back(name);
    }
    const auto& names=unseen.empty() ? available : unseen;
    require(!names.empty(),"No racing name available.");
    for (int i=0;i<400;++i) {
        const auto& first=pick(rng,firstNames());
        auto name=first+" "+pick(rng,names);
        if (!taken.contains(name)) return name;
    }
    throw std::runtime_error("No unused racing name available.");
}

int recruit(Json& cup,RandomStream& rng,const Config& cfg,const Json& data,const Json& other,bool veteran=false) {
    auto& people=cup["people"];
    std::set<std::string> taken,racing;
    for (const auto& driver:array(data["market"],"drivers")) {
        const auto name=str(driver,"name");
        taken.insert(name);
        if (!flag(driver,"retired")) racing.insert(surname(name));
    }
    for (const auto& d:people.as_array()) taken.insert(str(d,"name"));
    if (!other.is_null()) for (const auto& d:array(other,"people")) taken.insert(str(d,"name"));
    for (int uid:active(cup["clubs"])) racing.insert(surname(str(item(people,uid),"name")));
    const auto& countries=cfg.document()["countries"].as_array();
    std::vector<int> weights;
    int total=0;
    for (const auto& country:countries) {
        total+=integer(country,"tradition");
        weights.push_back(total);
    }
    const auto draw=rng.unit()*total;
    const auto country=static_cast<int>(std::ranges::upper_bound(weights,draw)-weights.begin());
    const auto age=veteran ? integer(rng,22,35) : flag(cup,"junior") ? integer(rng,17,20) : integer(rng,21,27);
    auto name=newcomer(rng,taken,racing);
    const auto skill=rng.uniform(.937,.97)+integer(countries.at(static_cast<std::size_t>(country)),"tradition")*.002;
    const auto scatter=rng.uniform(.010,.023);
    const auto attack=rng.uniform(.37,.83);
    const auto uid=count(people);
    people.push_back(personFor(std::move(name),country,cupYear(cup)-age,skill,scatter,attack));
    return uid;
}

std::vector<std::pair<std::string,int>> cupStandings(const Json& cup,int season) {
    std::vector<std::pair<std::string,int>> table;
    for (const auto& race:array(cup,"races")) {
        if (integer(race,"year")!=season) continue;
        for (int i=0;i<6;++i) {
            const auto& name=item(race["names"],i).as_string();
            const auto points=item(race["scores"],i).get<int>();
            auto match=std::ranges::find(table,name,[](const auto& value) { return value.first; });
            if (match==table.end()) table.emplace_back(name,points);
            else match->second+=points;
        }
    }
    std::ranges::stable_sort(table,std::greater{},[](const auto& value) { return value.second; });
    return table;
}

std::vector<int> rankedClubs(const Json& cup,int year,bool survivors=false) {
    const auto standings=cupStandings(cup,year);
    const std::map<std::string,int,std::less<>> points(standings.begin(),standings.end());
    std::vector seeds{0,1,2};
    std::ranges::stable_sort(seeds,std::greater{},[&](int index) {
        const auto& club=item(cup["clubs"],index);
        int score=0;
        for (const auto& uid:array(club,"members")) score+=points.at(str(item(cup["people"],uid.get<int>()),"name"));
        return std::pair{score,survivors ? integer(club,"cash") : 0};
    });
    return seeds;
}

std::string_view respond(const Json& club,const Json& opponent) {
    RandomStream craft("Speciality "+str(club,"engineer"));
    double best=-100.;
    auto choice=departments.front();
    for (auto part:departments) {
        const auto gap=integer(opponent,part)-integer(club,part)+craft.unit();
        if (gap>best) {
            best=gap;
            choice=part;
        }
    }
    return choice;
}

void winterCup(Json& data,Json& cup,const Json& other,const Config& config,int year,const std::vector<int>& ranks) {
    RandomStream rng(cup["seed"].as_unsigned()+static_cast<unsigned>(year)*883);
    auto ids=active(cup["clubs"]);
    std::set<int> occupied(ids.begin(),ids.end());
    auto& people=cup["people"];
    auto& clubs=cup["clubs"];
    const bool junior=flag(cup,"junior");
    const int next=cupYear(cup);
    const auto winner=str(item(clubs,ranks.front()),"name");
    const auto lastGrid=cup["grids"].as_array().back().as_array();
    const auto target=std::ranges::find_if(lastGrid,[&](const Json& club) { return str(club,"name")==winner; });
    require(target!=lastGrid.end(),"Missing champion workshop in the opening books.");
    for (int index:ranks) {
        auto& club=item(clubs,index);
        if (integer(club,"cash")<0 && junior && integer(cup,"patron")==index) add(club,"cash",12);
        if (integer(club,"cash")<0) {
            auto blocked=blockedTeams(data,config);
            for (const auto& event:array(cup,"races")) for (const auto& name:strings(event["teams"])) blocked.insert(name);
            for (const auto& team:clubs.as_array()) blocked.insert(str(team,"name"));
            auto replacement=clubFor(cup,rng,config,blocked);
            replacement["members"]=club["members"];
            replacement["contract"]=Json::array({1,1});
            cup["news"].push_back(std::to_string(year)+"   "+str(club,"name")+" folds. "+
                                  str(replacement,"name")+" buys the workshop.");
            if (integer(cup,"patron")==index) cup["patron"]=-1;
            club=std::move(replacement);
        }
        if (integer(club,"cash")>=16) {
            auto part=pick(rng,departments);
            if (str(club,"name")!=winner || integer(club,part)==8) part=respond(club,*target);
            if (integer(club,part)<8) {
                add(club,part,1);
                add(club,"cash",-6);
            }
        }
        for (int slot=0;slot<2;++slot) {
            auto& member=item(club["members"],slot);
            auto& contract=item(club["contract"],slot);
            int old=member.get<int>();
            const auto age=next-integer(item(people,old),"born");
            const auto title=integer(item(people,old),"titles")!=0;
            const auto term=contract.get<int>()-1;
            contract=term;
            if (term && age<=(junior ? 22 : 40) && !(junior && title)) continue;
            occupied.erase(old);
            int uid=old;
            if (junior) {
                if (age>21 || title) uid=recruit(cup,rng,config,data,other);
            } else {
                std::vector<int> pool;
                for (int i=0;i<count(people);++i)
                    if (!occupied.contains(i) && in(next-integer(item(people,i),"born"),19,39)) pool.push_back(i);
                if (pool.size()<3) pool.push_back(recruit(cup,rng,config,data,other));
                double best=0;
                for (int candidate:pool) {
                    const auto& p=item(people,candidate);
                    const auto loyalty=str(p,"last_team")==str(club,"name") ? .01 : 0.;
                    const auto form=integer(p,"points")/double(std::max(1,integer(p,"starts")))*.002;
                    const auto youth=integer(p,"starts")==0 && integer(p,"market_id")>=0 ? .05 : 0.;
                    const auto bid=p["skill"].as_number()+loyalty+form+youth+rng.uniform(-.015,.015);
                    if (bid>best) {
                        uid=candidate;
                        best=bid;
                    }
                }
            }
            member=uid;
            constexpr std::array terms{1,1,2,3};
            contract=pick(rng,terms);
            occupied.insert(uid);
            if (uid!=old) cup["news"].push_back(std::to_string(next)+"   "+str(item(people,uid),"name")+
                " replaces "+str(item(people,old),"name")+" at "+str(club,"name")+".");
        }
    }
}

void transferLegacy(Json& data,const Config& cfg) {
    auto& cup=data["campaign"]["past"];
    const auto best=rankedClubs(cup,firstYear-1,true);
    const auto& clubs=cup["clubs"];
    const auto& people=cup["people"];
    const auto latest=cupStandings(cup,firstYear-1);
    const std::map<std::string,int,std::less<>> points(latest.begin(),latest.end());
    auto rivals=strings(cfg.document()["rivals"]);
    if (rivals.empty()) rivals={str(item(clubs,best[0]),"name"),str(item(clubs,best[1]),"name")};
    const auto founder=item(data["teams"],0).as_string();
    require(std::ranges::find(rivals,founder)==rivals.end(),"The constructor name is already registered.");
    data["teams"]=Json::array({founder,rivals[0],rivals[1]});
    auto& market=data["market"];
    auto& drivers=market["drivers"];
    auto& seats=market["seats"];
    for (const auto& record:people.as_array()) {
        const auto uid=integer(record,"market_id");
        if (uid<0) continue;
        auto& driver=item(drivers,uid);
        for (auto stat:{"starts","wins","podiums","points","titles"}) driver[stat]=record[stat];
        driver["retirements"]=record["accidents"];
        driver["ask"]=asking(driver);
    }
    std::set<int> taken;
    for (int i=0;i<2;++i) {
        const auto& club=item(clubs,best[static_cast<std::size_t>(i)]);
        item(data["designs"],i+1)=stockDesign(integer(club,"engine")/2,integer(club,"chassis")/2,integer(club,"reliability")/2);
        for (int k=0;k<2;++k) {
            const auto& history=item(people,item(club["members"],k).get<int>());
            const int uid=integer(history,"market_id");
            if (uid<0) continue;
            taken.insert(uid);
            item(seats,2+i*2+k)=newDeal(uid,integer(item(drivers,uid),"ask"),1,item(club["contract"],k).get<int>());
        }
    }
    for (int i=0;i<2;++i) for (int k=0;k<2;++k) {
        const auto& club=item(clubs,best[static_cast<std::size_t>(i)]);
        const auto& history=item(people,item(club["members"],k).get<int>());
        if (integer(history,"market_id")>=0) continue;
        int choice=-1;
        std::tuple bestOffer{-1,-1,0.};
        for (int uid=2;uid<count(drivers);++uid) {
            if (taken.contains(uid)) continue;
            const auto& driver=item(drivers,uid);
            const auto match=points.find(str(driver,"name"));
            const auto offer=std::tuple{match==points.end() ? 0 : match->second,integer(driver,"starts"),driver["_pace"].as_number()};
            if (offer>bestOffer) {
                bestOffer=offer;
                choice=uid;
            }
        }
        require(choice>=0,"The founding teams need four available drivers.");
        const auto& driver=item(drivers,choice);
        taken.insert(choice);
        item(seats,2+i*2+k)=newDeal(choice,integer(driver,"ask"),0,1);
        cup["news"].push_back("1967   "+str(driver,"name")+" succeeds "+str(history,"name")+
                              " at "+rivals[static_cast<std::size_t>(i)]+".");
    }
    cup["news"].push_back("1967   "+str(item(clubs,best[2]),"name")+" releases its entry. "+founder+" joins GP1.");
    // Preserve the exact ranked clubs for treasury and rival engineering adapters.
    data["campaign"]["native_founding_clubs"]=toArray(best);
}

} // namespace

int cupYear(const Json& cup) {
    return (flag(cup,"junior") ? firstYear : firstHeatYear)+count(cup["races"])/cupRounds(cup);
}

Json makeCup(const Json& data,const Config& config,bool junior,const Json& other) {
    const auto seed=data["seed"].get<std::uint32_t>()^(junior ? 93281u : 418383u);
    auto cup=Json::object({{"seed",seed},{"junior",junior},{"people",Json::array()},{"clubs",Json::array()},
        {"races",Json::array()},{"news",Json::array()},{"patron",-1},{"proteges",Json::array()},{"grids",Json::array()}});
    RandomStream rng(seed);
    auto blocked=blockedTeams(data,config);
    for (int i=0;i<3;++i) {
        auto club=clubFor(cup,rng,config,blocked);
        blocked.insert(str(club,"name"));
        cup["clubs"].push_back(std::move(club));
    }
    if (!junior) {
        const auto& drivers=data["market"]["drivers"];
        for (int i=2;i<count(drivers);++i) {
            const auto& d=item(drivers,i);
            cup["people"].push_back(personFor(str(d,"name"),config.nation(data["seed"].get<std::uint32_t>(),i),
                firstYear-integer(d,"age"),d["_pace"].as_number(),d["_scatter"].as_number(),d["_attack"].as_number(),i));
        }
    }
    for (int i=0;i<6;++i) {
        const auto uid=recruit(cup,rng,config,data,other,!junior);
        auto& club=item(cup["clubs"],i/2);
        club["members"].push_back(uid);
        club["contract"].push_back(integer(rng,1,3));
    }
    return cup;
}

void validateCup(const Json& cup,int countries,std::uint32_t seed,bool junior) {
    require(flag(cup,"junior")==junior && cup["seed"].get<std::uint32_t>()==(seed^(junior ? 93281u : 418383u)),
            "Support championship seed or class changed.");
    const auto& races=array(cup,"races");
    const auto& people=cup["people"];
    const auto& grids=cup["grids"];
    const int rounds=cupRounds(cup);
    require(in(integer(cup,"patron"),-1,2) && (junior || races.size()<=40),"Invalid support championship.");
    require(count(grids)==(static_cast<int>(races.size())+rounds-1)/rounds,"Invalid support championship grid history.");
    std::set<std::string> unique,proteges;
    for (const auto& person:people.as_array()) {
        const auto name=str(person,"name");
        require(label(name) && unique.insert(name).second,"Invalid or repeated cup driver name.");
        require(in(integer(person,"country"),0,countries-1) && integer(person,"born")>=1880 && integer(person,"market_id")>=-1,
                "Invalid driver licence in support championship.");
        require(in(integer(person,"wins"),0,integer(person,"podiums")) &&
                in(integer(person,"podiums"),0,integer(person,"starts")),"Invalid support championship driver record.");
        require(integer(person,"titles")>=0 && integer(person,"points")>=0 &&
                in(integer(person,"accidents"),0,integer(person,"starts")),"Invalid support championship honours.");
        for (const auto& [key,minimum,maximum]:{std::tuple{"skill",.8,1.1},std::tuple{"scatter",0.,.04},std::tuple{"attack",0.,1.}}) {
            const auto value=person[key].as_number();
            require(value>=minimum && value<=maximum,"Invalid support championship driver ability.");
        }
    }
    for (const auto& name:strings(cup["proteges"]))
        require(unique.contains(name) && proteges.insert(name).second,"Invalid junior sponsorship record.");
    const auto checkGrid=[&](const Json& clubs,bool current) {
        require(clubs.is_array() && clubs.size()==3,"A support championship needs three clubs.");
        std::set<std::string> teams;
        std::set<int> members;
        for (const auto& club:clubs.as_array()) {
            const auto name=str(club,"name");
            require(label(name,14) && teams.insert(name).second,"Invalid or repeated cup team name.");
            require(in(integer(club,"country"),0,countries-1) && integer(club,"titles")>=0 &&
                    label(str(club,"manager")) && label(str(club,"engineer")) && label(str(club,"partner")),"Invalid workshop record.");
            for (auto part:departments) require(in(integer(club,part),0,8),"Invalid workshop development.");
            for (const int uid:toFixed<int,2>(club["members"])) {
                require(in(uid,0,count(people)-1) && members.insert(uid).second,"Invalid or repeated cup driver.");
                require(!current || !junior || integer(item(people,uid),"market_id")<0,"A graduate cannot enter the junior series.");
            }
            for (const int years:toFixed<int,2>(club["contract"])) require(in(years,1,3),"Invalid workshop contract.");
        }
    };
    checkGrid(cup["clubs"],true);
    for (const auto& grid:grids.as_array()) checkGrid(grid,false);
    for (int i=0;i<static_cast<int>(races.size());++i) {
        const auto& race=races[static_cast<std::size_t>(i)];
        const auto& entries=item(grids,i/rounds);
        const auto order=toFixed<int>(race["order"]);
        auto sequence=order;
        std::ranges::sort(sequence);
        require(sequence==carOrder && integer(race,"year")==((junior ? firstYear : firstHeatYear)+i/rounds) &&
                race["seed"].get<std::uint32_t>()==cup["seed"].get<std::uint32_t>()+7103u*static_cast<unsigned>(i),
                "Invalid support championship meeting date, seed or classification.");
        require(names(people,entries)==race["names"] && teamNames(entries)==race["teams"],"Support entry differs from the opening books.");
        require(circuitStem(str(race,"track")) && race["clocks"].as_unsigned()>0 && integer(race,"contacts")>=0,
                "Invalid support championship race telemetry.");
        const auto times=readTimes(race["times"]);
        const auto laps=toFixed<int>(race["laps"]);
        const auto points=toFixed<int>(race["scores"]);
        for (int p=0;p<6;++p) {
            const auto k=static_cast<std::size_t>(order[static_cast<std::size_t>(p)]);
            require(in(laps[k],0,1) && points[k]==(times[k] ? standardPoints[static_cast<std::size_t>(p)] : 0),"Invalid support championship points.");
        }
        const auto& titles=race["titles"];
        if ((i+1)%rounds) require(titles.is_array() && titles.empty(),"Support championship title came before the final.");
        else require(titles.is_array() && titles.size()==2 && has(race["names"],titles.at(0)) && has(race["teams"],titles.at(1)),
                     "Invalid support championship title.");
    }
}

std::optional<SessionSpec> supportSession(const Json& data) {
    if (!data.contains("campaign")) return {};
    const auto& world=data["campaign"];
    const auto& s=season(data);
    const auto historical=!flag(world,"founded");
    const auto& cup=world[historical ? "past" : "academy"];
    const auto slot=cupSlot(cup);
    if (!historical && (cupYear(cup)!=year(data) || !flag(data["market"],"locked") ||
            count(s["records"])+1<juniorRounds[static_cast<std::size_t>(slot)])) return {};
    SessionSpec spec;
    spec.kind=historical ? SessionKind::Historical : SessionKind::Junior;
    spec.year=cupYear(cup);
    spec.round=slot;
    spec.seed=cupSeed(cup);
    spec.laps=1;
    spec.weather="random";
    spec.reliability="normal";
    spec.ironman=flag(world,"ironman");
    spec.rules=periodRules(firstYear);
    constexpr std::array historicalVenues{"Goldstone","Clementine","Villa","Mozarelli"};
    if (historical) spec.track=historicalVenues[static_cast<std::size_t>((spec.year+slot*2)%4)];
    else {
        const auto offset=juniorRounds[static_cast<std::size_t>(slot)]-1;
        spec.track=item(s["register"]["calendar"],offset).as_string();
        spec.layout=optional(s["register"],"layouts").value(spec.track,0);
    }
    const auto& people=cup["people"];
    const auto& clubs=cup["clubs"];
    for (int i=0;i<6;++i) {
        const auto& club=item(clubs,i/2);
        const auto uid=item(club["members"],i%2).get<int>();
        const auto& p=item(people,uid);
        auto& car=spec.grid[static_cast<std::size_t>(i)];
        car.uid=uid;
        car.team=i/2;
        car.carNumber=7+i;
        car.modelSlot=i;
        car.nation=integer(p,"country");
        car.name=str(p,"name");
        car.teamName=str(club,"name");
        car.pace=p["skill"].as_number();
        car.scatter=p["scatter"].as_number();
        car.attack=p["attack"].as_number();
        car.design=stockDesign(integer(club,"engine"),integer(club,"chassis"),integer(club,"reliability"));
        car.learning=optional(memories(data),car.name);
        car.powerScale=historical ? .72+.014*(spec.year-firstHeatYear) : .76;
        constexpr std::array<Colours,3> colours{{{15,84,76},{175,54,29},{33,79,148}}};
        car.paint=colours[static_cast<std::size_t>(car.team)];
    }
    spec.checkpoint=optional(world,"interruption");
    return spec;
}

void finishSupport(Json& data,const SessionSpec& spec,const Classification& result) {
    const bool historical=spec.kind==SessionKind::Historical;
    auto& world=data["campaign"];
    auto& cup=world[historical ? "past" : "academy"];
    const auto& other=world[historical ? "academy" : "past"];
    const auto config=Config(world["config"]);
    require(result.clocks>0 && result.contacts>=0,"A support heat needs completed simulation telemetry.");
    const RaceRecord classification{spec.track,spec.seed,result,{}};
    classification.validate(spec.track,spec.seed,1);
    auto& clubs=cup["clubs"];
    auto& people=cup["people"];
    if (!cupSlot(cup)) cup["grids"].push_back(clubs);
    auto scores=Json::array();
    auto namesList=names(people,clubs);
    auto teamsList=teamNames(clubs);
    const auto members=active(clubs);
    const auto winner=classification.winner();
    for (int i=0;i<6;++i) {
        const auto k=static_cast<std::size_t>(i);
        const auto score=classification.points(i);
        const bool finished=result.finish[k].has_value();
        auto& person=item(people,members[k]);
        auto& club=item(clubs,i/2);
        const auto name=str(person,"name");
        scores.push_back(score);
        add(person,"starts",1);
        person["last_team"]=club["name"];
        add(person,"accidents",!finished ? 1 : 0);
        add(person,"wins",winner==i ? 1 : 0);
        add(person,"points",score);
        add(person,"podiums",finished && classification.position(i)<3 ? 1 : 0);
        if (!historical) {
            const bool sponsored=integer(cup,"patron")==i/2;
            person["skill"]=std::min(.988,person["skill"].as_number()+(finished ? .003 : .0005)+(sponsored ? .001 : 0.));
            if (sponsored && !has(cup["proteges"],name)) cup["proteges"].push_back(name);
        }
        add(club,"cash",score);
        if (!result.learning[k].is_null()) world["memories"][name]=result.learning[k];
    }
    for (int i=0;i<3;++i) add(item(clubs,i),"cash",(integer(cup,"patron")==i ? 3 : 0)-9);
    auto& races=cup["races"];
    races.push_back(Json::object({{"year",spec.year},{"track",spec.track},{"names",std::move(namesList)},
        {"teams",std::move(teamsList)},{"order",toArray(result.order)},{"times",timesJson(result.finish)},
        {"scores",std::move(scores)},{"laps",toArray(result.laps)},{"clocks",result.clocks},{"seed",spec.seed},
        {"contacts",result.contacts},{"titles",Json::array()}}));
    world.as_object().erase("interruption");
    if (cupSlot(cup)) return;
    const auto ranks=rankedClubs(cup,spec.year);
    const auto table=cupStandings(cup,spec.year);
    const auto& title=table.front().first;
    for (const int uid:members) if (str(item(people,uid),"name")==title) add(item(people,uid),"titles",1);
    auto& champion=item(clubs,ranks.front());
    add(champion,"titles",1);
    add(champion,"cash",5);
    races.as_array().back()["titles"]=Json::array({title,champion["name"]});
    cup["news"].push_back(std::to_string(spec.year)+"   "+title+" wins the title. "+str(champion,"name")+" takes the team prize.");
    if (!cupDone(cup)) winterCup(data,cup,other,config,spec.year,ranks);
    else {
        transferLegacy(data,config);
        world["founded"]=true;
        openWorldSeason(data);
    }
}

void promoteChampion(Json& data) {
    auto& academy=data["campaign"]["academy"];
    const auto& races=array(academy,"races");
    if (races.empty() || integer(races.back(),"year")!=year(data)-1 || races.back()["titles"].empty()) return;
    const auto& champion=races.back()["titles"].at(0).as_string();
    auto& people=academy["people"].as_array();
    const auto prospect=std::ranges::find_if(people,[&](const Json& p) { return str(p,"name")==champion; });
    require(prospect!=people.end(),"Junior champion is missing from the licence register.");
    if (integer(*prospect,"market_id")>=0) return;
    auto& drivers=data["market"]["drivers"];
    const auto uid=count(drivers);
    const auto shortName=surname(champion);
    for (const auto& d:drivers.as_array()) require(str(d,"name")!=champion &&
        (flag(d,"retired") || surname(str(d,"name"))!=shortName),"Junior champion conflicts with the GP1 register.");
    drivers.push_back(newDriver(uid,champion,std::max(18,year(data)-integer(*prospect,"born")),20,
                               (*prospect)["skill"].as_number(),(*prospect)["scatter"].as_number(),(*prospect)["attack"].as_number()));
    (*prospect)["market_id"]=uid;
    const auto news=std::to_string(year(data))+"   "+champion+" graduates to GP1. Available in the driver market.";
    academy["news"].push_back(news);
    note(data,news);
}

} // namespace df::career::detail
