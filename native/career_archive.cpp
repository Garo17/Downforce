#include "career_internal.hpp"
#include <tuple>

namespace df::career {
namespace detail {
namespace {

std::string date(const Json& data) {
    const auto n=count(season(data)["records"]);
    return std::to_string(year(data))+" R"+(n<10 ? "0" : "")+std::to_string(n);
}

std::string serial(const Json& frame) {
    const auto y=integer(frame,"year")%100;
    const auto n=integer(frame,"number");
    return "GP"+std::string(y<10 ? "0" : "")+std::to_string(y)+"-"+(n<10 ? "00" : n<100 ? "0" : "")+std::to_string(n);
}

int buildFrame(Json& data,int team,std::string owner={}) {
    auto& frames=data["campaign"]["chassis"]["frames"];
    const auto& reg=season(data)["register"];
    const auto factory=item(data["teams"],team).as_string();
    if (owner.empty()) owner=factory;
    const auto& design=item(data["designs"],team);
    const auto chassis=integer(design,"chassis");
    const auto frame=count(frames);
    frames.push_back(Json::object({{"number",frame+1},{"year",year(data)},{"factory",factory},{"owner",owner},
        {"power",440+8*integer(design,"engine")},{"mass",600-4*chassis},{"grip",1000+6*chassis},
        {"wear",100-7*integer(design,"reliability")},{"paint",item(reg["colours"],team)},{"condition",100},{"alias",""},
        {"changes",Json::array({std::to_string(year(data))+"   Built by "+factory+" for "+owner})},
        {"engine",nullptr},{"invention",-1},{"wing",Json::object({{"stage",0},{"front",0},{"rear",0},{"quality",100}})},
        {"floor",nullptr}}));
    return frame;
}

std::string extraKey(const Json& reg,const Json& entry) {
    const auto kind=str(entry,"kind");
    if (kind=="Regular") return {};
    const int owner=item(entry["owners"],5).get<int>();
    return owner<3 ? "Works "+std::to_string(owner) : item(reg["teams"],owner).as_string();
}

Json motorSupply(const Json& data,int team) {
    const auto& world=data["campaign"];
    const auto& owners=world["motors"];
    const int source=team && integer(owners,"customer")==team ? 0 : team;
    const auto rule=currentRules(data);
    const std::array turbo{flag(data,"turbo"),rule.turboAllowed,in(rule.year,1982,1986)};
    const auto engine=present(data,"suppliers") ? item(data["suppliers"],source) : Json();
    const auto name=engine.is_null() ? item(data["teams"],source).as_string()+" standard" : engine.as_string();
    return Json::object({{"year",rule.year},{"source",source},{"turbo",turbo[static_cast<std::size_t>(source)]},
        {"supplier",engine},{"name",name},{"wear",1.}});
}

Json frameFloor(const Json& data,int car,int team) {
    const auto law=currentRules(data);
    if (!in(law.year,1977,1983)) return {};
    const auto& setup=optional(data,"ground");
    const auto active=team==0 ? setup.value("tunnels",false) : team==1 ? law.tunnelsAllowed : in(law.year,1979,1982);
    const auto ride=team==0 && active ? item(setup["ride"],car%2).get<int>() : 1;
    return Json::object({{"year",law.year},{"active",active},{"ride",ride}});
}

void reduceCondition(Json& frame,int loss,int owner,std::string_view tag) {
    frame["condition"]=std::max(15,integer(frame,"condition")-loss);
    if (integer(frame,"condition")<55 && owner!=0) {
        frame["condition"]=95;
        frame["changes"].push_back(std::string(tag)+"   "+str(frame,"owner")+" rebuilds "+serial(frame)+".");
    }
}

} // namespace

void openChassisArchive(Json& data) {
    auto& garage=data["campaign"]["chassis"];
    garage["fleet"]=Json::array();
    for (int car=0;car<6;++car) garage["fleet"].push_back(buildFrame(data,car/2));
    garage["supplied"]=Json::array();
    garage["deliveries"]=0;
    auto& loans=garage["delivered"].as_object();
    for (auto next=loans.begin();next!=loans.end();) {
        auto& frame=item(garage["frames"],next->second.get<int>());
        if (next->first.starts_with("Works ") || year(data)-integer(frame,"year")>=4) {
            frame["changes"].push_back(std::to_string(year(data))+"   Withdrawn from competition by "+str(frame,"owner")+".");
            next=loans.erase(next);
        } else ++next;
    }
}

void archivedChassisSetup(const Json& data,SessionSpec& spec) {
    const auto& garage=data["campaign"]["chassis"];
    if (count(garage["fleet"])!=6) return;
    const auto& reg=season(data)["register"];
    const auto key=extraKey(reg,spec.entry);
    auto frames=toFixed<int>(garage["fleet"]);
    if (!key.empty()) frames[5]=garage["delivered"].value(key,-1);
    auto condition=Json::array(), sources=Json::array();
    for (std::size_t i=0;i<gridSize;++i) {
        const auto frame=frames[i];
        condition.push_back(frame<0 ? 100 : integer(item(garage["frames"],frame),"condition"));
        sources.push_back(motorSupply(data,std::min(2,spec.grid[i].team))["source"]);
    }
    spec.setup["condition"]=std::move(condition);
    spec.setup["engine_sources"]=std::move(sources);
    const auto kind=str(spec.entry,"kind");
    spec.setup["entrant"]=kind;
    if (kind=="Guest" || kind=="Factory") spec.setup["works_chassis"]=2*spec.grid[5].team;
    if ((kind=="Customer" || kind=="Local") && frames[5]>=0) {
        const auto& frame=item(garage["frames"],frames[5]);
        auto supply=frame["engine"];
        const auto compatible=!supply.is_null() && (flag(supply,"turbo") ? spec.rules.turboAllowed :
            !spec.rules.turboRequired && periodRules(integer(supply,"year")).naturallyAspiratedLitres<=spec.rules.naturallyAspiratedLitres);
        auto power=integer(frame,"power");
        if (!compatible) {
            supply=motorSupply(data,2);
            power=440+8*integer(item(data["designs"],integer(supply,"source")),"engine");
        }
        auto wing=frame["wing"];
        if (spec.rules.lowWingMounts && in(integer(wing,"stage"),1,2)) wing["stage"]=3;
        spec.setup["customer"]=Json::array({power,frame["mass"],frame["grip"],frame["wear"]});
        spec.setup["customer_engine"]=supply;
        spec.setup["customer_wing"]=wing;
        auto floor=frameFloor(data,5,2);
        if (!floor.is_null()) {
            const auto retained=spec.rules.tunnelsAllowed && present(frame,"floor") && flag(frame["floor"],"active");
            floor["active"]=retained;
            floor["ride"]=retained ? frame["floor"]["ride"] : Json(1);
        }
        spec.setup["customer_floor"]=floor;
        spec.setup["engine_sources"].at(5)=supply["source"];
    }
}

void recordChassis(Json& data,const RaceRecord& result,const Classification& classification,Json& archive) {
    auto& garage=data["campaign"]["chassis"];
    if (count(garage["fleet"])!=6) openChassisArchive(data);
    auto frames=garage["fleet"];
    const auto& reg=season(data)["register"];
    const auto key=extraKey(reg,result.entry);
    if (!key.empty()) {
        auto& delivered=garage["delivered"];
        if (!delivered.contains(key)) {
            const auto owner=item(result.entry["owners"],5).get<int>();
            delivered[key]=buildFrame(data,std::min(2,owner),item(reg["teams"],owner).as_string());
        }
        frames.at(5)=delivered[key];
    }
    garage["starts"].push_back(frames);
    auto engines=Json::array();
    const auto tag=date(data);
    const auto& sheets=optional(archive,"buildSheets");
    const auto& damage=optional(archive,"carDamage");
    const auto& supplies=optional(archive,"engineSupplies");
    const auto& inventions=optional(archive,"inventionIds");
    const auto& wings=optional(archive,"buildWings");
    const auto& floors=optional(archive,"buildFloors");
    if (!wings.is_null()) require(wings.is_array() && wings.size()==gridSize,"Expected six wing records.");
    if (!floors.is_null()) require(floors.is_array() && floors.size()==gridSize,"Expected six floor records.");
    if (!inventions.is_null()) require(inventions.is_array() && inventions.size()==gridSize,"Expected six invention records.");
    if (!sheets.is_null()) require(sheets.is_array() && sheets.size()==gridSize,"Expected six build sheets.");
    if (!damage.is_null()) require(damage.is_array() && damage.size()==gridSize,"Expected six damage assessments.");
    if (!supplies.is_null()) require(supplies.is_array() && supplies.size()==gridSize,"Expected six engine supplies.");
    for (int i=0;i<6;++i) {
        const auto car=static_cast<std::size_t>(i);
        auto& frame=item(garage["frames"],item(frames,i).get<int>());
        const auto owner=item(result.entry["owners"],i).get<int>();
        const auto team=std::min(2,owner);
        const auto& marks=item(data["designs"],team);
        const auto bought=i==5 && owner>=3 && present(frame,"engine");
        if (!bought) {
            frame["engine"]=motorSupply(data,team);
            const auto source=integer(frame["engine"],"source");
            const auto& powerDesign=item(data["designs"],source);
            const auto chassis=integer(marks,"chassis");
            frame["power"]=440+8*integer(powerDesign,"engine");
            frame["mass"]=600-4*chassis;
            frame["grip"]=1000+6*chassis;
            frame["wear"]=100-7*integer(marks,"reliability");
            frame["wing"]=item(data["aero"]["wings"],i==5 && team<2 ? 2*team : i);
            frame["floor"]=frameFloor(data,i,team);
        }
        if (!sheets.is_null()) {
            const auto build=toFixed<int,4>(item(sheets,i));
            require(in(build[0],180,1500) && in(build[1],250,1000) && in(build[2],450,2000) && in(build[3],5,500),
                    "Invalid build sheet values.");
            frame["power"]=build[0];
            frame["mass"]=build[1];
            frame["grip"]=build[2];
            frame["wear"]=build[3];
        }
        if (!supplies.is_null()) frame["engine"]=item(supplies,i);
        if (!wings.is_null()) frame["wing"]=item(wings,i);
        if (!floors.is_null()) frame["floor"]=item(floors,i);
        if (!inventions.is_null()) {
            const int index=item(inventions,i).get<int>();
            require(index==-1 || (index>=0 && index<count(data["campaign"]["innovation"]["patents"])),"Invalid chassis invention.");
            frame["invention"]=index;
        }
        const auto name=str(frame["engine"],"name");
        require(label(name,72),"Invalid archive engine name.");
        engines.push_back(name);
        const auto& driver=item(reg["names"],item(result.entry["people"],i).get<int>()).as_string();
        const auto finished=classification.finish[car].has_value();
        auto state=finished ? "P"+std::to_string(1+result.position(i)) : classification.reasons[car];
        if (state.empty()) state="Out";
        frame["changes"].push_back(tag+"   "+item(reg["teams"],owner).as_string()+"   "+driver+"   "+state);
        const auto wear=damage.is_null() ? 0. : damage.at(car).as_number();
        require(wear>=0 && wear<=1000,"Invalid chassis damage assessment.");
        reduceCondition(frame,1+classification.laps[car]/24+7*!finished+roundEven(4*wear),owner,tag);
    }
    if (!archive.contains("engines")) archive["engines"]=std::move(engines);
    for (const auto& engine:toFixed<std::string>(archive["engines"])) require(label(engine,72),"Invalid archive engine name.");
    if (present(archive,"exposures")) require(archive["exposures"].is_array() &&
        (archive["exposures"].empty() || archive["exposures"].size()==gridSize),"Expected six archive exposures.");
}

} // namespace detail

namespace {
using namespace detail;

Start mainStart(const Career& career,const Json& s,int y,int round,int car) {
    const auto& entry=item(s["records"],round);
    const auto record=RaceRecord::load(entry);
    const auto driver=record.entry.is_null() ? car : item(record.entry["people"],car).get<int>();
    const auto team=record.entry.is_null() ? car/2 : item(record.entry["owners"],car).get<int>();
    const auto carIndex=static_cast<std::size_t>(car);
    Start start;
    start.year=y;
    start.round=round;
    start.carNumber=car+7;
    start.position=record.position(car)+1;
    start.laps=record.result.laps[carIndex];
    start.track=record.track;
    start.driver=career.names(y).at(static_cast<std::size_t>(driver));
    start.team=career.teams(y).at(static_cast<std::size_t>(team));
    start.reason=record.result.reasons[carIndex];
    start.finish=record.result.finish[carIndex];
    const auto& frames=optional(optional(career.campaign(),"chassis"),"starts");
    const auto index=(y-firstYear)*seasonRounds+round;
    if (frames.is_array() && in(index,0,count(frames)-1)) start.frame=item(item(frames,index),car).get<int>();
    return start;
}

} // namespace

std::optional<Start> Career::lastStart(int driver) const {
    require(mode()!=Mode::Championship && in(driver,0,count(data_["market"]["drivers"])-1),"Unknown driver.");
    const auto name=str(item(data_["market"]["drivers"],driver),"name");
    std::optional<Start> latest;
    for (int y=year();y>=firstYear && !latest;--y) {
        const auto& s=season(y);
        const auto& races=s["records"];
        for (int i=count(races)-1;i>=0 && !latest;--i) {
            const auto& result=item(races,i);
            if (!present(result,"entry")) {
                const auto drivers=names(y);
                const auto found=std::ranges::find(drivers,name);
                if (found!=drivers.end()) latest=mainStart(*this,s,y,i,static_cast<int>(found-drivers.begin()));
            } else for (int car=0;car<6;++car) {
                const auto& reg=s["register"];
                const auto uid=item(reg["drivers"],item(result["entry"]["people"],car).get<int>()).get<int>();
                if (uid==driver) {
                    latest=mainStart(*this,s,y,i,car);
                    break;
                }
            }
        }
    }
    if (mode()!=Mode::GP1) return latest;
    for (const auto& [cup,kind,rounds]:{std::tuple{"academy",SessionKind::Junior,3},std::tuple{"past",SessionKind::Historical,2}}) {
        const auto& races=campaign()[cup]["races"];
        for (int i=count(races)-1;i>=0;--i) {
            const auto& race=item(races,i);
            const auto y=integer(race,"year");
            if (latest && latest->year>=y) break;
            const auto names=strings(race["names"]);
            const auto found=std::ranges::find(names,name);
            if (found==names.end()) continue;
            const auto car=static_cast<int>(found-names.begin());
            const auto order=toFixed<int>(race["order"]);
            const auto time=readTimes(race["times"])[static_cast<std::size_t>(car)];
            latest=Start{kind,y,i%rounds,car+7,1+static_cast<int>(std::ranges::find(order,car)-order.begin()),
                item(race["laps"],car).get<int>(),str(race,"track"),name,item(race["teams"],car/2).as_string(),time ? "" : "Retired",time,{}};
            break;
        }
    }
    return latest;
}

std::array<int,7> Retrospective::progress() const {
    return {independentTitles,engineWins,static_cast<int>(graduates.size()),protection,bestIndependentRun,wins,firsts};
}

Retrospective Career::retrospective() const {
    require(mode()==Mode::GP1,"The retrospective belongs to a GP1 campaign.");
    const auto& world=campaign();
    const auto& legacy=world["legacy"];
    Retrospective review;
    int independent=0;
    for (int y=firstYear;y<=year();++y) {
        const auto& s=season(y);
        const auto& races=s["records"];
        review.rounds+=count(races);
        const auto ownEngine=has(legacy["own_engine"],y) || (y==year() && str(world["motors"],"mode")=="In-house");
        for (int i=0;i<count(races);++i) {
            const auto record=RaceRecord::load(item(races,i));
            const auto owners=toFixed<int>(record.entry["owners"]);
            if (const auto pole=record.pole()) review.poles+=owners[static_cast<std::size_t>(*pole)]==0;
            for (std::size_t p=0;p<3;++p) {
                const auto car=static_cast<std::size_t>(record.result.order[p]);
                review.podiums+=owners[car]==0 && record.result.finish[car].has_value();
            }
            if (const auto winner=record.winner();winner && owners[static_cast<std::size_t>(*winner)]==0) {
                ++review.wins;
                review.engineWins+=ownEngine;
                if (!review.firstWin) review.firstWin=mainStart(*this,s,y,i,*winner);
            }
        }
        if (count(races)<seasonRounds) continue;
        ++review.seasons;
        const auto ownership=item(legacy["holdings"],y-firstYear).get<int>()>50;
        independent=ownership ? independent+1 : 0;
        review.bestIndependentRun=std::max(review.bestIndependentRun,independent);
        const auto table=standings(true,{},y);
        const auto position=1+static_cast<int>(std::ranges::find(table,0,&Standing::index)-table.begin());
        review.positions.push_back(position);
        if (position==1) {
            review.constructorTitles.push_back(y);
            review.independentTitles+=ownership;
        }
        const auto champion=standings(false,{},y).front();
        const auto racedForUs=std::ranges::any_of(races.as_array(),[&](const Json& race) {
            for (int car=0;car<6;++car) if (item(race["entry"]["owners"],car).get<int>()==0 &&
                item(race["entry"]["people"],car).get<int>()==champion.index) return true;
            return false;
        });
        if (racedForUs) {
            review.driverTitles.push_back(champion.name);
            if (has(world["academy"]["proteges"],champion.name) && std::ranges::find(review.graduates,champion.name)==review.graduates.end())
                review.graduates.push_back(champion.name);
        }
    }
    const auto team=item(data_["teams"],0).as_string();
    for (const auto& patent:array(world["innovation"],"patents")) if (str(patent,"developer")==team) {
        ++review.patents;
        review.firsts+=flag(patent,"first");
        review.winningDesigns+=integer(patent,"wins")>0;
    }
    review.protection=integer(world["safety"],"credits");
    for (const auto& motion:array(world["federation"],"motions"))
        review.support+=flag(motion,"carried") && integer(motion,"vote")>0 && str(motion,"rule")=="Crash protection";
    for (const auto& incident:array(world["safety"],"cases")) if (integer(incident["report"],"medical")) {
        const auto absolute=integer(incident,"date")-1;
        const auto& race=item(season(firstYear+absolute/seasonRounds)["records"],absolute%seasonRounds);
        review.injuries+=item(race["entry"]["owners"],integer(incident["report"],"car")).get<int>()==0;
    }
    const auto& bank=world["treasury"];
    review.cash=funds()-due()+integer(bank,"reserve")-integer(bank,"debt")-integer(bank,"arrears");
    for (const auto& caseFile:array(world["tribunal"],"cases")) review.pendingCases+=integer(caseFile,"stage")<3;
    return review;
}

} // namespace df::career
