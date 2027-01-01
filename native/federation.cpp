#include "federation_internal.hpp"

namespace df::federation {
using namespace career;
using namespace detail;

namespace {

std::string motionName(const Json& row) {
    const auto& device=row["device"].as_string();
    return device.empty() ? str(row,"rule") : "Outlaw "+device;
}

int teamHost(const Json& data,int team) {
    const auto& world=data["campaign"];
    if (team==0) return integer(world,"base");
    if (team<3) return integer(item(world["treasury"]["companies"],team-1),"base");
    const auto& current=detail::season(data);
    const auto& records=array(current,"records");
    const auto& venues=world["config"]["venues"];
    for (auto race=records.rbegin();race!=records.rend();++race)
        if (has((*race)["entry"]["owners"],team)) return integer(venues,str(*race,"track"));
    const auto& name=item(current["register"]["teams"],team).as_string();
    int sum=0;
    for (unsigned char c:name) sum+=c;
    return sum%count(world["config"]["countries"]);
}

bool allies(const Json& data,int nation) { return has(chamber(data)["allies"],nation); }

Json& openMotion(Json& data,std::size_t id) {
    editable(data);
    auto& motion=chamber(data)["motions"].at(id);
    require(integer(motion,"year")==year(data) && motion["voices"].empty(),"Voting on this motion has closed.");
    return motion;
}

void validateMotion(const Json& motion,int clubs) {
    const auto& rule=motion["rule"].as_string();
    const auto& device=motion["device"].as_string();
    require(std::ranges::find(measures,rule)!=measures.end() && (rule==measures.back())==!device.empty() &&
            label(motion["cause"].as_string(),144) && (device.empty() || label(device,60)) &&
            in(integer(motion,"vote"),-1,1) && in(integer(motion,"club"),0,clubs-1),"Invalid congress motion.");
    const auto& canvassed=motion["canvassed"];
    const auto& electorate=motion["electorate"];
    const auto& voices=motion["voices"];
    unique(canvassed,"Duplicate congress lobbying target.");
    unique(electorate,"Duplicate congress ballot.");
    require(electorate.size()==voices.size(),"The congress electorate does not match its ballot.");
    int total=0;
    for (const auto& vote:voices.as_array()) {
        require(in(vote.get<int>(),-1,1),"Invalid congress ballot.");
        total+=vote.get<int>();
    }
    require(flag(motion,"carried")== (total>0) && (voices.empty() || voices.at(0)==motion["vote"]),
            "The congress outcome does not match its ballot.");
}

} // namespace

std::vector<std::size_t> activeMotions(const Career& book) {
    std::vector<std::size_t> result;
    if (book.mode()!=Mode::GP1) return result;
    const auto& motions=chamber(book.document())["motions"];
    for (std::size_t i=0;i<motions.size();++i)
        if (integer(motions.at(i),"year")==book.year()) result.push_back(i);
    return result;
}

std::vector<std::string_view> availableMeasures(const Json& data) {
    const auto& f=chamber(data);
    const auto extra=integer(f,"extra_tests");
    std::vector plans{measures[0],integer(f,"power")<6 ? measures[1] : measures[4],
        currentRules(data).refuelling ? measures[3] : measures[2],extra>0 ? measures[5] : measures[4]};
    if (extra>-3) plans.push_back(measures[5]);
    if (extra<6) plans.push_back(measures[4]);
    std::vector<std::string_view> result;
    for (auto rule:plans) if (std::ranges::find(result,rule)==result.end()) result.push_back(rule);
    return result;
}

std::string leadingDevice(const Json& data,int team) {
    const auto& dataBook=data["campaign"]["innovation"];
    const auto& labs=dataBook["labs"];
    if (!in(team,0,count(labs)-1)) return {};
    const int patent=integer(item(labs,team),"fitted");
    return patent<0 ? std::string{} : str(item(dataBook["patents"],patent),"part");
}

std::vector<int> votes(const Json& data,const Json& motion) {
    const auto& published=array(motion,"voices");
    if (!published.empty()) {
        std::vector<int> result;
        for (const auto& voice:published) result.push_back(voice.get<int>());
        return result;
    }
    require(integer(motion,"year")==year(data),"Archived motions must have a ballot.");
    const auto& world=data["campaign"];
    const auto& countries=world["config"]["countries"];
    const auto& teams=season(data)["register"]["teams"];
    const int author=integer(motion,"club"), founder=integer(motion,"vote");
    const auto& rule=motion["rule"].as_string();
    const auto name=motionName(motion);
    std::vector result{founder};
    for (int team=1;team<count(teams);++team) {
        const auto& entrant=item(teams,team);
        RandomStream rng(data["seed"].dump()+"/vote/"+std::to_string(year(data))+"/"+name+"/"+entrant.as_string());
        const int home=teamHost(data,team);
        const bool sameBloc=item(countries,home)["bloc"]==item(countries,author)["bloc"];
        int stance=integer(rng,-40,40)+22*(home==author)+12*sameBloc;
        if (allies(data,home)) stance+=11*founder;
        if (rule==measures[0]) stance+=std::min(22,5+count(safety(data)["cases"]));
        else if (rule==measures[1]) stance+=team>=3 || integer(item(data["designs"],team),"engine")<=3 ? 14 : -8;
        else if (rule==measures[4] && team>=3) stance-=21;
        else if (rule==measures.back()) stance+=leadingDevice(data,team)==motion["device"].as_string() ? -28 : 14;
        if (has(motion["canvassed"],entrant)) stance+=36*founder;
        result.push_back(stance>=0 ? 1 : -1);
    }
    return result;
}

std::size_t tableMotion(Json& data,std::string rule,std::string cause,int club,std::string device) {
    const auto now=year(data);
    auto& f=chamber(data);
    auto& motions=f["motions"];
    auto motion=Json::object({{"year",now},{"rule",rule},{"cause",cause},{"club",club},{"device",device},{"vote",0},
        {"canvassed",Json::array()},{"electorate",Json::array()},{"voices",Json::array()},{"carried",false}});
    validateMotion(motion,count(f["clubs"]));
    for (std::size_t i=0;i<motions.size();++i) {
        auto& prior=motions.at(i);
        if (integer(prior,"year")!=now || prior["rule"]!=motion["rule"] || prior["device"]!=motion["device"]) continue;
        if (str(prior,"cause").find("requests a change")!=std::string::npos) {
            prior["cause"]=std::move(cause);
            prior["club"]=club;
        }
        return i;
    }
    note(data,"UBV vote   "+motionName(motion)+"   /   "+cause);
    const auto id=motions.size();
    motions.push_back(std::move(motion));
    return id;
}

std::size_t propose(Career& book,std::string_view rule) {
    std::size_t id=0;
    book.mutate([&](Json& data) {
        editable(data);
        const auto choices=availableMeasures(data);
        require(std::ranges::find(choices,rule)!=choices.end(),"This motion is unavailable under the current rules.");
        for (const auto& m:array(chamber(data),"motions"))
            require(integer(m,"year")!=year(data) || m["rule"].as_string()!=rule,"This motion is on the order paper.");
        office::detail::draw(data,3,"Regulation submission");
        id=tableMotion(data,std::string(rule),"Motion by "+item(data["teams"],0).as_string()+" and its national club.",
                       integer(data["campaign"],"base"));
    });
    return id;
}

std::string persuade(Career& book,int nation) {
    std::string message;
    book.mutate([&](Json& data) {
        editable(data);
        auto& f=chamber(data);
        auto& club=item(f["clubs"],nation);
        auto& invited=f["campaigns"];
        require(!has(invited,club["name"]),"You can invite each delegation once per year.");
        office::detail::draw(data,4,"Host a club delegation");
        const int goodwill=integer(data["campaign"]["treasury"],"goodwill");
        club["interest"]=std::min(50,integer(club,"interest")+16+goodwill/10);
        add(club,"meetings",1);
        invited.push_back(club["name"]);
        auto aligned=Json::array();
        const int base=integer(data["campaign"],"base");
        for (const auto& member:array(f,"clubs"))
            if (integer(member,"nation")==base || integer(member,"interest")>=12) aligned.push_back(member["nation"]);
        f["allies"]=std::move(aligned);
        message=str(club,"delegate")+(allies(data,nation) ? " joins the alliance." : " will consider joining next winter.");
    });
    return message;
}

std::string cast(Career& book,std::size_t id,int direction) {
    constexpr std::array directions{"Against","Abstain","For"};
    std::string message;
    book.mutate([&](Json& data) {
        auto& motion=openMotion(data,id);
        require(in(direction,-1,1),"Choose for, against or abstain.");
        require(motion["canvassed"].empty() || integer(motion,"vote")==direction,
                "Your team has already canvassed for this position.");
        motion["vote"]=direction;
        message=motionName(motion)+"   /   "+directions.at(static_cast<std::size_t>(direction+1))+" recorded.";
    });
    return message;
}

int lobbyCost(const Json& data,int team) {
    require(in(team,1,count(season(data)["register"]["teams"])-1),"Choose another registered constructor.");
    return allies(data,teamHost(data,team)) ? 2 : 5;
}

std::string lobby(Career& book,std::size_t id,int team) {
    std::string message;
    book.mutate([&](Json& data) {
        auto& motion=openMotion(data,id);
        require(integer(motion,"vote")!=0,"Record a position before seeking support.");
        const auto cost=lobbyCost(data,team);
        const auto& name=item(season(data)["register"]["teams"],team);
        require(!has(motion["canvassed"],name),"This team has already heard your case.");
        office::detail::draw(data,cost,name.as_string()+" talks");
        motion["canvassed"].push_back(name);
        message=name.as_string()+" has heard the proposal. Its vote remains independent.";
    });
    return message;
}

void validate(const Json& data) {
    if (!data.contains("campaign")) return;
    const auto& f=chamber(data);
    const auto& world=data["campaign"];
    const auto& clubs=array(f,"clubs");
    const auto now=year(data);
    const bool retired=flag(world["legacy"],"retired");
    require(clubs.size()==(flag(world,"founded") ? world["config"]["countries"].size() : 0) &&
            in(integer(f,"extra_tests"),-3,6) && in(integer(f,"power"),0,6) && f["maximum"].as_number()>=0 &&
            (f["override"].is_null() || f["override"].is_bool()),"Invalid federation register.");
    for (std::size_t i=0;i<clubs.size();++i) {
        const auto& club=clubs[i];
        require(club["nation"].get<std::size_t>()==i && label(club["name"].as_string(),60) &&
                label(club["delegate"].as_string(),60) && in(integer(club,"interest"),-50,50) &&
                in(integer(club,"since"),firstYear,now) && integer(club,"meetings")>=0,"Invalid national motoring club.");
    }
    unique(f["allies"],"Duplicate national alliance.");
    for (const auto& club:array(f,"allies")) require(club.get<std::size_t>()<clubs.size(),"Invalid national alliance.");
    for (auto key:{"campaigns","disabled"}) {
        unique(f[key],"Duplicate federation record.");
        textList(f[key]);
    }
    textList(f["log"]);
    for (const auto& motion:array(f,"motions")) {
        const auto y=integer(motion,"year");
        const auto& teams=seasonAt(data,y)["register"]["teams"];
        validateMotion(motion,static_cast<int>(clubs.size()));
        const bool closed=y<now || retired;
        require(closed==!motion["voices"].empty() && (!closed || teams==motion["electorate"]),
                "Congress ballot is from the wrong season or electorate.");
        for (const auto& team:array(motion,"canvassed")) require(has(teams,team),"Lobbying target is not a registered constructor.");
    }
    validateDocket(data);
    validateSafety(data);
}

} // namespace df::federation
