#include "federation_internal.hpp"
#include "live.hpp"
#include <iomanip>
#include <locale>
#include <sstream>

namespace df::federation {
using namespace career;
using namespace detail;

namespace {

const Json* latest(const Json& data,int driver) {
    const auto& cases=array(safety(data),"cases");
    const auto found=std::find_if(cases.rbegin(),cases.rend(),[&](const Json& row) {
        return integer(row,"driver")==driver && integer(row["report"],"medical")!=0;
    });
    return found==cases.rend() ? nullptr : &*found;
}

bool adapted(const Json& data,int driver) {
    return std::ranges::any_of(array(safety(data),"cases"),[&](const Json& row) {
        return integer(row,"driver")==driver && integer(row["report"],"medical")==3;
    });
}

int facilities(const Json& data,std::string_view track) {
    const auto& venues=data["campaign"]["venues"]["operators"];
    const auto* venue=venues.find(track);
    if (!venue) return 0;
    const int works=season(data)["register"]["layouts"].value(track,0);
    return std::min(3,integer(*venue,"facilities")+((works&1)!=0)+((works&2)!=0));
}

std::string secondsLabel(double seconds,int digits) {
    std::ostringstream text;
    text.imbue(std::locale::classic());
    text << std::fixed << std::setprecision(digits) << seconds;
    return text.str();
}

std::string dateLabel(int year,int round) { return std::to_string(year)+" "+office::detail::roundTag(round); }

bool reserveEligible(const Json& data,const Json& person) {
    const auto uid=integer(person,"id");
    return !flag(person,"retired") && existingSeat(data["market"],uid)<0 && medicallyFit(data,uid) &&
        !has(data["campaign"]["contracts"]["substitutes"],uid);
}

void validateReport(const Json& report) {
    const auto speed=report["speed"].as_number(), severity=report["severity"].as_number();
    require(in(integer(report,"car"),0,5) && report["when"].as_number()>=0 && speed>=15 &&
            severity>=0 && severity<=1.35 && label(report["site"].as_string(),32) &&
            in(integer(report,"medical"),0,static_cast<int>(medical.size())-1) && in(integer(report,"recovery"),0,360),
            "Invalid impact report.");
}

std::set<int> driverList(const Json& values) {
    std::set<int> result;
    for (const auto& value:values.as_array()) {
        const int i=value.get<int>();
        require(in(i,0,5) && result.insert(i).second,"Invalid race control list.");
    }
    return result;
}

void inspectVenue(Json& data,std::string_view name,double severity) {
    if (severity<=0) return;
    auto& venue=data["campaign"]["venues"]["operators"].at(name);
    const auto mandate=integer(venue,"mandate");
    const auto observation=std::max(1,roundEven(severity*100));
    venue["mandate"]=std::min(100,std::max(mandate,observation)+std::min(12,mandate/5));
    add(venue,"incidents",1);
    venue["report_year"]=year(data);
    venue["news"]="UBV investigation   safety penalty "+venue["mandate"].dump()+".";
    note(data,office::detail::display(std::string(name))+" under investigation   UBV orders circuit works");
}

} // namespace

std::string medicalSummary(const Json& data,int driver) {
    if (!data.contains("campaign")) return "Cleared";
    const auto* entry=latest(data,driver);
    if (!entry) return "Cleared";
    const auto kind=static_cast<std::size_t>(integer((*entry)["report"],"medical"));
    const auto duration=absence.at(kind);
    if (duration<0) return std::string(medical.at(kind));
    const auto remaining=integer(*entry,"date")+duration-date(data);
    if (remaining>0) return std::string(medical.at(kind))+"   /   out for "+std::to_string(remaining)+" GP";
    return adapted(data,driver) ? "Cleared with adapted controls" : "Cleared to return";
}

std::string sponsorSafety(Career& book) {
    std::string message;
    book.mutate([&](Json& data) {
        editable(data);
        auto& safetyBook=safety(data);
        const auto now=year(data);
        require(count(season(data)["records"])<seasonRounds && !has(safetyBook["funded"],now),
                "Support one investigation programme per season, between weekends.");
        office::detail::draw(data,12,"Accident research grant");
        safetyBook["funded"].push_back(now);
        add(safetyBook,"research",1);
        add(safetyBook,"credits",1);
        message="Independent safety research funded. Protection level "+std::to_string(currentRules(data).safety)+".";
    });
    return message;
}

void nominateReserve(Career& book,int seat,int driver) {
    book.mutate([&](Json& data) {
        editable(data);
        require(flag(data["market"],"locked") && count(season(data)["records"])<seasonRounds && in(seat,0,1),
                "A reserve can be nominated between registered weekends.");
        const auto& market=data["market"];
        require(!medicallyFit(data,integer(item(market["seats"],seat),"driver")) &&
                reserveEligible(data,item(market["drivers"],driver)),"Choose a fit reserve for a medically absent driver.");
        const auto& reg=season(data)["register"];
        auto filed=toFixed<int>(reg["filed"]["people"]);
        for (int car=0;car<6;++car)
            require(car==seat || item(reg["drivers"],filed.at(static_cast<std::size_t>(car))).get<int>()!=driver,
                    "This reserve is already on the entry sheet.");
        auto& world=data["campaign"];
        auto& reserve=safety(data)["reserve"];
        item(reserve,seat)=driver;
        const auto& current=world["invitation"];
        const auto kind=std::ranges::find(entryKinds,current["kind"].as_string());
        require(kind!=entryKinds.end(),"Invalid entry type.");
        fileInvitation(data,{static_cast<EntryKind>(kind-entryKinds.begin()),integer(current,"driver"),
            integer(current,"omitted"),str(current,"privateer"),flag(current,"supported")});
    });
}

Json safetySetup(const Json& data,const SessionSpec& session) {
    if (!data.contains("campaign")) return {};
    auto caution=Json::array();
    auto adaptations=Json::array();
    const auto today=date(data);
    const auto seed=data["seed"].get<std::uint32_t>();
    for (const auto& driver:session.grid) {
        const auto* injury=latest(data,driver.uid);
        const auto care=injury && today-integer(*injury,"date")-absence.at(integer((*injury)["report"],"medical"))<10 ? 10 : 0;
        caution.push_back(care+(seed^((static_cast<unsigned>(driver.uid)+1)*29))%36);
        adaptations.push_back(adapted(data,driver.uid));
    }
    return Json::object({{"safety",session.rules.safety},{"facilities",facilities(data,session.track)},
        {"caution",std::move(caution)},{"adapted",std::move(adaptations)}});
}

Json assess(std::size_t driver,double seconds,const Strike& strike,std::uint32_t roundSeed,int protection,int venue) {
    require(driver<gridSize && std::isfinite(seconds) && seconds>=0 && std::isfinite(strike.speed) && strike.speed>=15 &&
            std::isfinite(strike.slide) && in(protection,1,5) && in(venue,0,3),"Invalid major impact assessment.");
    RandomStream rng("doctor/"+std::to_string(roundSeed)+"/"+std::to_string(driver)+"/"+secondsLabel(seconds,5));
    const double energy=std::sqrt(strike.speed*strike.speed+.04*strike.slide*strike.slide);
    const double loading=strike.end==HitEnd::side ? 1.08 : strike.end==HitEnd::rear ? .90 : 1.;
    const double protectionFactor=1-.092*(protection-1)-.039*venue;
    const double exposure=energy*loading*protectionFactor*rng.uniform(.63,1.24);
    const int outcome=(exposure>=22)+(exposure>=29)+(exposure>=39)+(exposure>=45)+(exposure>=55);
    const double severity=strike.severity();
    const auto recovery=std::max(0.,strike.speed-15)*2.2+8*severity+7*outcome-venue*4;
    std::string site=strike.end==HitEnd::front ? "front" : strike.end==HitEnd::rear ? "rear" : "side";
    if (strike.side<0) site+=" left";
    if (strike.side>0) site+=" right";
    return Json::object({{"car",driver},{"when",seconds},{"speed",strike.speed},{"severity",severity},{"site",std::move(site)},
        {"medical",outcome},{"recovery",roundEven(std::clamp(recovery,4.,300.))}});
}

void replenishSafety(Json& data) {
    auto& market=data["market"];
    const auto& world=data["campaign"];
    int missing=0, vacant=0;
    for (int i=0;i<6;++i) {
        const auto& deal=item(market["seats"],i);
        if (deal.is_null()) vacant+=i<2;
        else missing+=!medicallyFit(data,integer(deal,"driver"));
    }
    int active=0, free=0;
    for (const auto& person:array(market,"drivers")) {
        active+=!flag(person,"retired");
        free+=reserveEligible(data,person);
    }
    const auto minimum=missing+2+vacant;
    RandomStream rng((data["seed"].as_unsigned()<<20)+static_cast<unsigned>(date(data))+402);
    while (free<minimum || active<12) {
        recruitTrainee(market,rng,world);
        ++free;
        ++active;
    }
    safety(data)["reinforcements"]=active-12;
}

void finishSafety(Json& data,const Classification& classification) {
    auto& book=safety(data);
    const auto today=date(data);
    const auto& current=season(data);
    const auto& reg=current["register"];
    const auto& race=current["records"].as_array().back();
    const auto& entry=race["entry"];
    auto& market=data["market"];
    for (const auto& caseRow:array(book,"cases")) {
        const auto condition=integer(caseRow["report"],"medical");
        if (!condition) continue;
        const auto duration=absence.at(static_cast<std::size_t>(condition));
        if (duration>=0 && integer(caseRow,"date")+duration==today)
            note(data,str(item(market["drivers"],integer(caseRow,"driver")),"name")+" cleared to return.");
    }
    const auto& control=optional(classification.archive,"raceControl");
    if (control.is_null()) return;
    const auto protection=control.value("protection",currentRules(data).safety);
    const auto& track=race["track"].as_string();
    const auto venue=control.value("facilities",facilities(data,track));
    require(in(protection,1,5) && in(venue,0,3),"Invalid track safety setup.");
    const auto round=count(current["records"]);
    const auto tag=dateLabel(year(data),round);
    const auto minutes=integer(control,"minutes"), disputes=integer(control,"disputes"), conceded=integer(control,"conceded");
    require(in(minutes,0,100000) && in(disputes,0,10000) && in(conceded,0,disputes),"Invalid race control counters.");
    const auto boycotts=driverList(control["boycotts"]), withdrawals=driverList(control["withdrawn"]);
    const auto& reasons=classification.reasons;
    for (int car:boycotts)
        require(!withdrawals.contains(car) && reasons.at(static_cast<std::size_t>(car))=="Boycott","Invalid boycott report.");
    for (int car:withdrawals) require(reasons.at(static_cast<std::size_t>(car))=="Withdrawn","Invalid withdrawal report.");
    add(book,"petitions",disputes);
    add(book,"minutes",minutes);
    add(book,"boycotts",static_cast<int>(boycotts.size()));
    add(book,"withdrawn",static_cast<int>(withdrawals.size()));
    add(book,"credits",conceded);
    textList(control["interventions"]);
    for (const auto& line:array(control,"interventions")) book["disruptions"].push_back(tag+"   "+line.as_string());
    for (int car:boycotts)
        book["disruptions"].push_back(tag+"   "+item(reg["names"],item(entry["people"],car).get<int>()).as_string()+" refused the restart.");
    const auto& reports=array(control,"reports");
    double severity=boycotts.empty() ? 0 : .3;
    double previous=-1;
    for (const auto& report:reports) {
        validateReport(report);
        const auto when=report["when"].as_number();
        require(when>=previous,"Impact reports are out of order.");
        previous=when;
        severity=std::max(severity,std::min(1.,.38*report["severity"].as_number()+integer(report,"medical")*.17));
    }
    inspectVenue(data,track,severity);
    for (const auto& report:reports) {
        const auto car=integer(report,"car"), condition=integer(report,"medical");
        const auto uid=item(reg["drivers"],item(entry["people"],car).get<int>()).get<int>();
        book["cases"].push_back(Json::object({{"driver",uid},{"date",today},{"venue",track},{"protection",protection},
            {"facilities",venue},{"report",report}}));
        auto& person=item(market["drivers"],uid);
        if (absence.at(static_cast<std::size_t>(condition))<0) person["retired"]=true;
        if (condition) note(data,tag+"   "+str(person,"name")+"   "+medicalSummary(data,uid));
        if (condition && item(entry["owners"],car).get<int>()==0)
            office::detail::draw(data,std::min(15,3*condition),"Medical support",true);
    }
    if (!reports.empty()) replenishSafety(data);
}

void detail::validateSafety(const Json& data) {
    const auto& book=safety(data);
    const auto drivers=count(data["market"]["drivers"]);
    const auto& cases=array(book,"cases");
    for (auto key:{"minutes","petitions","boycotts","withdrawn","reinforcements","research","credits","voted"})
        require(integer(book,key)>=0,"Invalid safety commission counters.");
    for (int reserve:toFixed<int,2>(book["reserve"]))
        require(in(reserve,-1,drivers-1),"Invalid reserve driver.");
    int last=firstYear-1;
    for (const auto& funded:array(book,"funded")) {
        const auto y=funded.get<int>();
        require(in(y,last+1,year(data)),"Invalid safety research ledger.");
        last=y;
    }
    int previous=0;
    for (const auto& entry:cases) {
        const auto today=integer(entry,"date"), uid=integer(entry,"driver");
        const auto& report=entry["report"];
        require(in(today,std::max(previous,1),date(data)) && in(uid,0,drivers-1) && in(integer(entry,"protection"),1,5) &&
                in(integer(entry,"facilities"),0,3),"Invalid accident report date or driver.");
        validateReport(report);
        const auto& season=seasonAt(data,firstYear+(today-1)/seasonRounds);
        const auto& record=item(season["records"],(today-1)%seasonRounds);
        const auto i=integer(report,"car");
        const auto slot=item(record["entry"]["people"],i).get<int>();
        const auto permanent=absence.at(static_cast<std::size_t>(integer(report,"medical")))<0;
        require(record["track"]==entry["venue"] && item(season["register"]["drivers"],slot).get<int>()==uid &&
                (!permanent || flag(item(data["market"]["drivers"],uid),"retired")),"The accident does not match the driver and round.");
        previous=today;
    }
    textList(book["disruptions"]);
    const auto& season=detail::season(data);
    if (flag(data["market"],"locked") && count(season["records"])<seasonRounds && present(season,"register")) {
        const auto& reg=season["register"];
        for (const auto& entry:array(reg["filed"],"people"))
            require(medicallyFit(data,item(reg["drivers"],entry.get<int>()).get<int>()),"A driver on medical leave is on the entry sheet.");
    }
}

} // namespace df::federation
