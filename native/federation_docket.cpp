#include "federation_internal.hpp"
#include "factory.hpp"
#include <cctype>

namespace df::federation {
using namespace career;
using namespace detail;

namespace {

enum Stage { provisional,hearing,appealable,final };
constexpr std::array<std::string_view,5> outcomes{
    "No infringement","Clarify rule","Race exclusion","Fine","Title exclusion"
};
constexpr auto noInfringement=outcomes[0], clarify=outcomes[1], raceExclusion=outcomes[2], fine=outcomes[3], titleExclusion=outcomes[4];

std::string roundLabel(int round) { return office::detail::roundTag(round); }

bool recordVerdict(std::string_view verdict) { return std::ranges::find(outcomes,verdict)!=outcomes.end(); }

bool knownGround(std::string_view ground) { return std::ranges::find(grounds,ground)!=grounds.end(); }

std::string_view verdict(const Json& docket,int evidence) {
    if (str(docket,"grounds")=="Copied drawings") return evidence>=82 ? titleExclusion : evidence>=50 ? fine : noInfringement;
    return evidence>=64 ? raceExclusion : evidence>=42 ? clarify : noInfringement;
}

std::string recordFinding(Json& data,const Json& docket,std::string ruling) {
    const auto& entrants=season(data)["register"]["teams"];
    auto message=std::to_string(year(data))+" "+roundLabel(integer(docket,"round"))+"   "+
        item(entrants,integer(docket,"team")).as_string()+"   /   "+ruling;
    tribunal(data)["findings"].push_back(message);
    note(data,message);
    return message;
}

std::set<int> excludedOwners(const Json& data,int year,int round,std::string_view ruling) {
    std::set<int> result;
    for (const auto& docket:array(tribunal(data),"cases"))
        if (integer(docket,"year")==year && (!round || integer(docket,"round")==round) && docket["ruling"].as_string()==ruling)
            result.insert(integer(docket,"team"));
    return result;
}

Json timingSheet(int year,int round,const Json& source) {
    const auto& best=source["fastest"];
    return Json::object({{"year",year},{"round",round},{"order",source["order"]},{"times",source["finish"]},
        {"reasons",source["reasons"]},{"fastest",best.is_null() ? Json(-1) : best.at(0)},
        {"lap",best.is_null() ? Json(0.) : best.at(1)}});
}

Json reclassify(Json race,const Json& original,const std::set<int>& excluded) {
    auto owners=toFixed<int>(race["entry"]["owners"]);
    auto out=[&](int car) { return excluded.contains(owners.at(static_cast<std::size_t>(car))); };
    auto order=toFixed<int>(original["order"]);
    std::ranges::stable_partition(order,[&](int car) { return !out(car); });
    race["order"]=toArray(order);
    race["finish"]=original["times"];
    race["reasons"]=original["reasons"];
    for (int car:order) if (out(car)) {
        item(race["finish"],car)=nullptr;
        item(race["reasons"],car)="Disqualified";
    }
    const auto best=integer(original,"fastest");
    race["fastest"]=best<0 || out(best) ? Json() : Json::array({best,original["lap"]});
    return race;
}

void validateTiming(const Json& season,const Json& race,int round) {
    RaceRecord::load(race).validate(item(season["register"]["calendar"],round-1).as_string(),
        roundSeed(season["seed"].get<std::uint32_t>(),round-1),integer(season,"laps"));
}

void amendClassification(Json& data,int round) {
    auto& current=season(data);
    auto& row=item(current["records"],round-1);
    const auto race=RaceRecord::load(row);
    const auto now=year(data);
    auto& sheets=tribunal(data)["sheets"];
    auto original=std::ranges::find_if(sheets.as_array(),[&](const Json& sheet) {
        return integer(sheet,"year")==now && integer(sheet,"round")==round;
    });
    if (original==sheets.as_array().end()) {
        sheets.push_back(timingSheet(now,round,row));
        original=sheets.as_array().end()-1;
    }
    auto amended=reclassify(row,*original,excludedOwners(data,now,round,raceExclusion));
    validateTiming(current,amended,round);
    if (amended==row) return;
    row=std::move(amended);
    factory::amendInnovation(data);
    const auto result=RaceRecord::load(row);
    const auto winner=result.winner();
    const auto& names=current["register"]["names"];
    const auto title=winner ? item(names,item(result.entry["people"],*winner).get<int>()).as_string() : "No winner";
    const auto tag=roundLabel(round);
    note(data,"Amended "+tag+"   "+title);
    auto& chassis=data["campaign"]["chassis"];
    const auto& frames=item(chassis["starts"],(now-firstYear)*seasonRounds+round-1);
    for (int car:race.result.order) {
        const auto i=static_cast<std::size_t>(car);
        if (race.position(car)==result.position(car) && race.result.finish[i]==result.result.finish[i]) continue;
        const auto status=result.result.finish[i] ? "P"+std::to_string(result.position(car)+1) : result.result.reasons[i];
        item(chassis["frames"],item(frames,car).get<int>())["changes"].push_back(
            std::to_string(now)+" "+tag+"   Amended result   "+status);
    }
}

void clarifyRule(Json& data,const Json& docket) {
    auto ground=str(docket,"grounds");
    std::ranges::transform(ground,ground.begin(),[](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    const auto round=integer(docket,"round");
    const auto& race=item(season(data)["records"],round-1);
    const auto& venues=data["campaign"]["config"]["venues"];
    const auto& device=docket["device"].as_string();
    const auto rule=device.empty() ? docket["grounds"].as_string()==grounds[1] ? measures[1] : measures[5] : measures.back();
    tableMotion(data,std::string(rule),roundLabel(round)+" hearing   "+ground+" wording disputed.",integer(venues,str(race,"track")),device);
}

void applyRuling(Json& data,Json& docket,std::string_view ruling) {
    const auto oldRuling=str(docket,"ruling");
    const auto team=integer(docket,"team");
    docket["ruling"]=ruling;
    if (ruling==raceExclusion || oldRuling==raceExclusion) amendClassification(data,integer(docket,"round"));
    auto& reg=season(data)["register"];
    reg["excluded"]=toArray(excludedOwners(data,year(data),0,titleExclusion));
    if (ruling==clarify) clarifyRule(data,docket);
    const int liability=ruling==fine ? 25 : ruling==titleExclusion ? 60 : 0;
    const int change=liability-integer(docket,"amount");
    if (team==0 && change>0) {
        office::detail::draw(data,change,"UBV fine",true);
        office::detail::goodwill(data,-8);
    } else if (team==0 && change<0) {
        office::detail::credit(data,-change,"UBV refund",false);
        office::detail::goodwill(data,5);
    } else if (team==1 || team==2) {
        add(item(data["campaign"]["treasury"]["companies"],team-1),"capital",-change);
    }
    docket["amount"]=liability;
    if (integer(docket,"stage")==final && docket["plaintiff"]==item(reg["teams"],0) && ruling!=noInfringement && ruling!=clarify)
        office::detail::credit(data,4,"Protest deposit returned",false);
}

Json makeDocket(int year,int round,std::string plaintiff,int team,std::string_view ground,
                int evidence,std::string remark,Stage stage,std::string device) {
    return Json::object({{"year",year},{"round",round},{"plaintiff",std::move(plaintiff)},{"team",team},{"grounds",ground},
        {"evidence",evidence},{"note",std::move(remark)},{"stage",static_cast<int>(stage)},{"ruling",""},{"initial",""},{"appeal",""},
        {"amount",0},{"device",std::move(device)}});
}

std::string holdHearing(Json& data,Json& docket) {
    require(integer(docket,"year")==year(data) && integer(docket,"stage")==hearing && !lockActive(data),
            "Wait for the classification before convening a hearing.");
    docket["stage"]=static_cast<int>(appealable);
    docket["initial"]=verdict(docket,integer(docket,"evidence"));
    applyRuling(data,docket,docket["initial"].as_string());
    return recordFinding(data,docket,str(docket,"ruling")+". Appeal before the next result.");
}

std::string holdAppeal(Json& data,Json& docket,bool independent) {
    require(integer(docket,"year")==year(data) && integer(docket,"stage")==appealable && !lockActive(data),
            "Only a current ruling can be appealed between weekends.");
    if (!independent) office::detail::draw(data,7,"Appeal panel");
    RandomStream rng("appeal/"+data["seed"].dump()+"/"+docket["year"].dump()+"/"+docket["round"].dump()+"/"+
                     docket["team"].dump()+"/"+str(docket,"grounds"));
    const int proof=std::clamp(integer(docket,"evidence")+integer(rng,-30,29),0,100);
    const auto outcome=verdict(docket,proof);
    docket["appeal"]=docket["ruling"].as_string()==outcome ? "Confirmed" : "Revised";
    docket["stage"]=static_cast<int>(final);
    applyRuling(data,docket,outcome);
    return recordFinding(data,docket,str(docket,"appeal")+" on appeal. "+str(docket,"ruling")+".");
}

std::string finalize(Json& data,Json& docket) {
    require(integer(docket,"year")==year(data) && integer(docket,"stage")==appealable && !lockActive(data),
            "Only a current ruling can be accepted between weekends.");
    const auto team=integer(docket,"team");
    const auto ruling=str(docket,"ruling");
    if (team && (ruling==raceExclusion || ruling==titleExclusion) && (year(data)+integer(docket,"round")+team)%3==1)
        return holdAppeal(data,docket,true);
    docket["stage"]=static_cast<int>(final);
    applyRuling(data,docket,ruling);
    return recordFinding(data,docket,"Final. "+ruling+".");
}

} // namespace

bool pending(const Json& data,int year,int round) {
    if (!data.contains("campaign")) return false;
    return std::ranges::any_of(array(tribunal(data),"cases"),[&](const Json& docket) {
        return integer(docket,"year")==year && integer(docket,"round")==round && integer(docket,"stage")<final;
    });
}

std::size_t lodge(Career& book,int team,std::string_view ground,bool previous) {
    std::size_t id=0;
    book.mutate([&](Json& data) {
        editable(data);
        require(flag(data["market"],"locked"),"Reach the entry office between rounds.");
        const auto& current=season(data);
        const auto& reg=current["register"];
        const int round=count(current["records"])+!previous;
        require(in(round,1,seasonRounds) && knownGround(ground),"Choose an available round and protest ground.");
        const auto& entry=previous ? item(current["records"],round-1)["entry"] : reg["filed"];
        require(team!=0 && has(entry["owners"],team),"Choose another entrant on this entry sheet.");
        const int now=year(data);
        const auto& plaintiff=item(reg["teams"],0).as_string();
        auto& cases=tribunal(data)["cases"];
        for (const auto& docket:cases.as_array())
            require(integer(docket,"year")!=now || integer(docket,"round")!=round || docket["plaintiff"].as_string()!=plaintiff,
                    "A protest is already on file for this round.");
        office::detail::draw(data,4,"Protest deposit");
        RandomStream rng("seal/"+data["seed"].dump()+"/"+std::to_string(now)+"/"+std::to_string(round)+"/"+std::to_string(team)+"/"+std::string(ground));
        int proof=integer(rng,14,85);
        auto device=leadingDevice(data,team);
        if (!device.empty() && (ground==grounds[0] || ground==grounds[2])) proof=std::min(95,proof+9);
        const auto remark=proof<38 ? "Seals and photographs are consistent." :
            proof<63 ? "The workshop drawing leaves the permitted tolerance unclear." :
            "A measurement falls outside the declaration. A second inspection is available.";
        id=cases.size();
        cases.push_back(makeDocket(now,round,plaintiff,team,ground,proof,remark,previous ? hearing : provisional,std::move(device)));
    });
    return id;
}

std::size_t investigate(Json& data,int team,int evidence,std::string remark,std::string device) {
    const auto& current=season(data);
    const auto& entrants=current["register"]["teams"];
    require(in(team,0,count(entrants)-1) && in(evidence,0,100) && label(remark,200),"Invalid evidence for an independent inquiry.");
    const auto classified=count(current["records"]);
    const auto id=tribunal(data)["cases"].size();
    tribunal(data)["cases"].push_back(makeDocket(year(data),std::max(1,classified),"UBV inspectors",team,grounds[3],
        evidence,remark,classified ? hearing : provisional,std::move(device)));
    note(data,"UBV inquiry   "+item(entrants,team).as_string()+"   /   "+remark);
    return id;
}

std::string hear(Career& book,std::size_t id) {
    std::string message;
    book.mutate([&](Json& data) {
        editable(data);
        message=holdHearing(data,tribunal(data)["cases"].at(id));
    });
    return message;
}

std::string appeal(Career& book,std::size_t id) {
    std::string message;
    book.mutate([&](Json& data) {
        editable(data);
        message=holdAppeal(data,tribunal(data)["cases"].at(id),false);
    });
    return message;
}

std::string confirm(Career& book,std::size_t id) {
    std::string message;
    book.mutate([&](Json& data) {
        editable(data);
        message=finalize(data,tribunal(data)["cases"].at(id));
    });
    return message;
}

void finishDocket(Json& data) {
    const int round=count(season(data)["records"]), now=year(data);
    for (auto& docket:tribunal(data)["cases"].as_array()) {
        if (integer(docket,"year")!=now) continue;
        const auto stage=integer(docket,"stage");
        const auto docketRound=integer(docket,"round");
        if (stage==provisional && docketRound==round) {
            docket["stage"]=static_cast<int>(hearing);
            recordFinding(data,docket,"Provisional. The stewards are ready for the hearing.");
        } else if (docketRound<round) {
            if (stage==hearing) holdHearing(data,docket);
            else if (stage==appealable) finalize(data,docket);
        }
    }
}

void settleDocket(Json& data) {
    const auto now=year(data);
    for (auto& docket:tribunal(data)["cases"].as_array()) {
        if (integer(docket,"year")!=now || integer(docket,"stage")==final) continue;
        if (integer(docket,"stage")==hearing) holdHearing(data,docket);
        finalize(data,docket);
    }
}

void detail::validateDocket(const Json& data) {
    const auto& t=tribunal(data);
    const auto now=year(data);
    const bool retired=flag(data["campaign"]["legacy"],"retired");
    std::set<std::pair<int,int>> sheetDates;
    for (const auto& docket:array(t,"cases")) {
        const int y=integer(docket,"year"), round=integer(docket,"round"), stage=integer(docket,"stage");
        const auto& season=seasonAt(data,y);
        const auto& records=season["records"];
        const auto& ruling=docket["ruling"].as_string();
        const auto& initial=docket["initial"].as_string();
        const auto& appeal=docket["appeal"].as_string();
        const auto& device=docket["device"].as_string();
        require(in(round,1,seasonRounds) && in(integer(docket,"team"),0,count(season["register"]["teams"])-1) &&
                in(stage,provisional,final) && (stage==final || (y==now && !retired)) &&
                (stage==provisional ? round==count(records)+1 : round<=count(records)),
                "Invalid docket date, stage or constructor.");
        require(knownGround(docket["grounds"].as_string()) && label(docket["note"].as_string(),200) &&
                label(docket["plaintiff"].as_string(),60) && in(integer(docket,"evidence"),0,100) &&
                in(integer(docket,"amount"),0,120) && (device.empty() || label(device,60)) &&
                (stage>=appealable ? recordVerdict(ruling) : ruling.empty()) &&
                (initial.empty() || recordVerdict(initial)) && (appeal.empty() || label(appeal,60)),
                "Invalid tribunal ruling or evidence.");
    }
    for (const auto& sheet:array(t,"sheets")) {
        const int y=integer(sheet,"year"), round=integer(sheet,"round"), best=integer(sheet,"fastest");
        const auto& season=seasonAt(data,y);
        require(in(round,1,count(season["records"])) && sheetDates.emplace(y,round).second &&
                in(best,-1,5) && (best==-1 ? sheet["lap"].as_number()==0 : sheet["lap"].as_number()>0),
                "Invalid original timing sheet.");
        const auto& official=item(season["records"],round-1);
        const auto raw=reclassify(official,sheet,{});
        validateTiming(season,raw,round);
        const auto amended=reclassify(raw,sheet,excludedOwners(data,y,round,raceExclusion));
        require(amended==official,"The official classification disagrees with the original timing sheet.");
    }
    for (const auto& docket:array(t,"cases"))
        if (docket["ruling"].as_string()==raceExclusion)
            require(sheetDates.contains({integer(docket,"year"),integer(docket,"round")}),"A race exclusion needs an original timing sheet.");
    textList(t["findings"]);
}

} // namespace df::federation
