#include "career_internal.hpp"
#include "factory.hpp"
#include "federation.hpp"

namespace df::career {

EraRules periodRules(int year,int completedRounds) {
    detail::require(detail::in(year,firstYear,9999) && detail::in(completedRounds,0,12),"Year or round outside GP1 calendar.");
    const auto era=std::min(year,lastHistoricalYear);
    EraRules rule;
    rule.year=era;
    rule.turboAllowed=detail::in(era,1977,1988);
    rule.turboRequired=era==1986;
    rule.refuelling=!detail::in(era,1984,1993);
    rule.naturallyAspiratedLitres=detail::in(era,1987,1994) ? 3.5 : 3.0;
    if (detail::in(era,1984,1985)) rule.fuelLitres=220;
    if (detail::in(era,1986,1987)) rule.fuelLitres=195;
    if (era==1988) rule.fuelLitres=150;
    if (era==1987) rule.manifoldBar=4.;
    if (era==1988) rule.manifoldBar=2.5;
    rule.tunnelsAllowed=detail::in(era,1977,1982);
    rule.lowWingMounts=era>1969 || (era==1969 && completedRounds>=2);
    rule.minimumRideMm=era==1981 ? 60 : 12;
    return rule;
}

std::optional<int> EraRules::tank(bool turbo) const { return year==1988 && !turbo ? std::nullopt : fuelLitres; }

namespace detail {
namespace {

constexpr std::array<std::string_view,6> baselineNames{
    "Kit Arden","Luca Bellini","Enzo Valli","Otto Rehm","Marc Duret","Yves Perrin"
};
constexpr std::array baselinePace{.977,.969,.986,.941,.965,.953};
constexpr std::array baselineScatter{.012,.018,.020,.009,.013,.023};
constexpr std::array baselineAttack{.65,.76,.84,.38,.54,.73};

Json wing(int stage=0,int quality=100,int rear=2) {
    return Json::object({{"stage",stage},{"front",stage>=2 ? 2 : 0},{"rear",stage ? rear : 0},{"quality",quality}});
}

int designSkill(const Json& office,int part) {
    const auto designer=toFixed<int,4>(office["designer"]["ratings"]);
    const auto director=toFixed<int,4>(office["director"]["ratings"]);
    return roundEven(.55*designer[static_cast<std::size_t>(part)]+.18*director[2]+
                     .12*integer(office["designer"],"experience")+.15*integer(office,"cohesion"));
}

void completeOffice(Json& office) {
    const auto leadership=toFixed<int,4>(office["director"]["ratings"])[3];
    office["cohesion"]=std::min(100,integer(office,"cohesion")+2+leadership/20);
    for (auto role:{"director","designer"}) {
        auto& person=office[role];
        person["experience"]=std::min(100,integer(person,"experience")+1);
        add(person,"projects",1);
    }
}

void developWings(Json& data,int n) {
    const auto y=year(data);
    if (y<1968 || n==seasonRounds) return;
    auto& aero=data["aero"];
    auto& wings=aero["wings"];
    const auto& first=aero["first"];
    const auto& inventions=optional(optional(data,"campaign"),"innovation");
    const auto& pioneers=optional(inventions,"wing_pioneers");
    const auto low=periodRules(y,n).lowWingMounts;
    for (int team=1;team<3;++team) {
        if (data.contains("campaign") && first.is_null() && (!pioneers.is_array() || !has(pioneers,team))) continue;
        RandomStream rng(data["seed"].as_unsigned()^static_cast<unsigned>(team*9173));
        const auto lead=1+static_cast<int>(data["seed"].as_unsigned()%2);
        int debut=(team==lead ? 1 : 4)+integer(rng,0,1);
        if (!first.is_null()) debut=std::min(debut,item(first,1).get<int>()+(team==lead ? 1 : 2));
        const int target=low ? 3 : y>1968 || n>=debut+3 ? 2 : n>=debut ? 1 : 0;
        if (target<=integer(item(wings,team*2),"stage")) continue;
        auto& office=item(season(data)["technical"],team);
        const auto old=target==1 ? integer(rng,84,107) : integer(rng,96,116);
        const auto bonus=std::min(125-old,std::clamp((designSkill(office,3)-30)/10,0,6));
        completeOffice(office);
        item(wings,team*2)=wing(target,old+bonus);
        item(wings,team*2+1)=wing(target,old+bonus,target==1 ? 1 : 3);
        constexpr std::array stage{"wingless","high rear wing","front winglets","low wings"};
        note(data,item(data["teams"],team).as_string()+" introduced "+
             stage[static_cast<std::size_t>(target)]+"   Staff +"+std::to_string(bonus)+" quality");
    }
}

Colours defaultPaint(int team,int index=0) {
    if (team==0) return playerPaint.at(static_cast<std::size_t>(index));
    return team==1 ? Colours{175,54,29} : Colours{33,79,148};
}

} // namespace

Json newAero() {
    return Json::object({{"first",nullptr},{"rounds",Json::array()},{"wings",Json::array(Json::Array(gridSize,wing()))}});
}

Json technicalOffices(std::uint32_t seed) {
    constexpr std::array directors{"Clive Foster","Anita Kramer","Carlo Conti","Peter Holt","Laurent Gilles","Stefan Kurz"};
    constexpr std::array designers{"Isabel Lloyd","Henri Borel","Aldo Bardi","David Rees","Jan Vos","Greta Adler"};
    auto offices=Json::array(Json::Array(3,Json::object({{"cohesion",62}})));
    RandomStream rng(seed^0xd447u);
    for (auto role:{"director","designer"}) {
        auto pool=std::string_view(role)=="director" ? directors : designers;
        std::array<const char*,3> names{};
        for (std::size_t i=0;i<3;++i) {
            const auto pick=rng.below(static_cast<unsigned>(pool.size()-i));
            names[i]=pool[pick];
            pool[pick]=pool[pool.size()-i-1];
        }
        for (int i=0;i<3;++i) {
            Json::Array ratings;
            for (int j=0;j<4;++j) ratings.emplace_back(integer(rng,43,70));
            item(offices,i)[role]=Json::object({{"name",names[static_cast<std::size_t>(i)]},{"role",role},
                {"ratings",Json::array(std::move(ratings))},{"experience",integer(rng,24,49)},{"projects",0}});
        }
    }
    return offices;
}

void developRivals(Json& data,RandomStream& rng) {
    for (int i=1;i<3;++i) {
        auto& design=item(data["designs"],i);
        auto& office=item(season(data)["technical"],i);
        double best=-100.;
        std::string_view choice;
        for (std::size_t j=0;j<departments.size();++j) {
            const auto part=departments[j];
            const auto level=integer(design,part);
            if (level>=8) continue;
            const auto merit=designSkill(office,static_cast<int>(j))-10*level+rng.unit()*14;
            if (merit>best) {
                best=merit;
                choice=part;
            }
        }
        if (!choice.empty()) {
            add(design,choice,1);
            completeOffice(office);
            note(data,item(data["teams"],i).as_string()+" introduced a new "+std::string(choice)+" package");
        }
    }
}

void finishAeroRound(Json& data) {
    auto& aero=data["aero"];
    auto& wings=aero["wings"];
    const auto y=year(data), n=count(season(data)["records"]);
    aero["rounds"].push_back(wings);
    if (!present(aero,"first")) for (int i=0;i<6;++i) {
        const auto& fit=item(wings,i);
        if (integer(fit,"front") || integer(fit,"rear")) {
            aero["first"]=Json::array({y,n,i/2});
            note(data,"First GP1 wing raced by "+item(data["teams"],i/2).as_string());
            break;
        }
    }
    if (y==1969 && n==2) {
        for (auto& fit:wings.as_array()) if (in(integer(fit,"stage"),1,2)) fit["stage"]=3;
        note(data,"R03   Height limit in force. High wings replaced by low body mounts.");
    }
    developWings(data,n);
}

void newAeroYear(Json& data) {
    data["aero"]["rounds"]=Json::array();
    const auto y=year(data);
    if (y==1968) note(data,"1968   Engineers propose an inverted wing to improve grip at speed.");
    if (y==1969) note(data,"1969   High rear wings prohibited from round 3. Low mounts supplied free.");
    if (y>=1970) developWings(data,0);
}

void setFloor(Json& data,bool tunnels,std::array<int,2> ride) {
    const auto rule=periodRules(year(data));
    require(!tunnels || rule.tunnelsAllowed,"Sidepod tunnels can race from 1977 to 1982.");
    require(std::ranges::all_of(ride,[&](int height) { return tunnels ? in(height,0,2) : height==1; }),
            "Invalid ride height for this floor.");
    data["ground"]=Json::object({{"year",rule.year},{"tunnels",tunnels},{"ride",toArray(ride)}});
}

void updateGround(Json& data,int oldYear) {
    const auto y=year(data);
    auto& s=season(data);
    auto old=optional(data,"ground");
    data.as_object().erase("ground");
    data.as_object().erase("ground_rounds");
    if (in(y,1977,1983)) {
        const bool previous=in(oldYear,1977,1982) && optional(old,"tunnels").is_bool() && flag(old,"tunnels");
        auto ride=previous && y<1983 ? toFixed<int,2>(old["ride"]) : std::array{1,1};
        setFloor(data,previous && y<1983,ride);
        data["ground_rounds"]=Json::array();
    }
    bool raised=false;
    if (y==1981 && present(s,"suspension")) for (auto& setup:s["suspension"].as_array()) {
        if (setup.is_null()) continue;
        for (auto end:{"front","rear"}) if (integer(setup[end],"height")<60) {
            setup[end]["height"]=60;
            raised=true;
        }
    }
    if (raised) note(data,"Ride heights raised to the new minimum. Spring and damper settings retained.");
}

EraRules currentRules(const Json& data) {
    const auto y=year(data);
    auto rule=periodRules(y,count(season(data)["records"]));
    if (!data.contains("campaign")) return rule;
    const auto& world=data["campaign"];
    const auto& settings=world["config"]["rules"];
    const auto fuel=str(settings,"refuelling");
    if (fuel!="period") rule.refuelling=fuel=="allowed";
    const auto& federation=world["federation"];
    if (present(federation,"override")) rule.refuelling=flag(federation,"override");
    rule.safety=std::min(5,integer(settings,"safety")+(y-firstYear)/8+
        std::min(2,(integer(world["safety"],"research")+integer(world["safety"],"voted"))/3));
    rule.testingLimit=std::max(1,integer(settings,"testing_limit")+integer(federation,"extra_tests"));
    rule.powerLimit=integer(federation,"power");
    rule.points=toFixed<int>(settings["points"]);
    rule.drop=integer(settings,"drop");
    return rule;
}

std::vector<std::string> activeNames(const Json& data) {
    if (!data.contains("market")) return {baselineNames.begin(),baselineNames.end()};
    const auto& market=data["market"];
    const auto& drivers=market["drivers"];
    std::vector<std::string> names;
    for (const auto& deal:array(market,"seats"))
        names.push_back(deal.is_null() ? "Vacant" : str(item(drivers,integer(deal,"driver")),"name"));
    return names;
}

void prepareMainGrid(const Json& data,SessionSpec& spec) {
    const auto& s=season(data);
    const auto& reg=optional(s,"register");
    const auto& registry=optional(reg,"filed");
    const auto& market=optional(data,"market");
    const auto registered=!registry.is_null();
    const auto& checkpoint=optional(s,"checkpoint");
    const auto& original=optional(optional(checkpoint,"origin"),"baseline");
    const auto legacyFormula=checkpoint.value("legacy_formula",false) || original.value("legacy_formula",false);
    const auto legacyGround=checkpoint.value("legacy_ground",false) || original.value("legacy_ground",false);
    const auto& formula=optional(s,"formula");
    const bool historicalAero=s.value("historical_aero",false);
    const auto floor=legacyGround ? Json() : data.contains("market") ? optional(data,"ground") : optional(s,"ground");
    const auto& teams=registered ? reg["teams"] : optional(data,"teams");
    const auto& livery=optional(reg,"colours");
    const auto playerTurbo=!legacyFormula && (market.is_null() ? formula.value("turbo",false) : data.value("turbo",false));
    const std::array turbo{playerTurbo,!legacyFormula && spec.rules.turboAllowed,!legacyFormula && in(spec.rules.year,1982,1986)};
    const bool periodFloors=!legacyGround && (!historicalAero || !floor.is_null());
    const std::array ground{floor.value("tunnels",false),periodFloors && spec.rules.tunnelsAllowed,
                           periodFloors && in(spec.rules.year,1979,1982)};
    const auto& wings=optional(optional(data,"aero"),"wings");
    spec.entry=registry;
    spec.setup=Json::object();
    spec.setup["formula"]=legacyFormula ? Json() : Json::object({{"year",spec.rules.year},{"turbo",playerTurbo}});
    if (!floor.is_null()) spec.setup["ground"]=floor;
    if (!wings.is_null()) spec.setup["wings"]=wings;
    else if (historicalAero && !legacyFormula && spec.rules.lowWingMounts) {
        spec.setup["wings"]=Json::array(Json::Array(gridSize,wing(3)));
    }
    if (present(data,"suppliers")) spec.setup["suppliers"]=data["suppliers"];
    for (auto key:{"suspension","brake_setup","gear_setup"}) if (present(s,key)) spec.setup[key]=s[key];
    if (data.contains("campaign")) {
        spec.setup["components"]=data["campaign"]["config"]["components"];
        spec.setup["engines"]=data["campaign"]["config"]["engines"];
    }
    for (int i=0;i<6;++i) {
        const auto index=static_cast<std::size_t>(i);
        auto& car=spec.grid[index];
        car.uid=i;
        car.carNumber=7+i;
        car.modelSlot=i;
        car.team=registered ? item(registry["owners"],i).get<int>() : i/2;
        car.teamName=teams.is_null() ? std::string(stockTeams[static_cast<std::size_t>(i/2)]) : item(teams,car.team).as_string();
        car.paint=livery.is_null() ? defaultPaint(car.team,data.value("paint",0)) : toFixed<int,3>(item(livery,car.team));
        car.nominated=!registered || item(registry["nominated"],i).as_bool();
        car.uid=registered ? item(reg["drivers"],item(registry["people"],i).get<int>()).get<int>()
            : !market.is_null() ? integer(item(market["seats"],i),"driver") : i;
        if (market.is_null()) {
            car.name=baselineNames[index];
            car.pace=baselinePace[index];
            car.scatter=baselineScatter[index];
            car.attack=baselineAttack[index];
        } else {
            const auto& person=item(market["drivers"],car.uid);
            car.name=str(person,"name");
            car.pace=person["_pace"].as_number();
            car.scatter=person["_scatter"].as_number();
            car.attack=person["_attack"].as_number();
            if (data.contains("campaign")) car.nation=nationality(data,car.uid);
        }
        const auto hardwareTeam=std::min(2,car.team);
        car.turbo=turbo[static_cast<std::size_t>(hardwareTeam)];
        car.tunnels=ground[static_cast<std::size_t>(hardwareTeam)];
        if (hardwareTeam==0 && car.tunnels && !floor.is_null()) car.ride=item(floor["ride"],i%2).get<int>();
        car.powerScale=1.-spec.rules.powerLimit*.015;
        car.design=data.contains("designs") ? item(data["designs"],hardwareTeam) : stockDesign();
        car.learning=optional(memories(data),car.name);
    }
    if (data.contains("campaign")) {
        archivedChassisSetup(data,spec);
        spec.setup["safety"]=federation::safetySetup(data,spec);
    }
    if (data.contains("market")) spec.setup["factory"]=factory::sessionHardware(data,spec);
}

} // namespace detail
} // namespace df::career
