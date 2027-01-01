#include "career_internal.hpp"
#include "factory.hpp"
#include "office.hpp"
#include "mechanics.hpp"
#include "federation.hpp"

namespace df::career::detail {
namespace {

void validateSettings(const Json& season) {
    require(season.is_object() && integer(season,"version")==1,"Unsupported championship version.");
    require(std::ranges::find(distances,integer(season,"laps"))!=distances.end(),"Invalid race distance.");
    require(std::ranges::find(weatherModes,str(season,"weather"))!=weatherModes.end() &&
            std::ranges::find(reliabilityModes,str(season,"reliability"))!=reliabilityModes.end(),"Invalid weather or reliability setting.");
    const auto& records=array(season,"records");
    const auto& cp=season["checkpoint"];
    require(records.size()<=seasonRounds && (cp.is_null() || (cp.is_object() && records.size()<seasonRounds)),
            "Invalid championship calendar or checkpoint.");
    require(season["technical"].is_array() && season["technical"].size()==3,"Missing constructor technical offices.");
    for (const auto& office:array(season,"technical")) {
        require(in(integer(office,"cohesion"),0,100),"Invalid technical office cohesion.");
        for (auto role:{"director","designer"}) {
            const auto& person=office[role];
            require(str(person,"role")==role && label(str(person,"name")) && in(integer(person,"experience"),0,100) &&
                    integer(person,"projects")>=0,"Invalid technical leader.");
            for (const auto value:toFixed<int,4>(person["ratings"])) require(in(value,0,100),"Invalid technical leader rating.");
        }
    }
}

void validateTurbo(bool turbo,const EraRules& law) {
    require((!turbo || law.turboAllowed) && (turbo || !law.turboRequired),"Invalid engine formula for this season.");
}

void validateFloor(const Json& floor,int year) {
    require(integer(floor,"year")==year,"The floor must match the registered season.");
    const auto tunnels=flag(floor,"tunnels");
    require(!tunnels || periodRules(year).tunnelsAllowed,"Sidepod tunnels can race from 1977 to 1982.");
    for (const auto trim:toFixed<int,2>(floor["ride"])) require(tunnels ? in(trim,0,2) : trim==1,"Invalid floor trim.");
}

void validateSuspension(const Json& setup,int year) {
    if (setup.is_null()) return;
    const auto values=toFixed<Json,2>(setup);
    constexpr std::array keys{"spring","bump","rebound","bar","height"};
    constexpr std::array low{20,500,500,0,12};
    constexpr std::array high{160,5000,7000,100,100};
    constexpr std::array step{5,100,100,5,2};
    for (const auto& car:values) if (!car.is_null()) for (auto end:{"front","rear"}) {
        const auto& axle=car[end];
        for (std::size_t i=0;i<keys.size();++i) {
            const auto value=integer(axle,keys[i]);
            require(in(value,low[i],high[i]) && (value-low[i])%step[i]==0,"Invalid axle setup.");
        }
        require(integer(axle,"height")>=periodRules(year).minimumRideMm,"In 1981 both axles must clear 60 mm at rest.");
    }
}

void validateScale(const Json& entry) {
    const auto scale=toFixed<int>(entry["scale"]);
    require(in(scale.front(),1,50) && scale.back()>=0 && std::ranges::is_sorted(scale,std::greater{}),"Invalid points scale.");
    require(in(integer(entry,"drop"),0,11),"Invalid discarded round count.");
}

void validateRegister(const Json& reg,const Json& market,const Json& config) {
    validateScale(reg);
    require(reg["scale"]==config["rules"]["points"] && reg["drop"]==config["rules"]["drop"],"Points differ from the charter.");
    std::set<std::string> courses;
    const auto tracks=strings(reg["calendar"]);
    require(tracks.size()==seasonRounds,"Invalid GP1 calendar.");
    for (const auto& track:tracks) require(config["venues"].contains(track) && courses.insert(track).second,"Invalid or duplicate GP1 circuit.");
    const auto teams=strings(reg["teams"]);
    const auto colours=reg["colours"].as_array();
    require(in(static_cast<int>(teams.size()),3,32) && teams.size()==colours.size(),"Invalid GP1 constructor register.");
    std::set<std::string> unique;
    for (std::size_t i=0;i<teams.size();++i) {
        require(label(teams[i],20) && unique.insert(teams[i]).second,"Duplicate or invalid GP1 constructor name.");
        for (const auto channel:toFixed<int,3>(colours[i])) require(in(channel,0,255),"Invalid GP1 livery.");
    }
    const auto names=strings(reg["names"]);
    const auto& ids=array(reg,"drivers");
    const auto& drivers=market["drivers"];
    require(names.size()==ids.size() && ids.size()<=drivers.size(),"Invalid GP1 name register.");
    unique.clear();
    for (std::size_t i=0;i<names.size();++i) {
        const auto uid=ids[i].get<int>();
        require(in(uid,0,count(drivers)-1) && names[i]==str(item(drivers,uid),"name") && unique.insert(names[i]).second,
                "A registered entrant differs from the driver market.");
    }
    for (const auto& [stem,value]:reg["layouts"].as_object())
        require(courses.contains(stem) && in(value.get<int>(),0,3),"Layout does not apply to this season.");
    int previous=-1;
    for (const auto& row:array(reg,"excluded")) {
        const auto team=row.get<int>();
        require(team>previous && team<static_cast<int>(teams.size()),"Invalid table of excluded constructors.");
        previous=team;
    }
    if (present(reg,"filed")) validateEntry(reg,reg["filed"]);
}

void validateSeason(const Json& s,int year,const Json& market={},const Json& config={}) {
    validateSettings(s);
    Mechanics::load(s["mechanics"]);
    const auto& reg=optional(s,"register");
    if (!reg.is_null()) {
        require(!config.is_null() && !market.is_null(),"Unexpected campaign register.");
        validateRegister(reg,market,config);
    }
    const auto& formula=optional(s,"formula");
    if (!formula.is_null()) {
        require(market.is_null() && integer(formula,"year")==year && year<=lastHistoricalYear,"Unexpected engine formula.");
        validateTurbo(flag(formula,"turbo"),periodRules(year));
    }
    if (s.contains("historical_aero")) {
        require(!formula.is_null(),"Historical aerodynamics require a championship formula.");
        static_cast<void>(flag(s,"historical_aero"));
    }
    if (present(s,"ground")) {
        require(!formula.is_null(),"A historical floor requires a championship year.");
        validateFloor(s["ground"],year);
    }
    validateSuspension(optional(s,"suspension"),year);
    const auto tracks=calendar(s);
    const auto n=count(s["records"]);
    for (int i=0;i<n;++i) {
        const auto& row=item(s["records"],i);
        const auto result=RaceRecord::load(row);
        require(result.entry.is_null()==reg.is_null(),"Race entry does not match the season register.");
        if (!reg.is_null()) validateEntry(reg,result.entry);
        result.validate(tracks[static_cast<std::size_t>(i)],roundSeed(s["seed"].get<std::uint32_t>(),i),integer(s,"laps"));
        validateSuspension(optional(row,"suspension"),year);
    }
}

void validateDeals(const Json& seats,const Json& market,bool vacancies) {
    const auto& drivers=market["drivers"];
    std::set<int> signedDrivers;
    require(seats.is_array() && seats.size()==gridSize,"Invalid seat register.");
    for (const auto& deal:seats.as_array()) {
        if (deal.is_null()) {
            require(vacancies,"The championship has a vacant seat.");
            continue;
        }
        const auto uid=integer(deal,"driver");
        require(in(uid,0,count(drivers)-1) && signedDrivers.insert(uid).second && in(integer(deal,"years"),1,3) &&
                in(integer(deal,"salary"),12,84) && in(integer(deal,"bonus"),0,3),"Invalid or duplicate driver contract.");
    }
}

void validateMarket(const Json& data) {
    const auto& m=data["market"];
    const auto& s=season(data);
    require(m["seed"]==data["seed"],"Driver market seed differs from this career.");
    const auto y=year(data);
    require(in(y,firstYear,data.contains("campaign") ? 9999 : lastHistoricalYear),"Invalid career year.");
    const auto locked=flag(m,"locked");
    require(!flag(m,"finished") || (!data.contains("campaign") && locked && y==lastHistoricalYear && count(s["records"])==seasonRounds),
            "Invalid market closing date.");
    require(in(integer(m,"leader"),-1,1),"Invalid lead driver assignment.");
    require(array(m,"news").size()<=24,"Invalid driver market journal.");
    for (const auto& news:array(m,"news")) require(label(news.as_string(),200),"Invalid driver market news.");
    auto& drivers=m["drivers"];
    require(drivers.is_array() && in(count(drivers),12,data.contains("campaign") ? 50000 : 300),"Invalid driver population.");
    std::set<std::string> names,active;
    for (int i=0;i<count(drivers);++i) {
        const auto& p=item(drivers,i);
        const auto name=str(p,"name");
        require(integer(p,"id")==i && label(name) && names.insert(name).second && in(integer(p,"age"),18,36+y-firstYear) &&
                in(integer(p,"ask"),20,80),"Invalid driver registration.");
        if (!flag(p,"retired")) require(active.insert(surname(name)).second,"Active drivers must have distinct surnames.");
        for (auto key:{"_pace","_scatter","_attack"}) {
            const auto value=p[key].as_number();
            require(value>0 && value<=1.1,"Invalid driver ability.");
        }
        if (present(p,"last_seat")) require(in(integer(p,"last_seat"),0,5),"Invalid former seat number.");
        const auto starts=integer(p,"starts");
        const auto podiums=integer(p,"podiums");
        require(in(starts,0,40+(y-firstYear+1)*12) && in(podiums,0,starts) && in(integer(p,"wins"),0,podiums) &&
                in(integer(p,"points"),0,50*starts) && in(integer(p,"titles"),0,y-firstHeatYear+1),"Invalid driver results.");
        for (auto key:{"poles","fastest","retirements"}) require(in(integer(p,key),0,starts),"Invalid driver statistics.");
    }
    require(active.size()>=12,"The driver market needs twelve active drivers.");
    validateDeals(m["seats"],m,!locked);
    if (!locked) require(s["records"].empty() && !present(s,"checkpoint"),"A winter file cannot have an active round.");
}

void validateDesigns(const Json& designs) {
    for (const auto& design:toFixed<Json,3>(designs))
        for (auto part:departments) require(in(integer(design,part),0,8),"Invalid constructor design level.");
}

void validateWings(const Json& wings,int y,int n) {
    int previousStage=0, previousQuality=100;
    const auto law=periodRules(y,n);
    const auto pieces=toFixed<Json>(wings);
    for (std::size_t i=0;i<pieces.size();++i) {
        const auto& w=pieces[i];
        const auto stage=integer(w,"stage"), front=integer(w,"front"), rear=integer(w,"rear"), quality=integer(w,"quality");
        require(in(stage,0,3) && in(front,0,3) && in(rear,0,3) && in(quality,75,125) &&
                (stage>=2 || !front) && (stage!=0 || !rear),"Invalid aerodynamic specification.");
        require(!stage || (y>=1968 && law.lowWingMounts==(stage==3)),"Wing mounting does not meet these regulations.");
        require(i%2==0 || (stage==previousStage && quality==previousQuality),"Two cars need the same wing design.");
        previousStage=stage;
        previousQuality=quality;
    }
}

void validateFitments(const Json& rows,int y,int n) {
    require(rows.is_array() && count(rows)==n,"Missing wing records.");
    for (int i=0;i<n;++i) validateWings(item(rows,i),y,i);
}

void validateTrackedFormulas(const Json& data,int year,int rounds) {
    const auto& turbo=data["turbo_rounds"].as_array();
    require(turbo.size()==static_cast<std::size_t>(rounds),"Missing historic engine selections.");
    bool known=false;
    for (const auto& value:turbo) {
        if (value.is_null()) require(!known,"Historic engine selection is missing after a recorded selection.");
        else {
            validateTurbo(value.as_bool(),periodRules(year));
            known=true;
        }
    }
    if (present(data,"ground_rounds")) {
        const auto& floors=array(data,"ground_rounds");
        require(in(year,1977,1983) && floors.size()==static_cast<std::size_t>(rounds),"Invalid historic floor register.");
        known=false;
        for (const auto& floor:floors) {
            if (floor.is_null()) require(!known,"Historic floor is missing after a recorded floor.");
            else {
                validateFloor(floor,year);
                known=true;
            }
        }
    }
}

void validateMemories(const Json& memories) {
    if (memories.is_null()) return;
    for (const auto& [name,record]:memories.as_object())
        require(label(name) && record.is_object(),"Invalid driver learning record.");
}

void validateArchiveLinks(const Json& data,int y,int n,bool founded) {
    const auto& world=data["campaign"];
    const auto& archive=world["archive"];
    const auto& garage=world["chassis"];
    const auto& frames=garage["frames"];
    const auto& starts=array(garage,"starts");
    const auto& fleet=array(garage,"fleet");
    require(frames.is_array() && fleet.size()==(founded ? gridSize : 0) &&
            starts.size()==data["history"].size()*seasonRounds+static_cast<std::size_t>(n),"Invalid chassis archive length.");
    for (int i=0;i<count(frames);++i) {
        const auto& frame=item(frames,i);
        require(integer(frame,"number")==i+1 && in(integer(frame,"year"),firstYear,y) && in(integer(frame,"condition"),0,100) &&
                label(str(frame,"owner"),20) && label(str(frame,"factory"),20),"Invalid chassis register entry.");
    }
    const auto index=[&](int uid) { return in(uid,0,count(frames)-1); };
    std::set<int> active;
    for (const auto& frame:fleet) {
        const auto uid=frame.get<int>();
        require(index(uid) && active.insert(uid).second,"Invalid chassis in the active fleet.");
    }
    for (const auto& [name,value]:garage["delivered"].as_object()) {
        const auto uid=value.get<int>();
        require(label(name,20) && index(uid) && present(item(frames,uid),"engine"),"Invalid delivered chassis.");
    }
    for (const auto& entry:starts) for (int uid:toFixed<int>(entry)) require(index(uid),"Invalid chassis referenced by a race.");
    const auto seasonFor=[&](int date)->const Json& {
        require(in(date,firstYear,y),"Archive entry is outside the campaign dates.");
        return date==y ? season(data) : item(data["history"],date-firstYear)["season"];
    };
    std::pair last{0,0};
    for (const auto& row:array(archive,"races")) {
        const auto date=std::pair{integer(row,"year"),integer(row,"round")};
        const auto& s=seasonFor(date.first);
        require(founded && date>last && in(date.second,1,count(s["records"])) &&
                row["seed"]==item(s["records"],date.second-1)["seed"],"Archive race does not match its classification.");
        for (const auto& engine:toFixed<std::string>(row["engines"])) require(label(engine,72),"Invalid engine archive name.");
        const auto exposures=array(row,"exposures").size();
        require(exposures==0 || exposures==gridSize,"Invalid photo plate archive.");
        last=date;
    }
    int lastYear=0;
    for (const auto& row:array(archive,"companies")) {
        const auto date=integer(row,"year");
        const auto& s=seasonFor(date);
        const auto teams=toFixed<std::string,3>(row["teams"]);
        require(founded && date>lastYear && present(s,"register"),"Invalid constructor archive date.");
        for (int i=0;i<3;++i) require(item(s["register"]["teams"],i).as_string()==teams[static_cast<std::size_t>(i)],
                                      "Archive company does not match its registered constructor.");
        lastYear=date;
    }
    last={0,0};
    for (const auto& row:array(archive,"staff")) {
        const auto date=std::pair{integer(row,"year"),integer(row,"round")};
        require(founded && date>last && in(date.second,0,count(seasonFor(date.first)["records"])),"Invalid personnel archive date.");
        last=date;
    }
}

void validateWorld(const Json& data) {
    const auto& world=data["campaign"];
    const auto cfg=Config(world["config"]);
    const auto& countries=cfg.document()["countries"];
    const auto& drivers=data["market"]["drivers"];
    const auto y=year(data);
    const auto locked=flag(data["market"],"locked");
    const auto& s=season(data);
    const auto n=count(s["records"]);
    require(in(integer(world,"base"),0,count(countries)-1) && in(integer(world,"ambition"),0,6),"Invalid founding charter.");
    static_cast<void>(flag(world,"ironman"));
    const auto seed=data["seed"].get<std::uint32_t>();
    validateCup(world["past"],count(countries),seed,false);
    validateCup(world["academy"],count(countries),seed,true);
    const auto founded=flag(world,"founded");
    require(founded==(cupYear(world["past"])==firstYear) && founded==present(s,"register"),"Historical handover and GP1 registration disagree.");
    require(founded || (y==firstYear && !locked && n==0 && item(data["market"]["seats"],0).is_null() &&
                        item(data["market"]["seats"],1).is_null()),"Finish the historical heats before signing or registering.");
    const auto aYear=cupYear(world["academy"]);
    require(in(aYear,y,y+1) && (n!=seasonRounds || aYear==y+1),"The junior calendar differs from the GP1 season.");
    std::set<std::string> licences;
    for (auto cup:{"past","academy"}) for (const auto& p:array(world[cup],"people")) {
        const auto name=str(p,"name");
        require(licences.insert(name).second,"A driver has conflicting support series licences.");
        const auto uid=integer(p,"market_id");
        require(uid<0 || (uid<count(drivers) && str(item(drivers,uid),"name")==name),"Support series licence does not match the driver market.");
    }
    const auto& legacy=world["legacy"];
    require(array(legacy,"holdings").size()==data["history"].size()+(n==seasonRounds),"Invalid annual ownership archive.");
    require(!flag(legacy,"retired") || (y>=lastHistoricalYear && n==seasonRounds && founded),"Principal retired before the 1999 finale.");
    require(!founded || !locked || n==seasonRounds || present(s["register"],"filed"),"No entry sheet for this Grand Prix.");
    validateArchiveLinks(data,y,n,founded);
    validateMemories(world["memories"]);
}

void upgradeSeason(Json& s) {
    if (!s.contains("mechanics")) s["mechanics"]=Mechanics::build(s["seed"].get<std::uint32_t>()).save();
    if (!s.contains("technical")) s["technical"]=technicalOffices(s["seed"].get<std::uint32_t>());
    if (!s.contains("checkpoint")) s["checkpoint"]=nullptr;
    if (present(s,"formula") && !s.contains("historical_aero")) {
        // An existing native replay hashes every fitment. Use its original
        // aerodynamics through sign-off, then fit the period-legal grid.
        s["historical_aero"]=s["checkpoint"].value("kind",std::string())!="native-weekend";
    }
    if (present(s,"register")) {
        auto& reg=s["register"];
        if (!reg.contains("excluded")) reg["excluded"]=Json::array();
        if (!reg.contains("layouts")) reg["layouts"]=Json::object();
        if (!reg.contains("filed")) reg["filed"]=nullptr;
        if (present(reg,"filed") && !reg["filed"].contains("kind")) reg["filed"]["kind"]="Regular";
        for (auto& record:s["records"].as_array()) if (present(record,"entry") && !record["entry"].contains("kind"))
            record["entry"]["kind"]="Regular";
    }
}

} // namespace

void upgradeDocument(Json& data) {
    require(data.is_object(),"Career file must be an object.");
    auto& s=season(data);
    upgradeSeason(s);
    if (!data.contains("market")) {office::initializeSeason(s);return;}
    const auto version=integer(data,"version");
    require(in(version,1,3),"Unsupported career version.");
    auto& m=data["market"];
    if (!m.contains("leader")) m["leader"]=-1;
    for (auto& p:m["drivers"].as_array()) {
        if (!p.contains("last_seat")) p["last_seat"]=nullptr;
        if (!p.contains("retired")) p["retired"]=false;
        for (auto key:{"starts","wins","poles","podiums","fastest","retirements","points","titles"})
            if (!p.contains(key)) p[key]=0;
    }
    if (version<3) {
        data["turbo"]=periodRules(year(data)).turboRequired;
        data["turbo_rounds"]=Json::array(Json::Array(s["records"].size()));
        if (present(s,"checkpoint")) s["checkpoint"]["legacy_formula"]=true;
    }
    const auto bare=newAero()["wings"];
    if (version==1 && !data.contains("aero")) {
        data["aero"]=newAero();
        data["aero"]["rounds"]=Json::array(Json::Array(s["records"].size(),bare));
    }
    for (auto& old:data["history"].as_array()) {
        auto& archived=old["season"];
        upgradeSeason(archived);
        if (version==1 && !old.contains("fitments")) old["fitments"]=Json::array(Json::Array(archived["records"].size(),bare));
        if (version<3) old["turbo_rounds"]=Json::array(Json::Array(archived["records"].size()));
    }
    if (in(year(data),1977,1983) && !present(data,"ground")) {
        setFloor(data,false,{1,1});
        data["ground_rounds"]=Json::array(Json::Array(s["records"].size()));
        if (present(s,"checkpoint")) s["checkpoint"]["legacy_ground"]=true;
    }
    data["version"]=3;
    factory::initialize(data);
    office::initialize(data);
}

void validateDocument(const Json& data) {
    require(data.is_object(),"Career file must be an object.");
    const auto& s=season(data);
    const auto y=year(data);
    if (!data.contains("market")) {
        require(!data.contains("campaign"),"A campaign needs a driver market.");
        validateSeason(s,y);
        office::validateSeason(s);
        validateMemories(optional(data,"native_memories"));
        return;
    }
    require(integer(data,"version")==3,"Unsupported career version.");
    const auto seed=data["seed"].get<std::uint32_t>();
    const auto& world=optional(data,"campaign");
    const auto& cfg=optional(world,"config");
    const auto& market=data["market"];
    validateSeason(s,y,market,cfg);
    validateMarket(data);
    const auto& history=array(data,"history");
    require(history.size()==static_cast<std::size_t>(y-firstYear),"Career archives disagree with the year.");
    const auto teams=toFixed<std::string,3>(data["teams"]);
    require(std::ranges::all_of(teams,teamName) && teams[0]!=teams[1] && teams[0]!=teams[2] && teams[1]!=teams[2],"Invalid constructor names.");
    require(in(integer(data,"paint"),0,3) && in(integer(data,"origin"),0,2) && in(integer(data,"funds"),0,100000) &&
            integer(data,"funds")>=reserves(data),"Invalid founding assets or insufficient contract reserves.");
    validateDesigns(data["designs"]);
    for (const auto& line:array(data,"journal")) require(line.is_string(),"Invalid career journal.");
    auto expected=seed;
    auto archivedYear=firstYear;
    for (const auto& year:history) {
        const auto& archived=year["season"];
        validateSeason(archived,archivedYear,market,cfg);
        const auto names=toFixed<std::string>(year["names"]);
        require(count(archived["records"])==seasonRounds && archived["seed"].get<std::uint32_t>()==expected &&
                !present(archived,"checkpoint") && present(archived,"register")==!world.is_null(),"Invalid archived season.");
        validateDeals(year["contracts"],market,false);
        for (int i=0;i<6;++i) {
            const auto uid=integer(item(year["contracts"],i),"driver");
            require(names[static_cast<std::size_t>(i)]==str(item(market["drivers"],uid),"name"),"Archive contract and driver name disagree.");
        }
        require(integer(year,"balance")>=0 && (integer(year,"prize")==90 || integer(year,"prize")==55 || integer(year,"prize")==30),
                "Invalid archived season finances.");
        validateDesigns(year["designs"]);
        validateFitments(year["fitments"],archivedYear,seasonRounds);
        validateTrackedFormulas(year,archivedYear,seasonRounds);
        expected+=100003u;
        ++archivedYear;
    }
    require(s["seed"].get<std::uint32_t>()==expected,"Season seed differs from the career calendar.");
    const auto n=count(s["records"]);
    validateTurbo(flag(data,"turbo"),periodRules(y));
    validateTrackedFormulas(data,y,n);
    if (present(data,"ground")) validateFloor(data["ground"],y);
    const auto& aero=data["aero"];
    validateWings(aero["wings"],y,n);
    validateFitments(aero["rounds"],y,n);
    if (present(aero,"first")) {
        const auto debut=toFixed<int,3>(aero["first"]);
        require(in(debut[0],1968,y) && in(debut[1],1,debut[0]==y ? n : seasonRounds) && in(debut[2],0,2),
                "Invalid wing debut date.");
    }
    if (!world.is_null()) validateWorld(data);
    validateMemories(optional(data,"native_memories"));
    factory::validate(data);
    office::validate(data);
    federation::validate(data);
}

} // namespace df::career::detail
