#include "office_internal.hpp"

namespace df::office {
namespace {
using namespace detail;

constexpr double initialTrust=.62;
constexpr std::array<std::string_view,4> goals{
    "I want a proper shot at the championship. Let me race while I have a chance.",
    "Give me some time with the engineers. I want to help build a winning car.",
    "What I need is a string of starts. One good Sunday isn't a career.",
    "Give us the same chances and let the stopwatch settle it."
};
constexpr std::array<std::string_view,4> concerns{
    "On a wet start I want time to find where the grip is.",
    "I listen for every change in the engine note. Tell me if the car is in trouble.",
    "I can race in a pack, but I want to know who's alongside before I turn in.",
    "I'll help the team. I need a straight answer about when I get my place back."
};
constexpr std::array<std::string_view,4> partners{
    "Tell me what the team needs, and tell me before we get to the grid.",
    "If the crew keeps its word, they'll get everything I have.",
    "I can take a difficult call from someone who's spent time with me.",
    "Talk strategy with both of us. I don't want to hear different promises in each garage."
};

struct Traits { int ambition, fear; double confidence; };

Traits profileTraits(const Json& data,std::string_view name) {
    RandomStream rng("GP1 personal file "+data["seed"].dump()+" "+std::string(name));
    return {integer(rng,0,3),integer(rng,0,3),rng.uniform(.54,.67)};
}

int date(const Json& data) { return (year(data)-career::firstYear)*seasonRounds+rounds(data); }

std::string profileKey(int uid,std::string_view name) { return std::to_string(uid)+"/"+std::string(name); }
std::string profileKey(const Json& driver) { return profileKey(integer(driver,"id"),str(driver,"name")); }
std::string profileKey(const career::GridDriver& car) { return profileKey(car.uid,car.name); }

Json freshProfile(const Json& data,std::string_view name) {
    return Json::object({{"confidence",profileTraits(data,name).confidence},{"morale",.6},{"trust",Json::object()},
        {"debriefs",Json::array()},{"interviews",Json::array()}});
}

Json& retain(Json& data,int uid) {
    const auto& p=driver(data,uid);
    auto& all=profiles(data)["people"];
    const auto key=profileKey(p);
    if (!all.contains(key)) all[key]=freshProfile(data,str(p,"name"));
    profiles(data)["opened"]=true;
    return all[key];
}

Json viewProfile(const Json& data,const career::GridDriver& car) {
    if (const auto* saved=profiles(data)["people"].find(profileKey(car))) return *saved;
    return freshProfile(data,car.name);
}

Json newPair() { return Json::object({{"respect",.50},{"rivalry",0.},{"battles",0},{"clashes",0},{"assists",0}}); }

void clean(Json& pair,bool teammates) {
    add(pair,"battles",1);
    pair["rivalry"]=unit(pair["rivalry"].as_number()+(teammates ? .045 : .12));
    pair["respect"]=unit(pair["respect"].as_number()+(teammates ? .065 : .03));
}

void cooperate(Json& pair) {
    add(pair,"assists",1);
    pair["respect"]=unit(pair["respect"].as_number()+.09);
    pair["rivalry"]=unit(pair["rivalry"].as_number()-.10);
}

Json historicPair(const Json& data,const career::GridDriver& a,const career::GridDriver& b) {
    auto pair=newPair();
    if (a.name==b.name) return pair;
    for (auto cupName:{"past","academy"}) {
        const auto& cup=world(data)[cupName];
        const auto& people=array(cup,"people");
        const auto known=[&](const career::GridDriver& car) {
            return std::ranges::any_of(people,[&](const Json& entry) { return entry["market_id"]==Json(car.uid) && entry["name"]==Json(car.name); });
        };
        if (!known(a) || !known(b)) continue;
        for (const auto& race:array(cup,"races")) {
            const auto& names=array(race,"names");
            const auto first=std::ranges::find(names,Json(a.name)), second=std::ranges::find(names,Json(b.name));
            if (first==names.end() || second==names.end()) continue;
            const auto i=static_cast<int>(first-names.begin()), j=static_cast<int>(second-names.begin());
            if (item(race["times"],i).is_null() || item(race["times"],j).is_null()) continue;
            if (i/2==j/2) cooperate(pair);
            else {
                const auto& order=array(race,"order");
                if (std::abs(std::ranges::find(order,Json(i))-std::ranges::find(order,Json(j)))==1) clean(pair,false);
            }
        }
        pair["respect"]=std::min(.82,pair["respect"].as_number());
        pair["rivalry"]=std::min(.67,pair["rivalry"].as_number());
    }
    return pair;
}

Json savedPair(const Json& data,const career::GridDriver& a,const career::GridDriver& b) {
    auto first=profileKey(a), second=profileKey(b);
    if (first>second) std::swap(first,second);
    const auto& stored=optional(optional(profiles(data)["bonds"],first),second);
    if (stored.is_null()) return historicPair(data,a,b);
    auto pair=stored;
    const auto gap=std::max(0,date(data)-integer(pair,"date")-1);
    const auto retention=std::pow(.982,gap);
    pair["respect"]=.5+(pair["respect"].as_number()-.5)*retention;
    pair["rivalry"]=pair["rivalry"].as_number()*retention;
    pair.as_object().erase("date");
    return pair;
}

int bestRank(const career::Classification& result,int car) {
    return static_cast<int>(std::ranges::find(result.grid,car)-result.grid.begin());
}

Json debrief(const Json& data,const career::SessionSpec& session,const career::Classification& result,int car) {
    const auto index=static_cast<std::size_t>(car);
    const auto& entry=session.grid[index];
    const auto& engineers=optional(optional(session.setup,"office"),"engineers");
    auto engineer=entry.teamName+" pit wall";
    if (entry.team==0 && car<2 && engineers.is_array()) engineer=str(engineers.at(index),"name");
    Json lap;
    if (const auto& times=optional(result.archive,"best_laps"); times.is_array()) lap=times.at(index);
    if (lap.is_null() && result.fastest && result.fastest->first==car) lap=result.fastest->second;
    const auto mate=std::ranges::find_if(session.grid,[&](const auto& other) { return &other!=&entry && other.team==entry.team; });
    const auto mateIndex=static_cast<std::size_t>(mate-session.grid.begin());
    const auto slot=rank(result,car), gained=bestRank(result,car)-slot;
    std::string description, memory;
    if (!result.finish[index]) {
        const auto& reason=result.reasons[index];
        description="The run ended early. Check the retirement report before judging race pace.";
        memory="Retired at "+session.track+(reason.empty() ? "" : " ("+reason.substr(0,64)+")");
    } else if (mate!=session.grid.end() && result.qualifying[index] && result.qualifying[mateIndex]) {
        const auto delta=*result.qualifying[index]-*result.qualifying[mateIndex];
        description=std::abs(delta)<.15 ? "Only a fraction split the team in qualifying. Review the cars' settings before drawing conclusions." : delta<0 ?
            "Led the team on the qualifying sheets. Watch how repeatable that pace is on a longer run." :
            "Gave away time to the other car in qualifying. Check traffic and set-up before drawing conclusions.";
        memory="Took the flag P"+std::to_string(slot+1)+" at "+session.track;
    } else if (gained>=2) {
        description="Moved forward from the grid. Compare the lap sheet with the finish before judging outright pace.";
        memory="Gained "+std::to_string(gained)+" places at "+session.track;
    } else {
        description="A full classification on file. There is little evidence here for a direct comparison with the other car.";
        memory="Took the flag P"+std::to_string(slot+1)+" at "+session.track;
    }
    const auto& signals=optional(optional(result.archive,"relationships"),"signal");
    if (signals.is_array()) {
        const auto signal=signals.at(index).as_string();
        if (signal=="broken") memory+=" · place promised back never returned";
        if (signal=="kept") memory+=" · teammate returned the place";
        if (signal=="help") memory+=" · gave up a place for the team";
        if (signal=="clash") memory+=" · contact on track";
    }
    return Json::object({{"date",date(data)},{"lap",std::move(lap)},{"engineer",std::move(engineer)},
        {"note",std::move(description)},{"memory",std::move(memory)}});
}

bool fractional(const Json& value) { return value.is_number() && value.as_number()>=0. && value.as_number()<=1.; }

std::size_t pairNumber(std::size_t a,std::size_t b) {
    if (a>b) std::swap(a,b);
    return a*(2*career::gridSize-a-1)/2+b-a-1;
}

std::array<int,career::gridSize> archivedSeats(const Json& old,const career::SessionSpec& session) {
    std::array<int,career::gridSize> seats;
    seats.fill(-1);
    for (std::size_t i=0;i<career::gridSize;++i) for (int j=0;j<static_cast<int>(career::gridSize);++j)
        if (item(old["contracts"],j)["driver"]==Json(session.grid[i].uid)) seats[i]=j;
    return seats;
}

Json relationshipAt(const Json& data,const career::SessionSpec& session) {
    const auto& current=optional(season(data),"relationships");
    if (!current.is_null()) {
        if (!isFounded(data)) return current;
        const auto& s=season(data);
        if (!s["records"].empty()) {
            const auto& prior=s["records"].as_array().back()["entry"];
            const auto& reg=s["register"];
            auto restored=current;
            std::array<bool,career::gridSize> same{};
            for (std::size_t i=0;i<career::gridSize;++i) {
                same[i]=item(reg["drivers"],prior["people"].at(i).get<int>())==Json(session.grid[i].uid);
                if (!same[i] || prior["owners"].at(i)!=Json(session.grid[i].team)) restored["trust"].at(i)=initialTrust;
            }
            for (std::size_t i=0;i<career::gridSize;++i) for (std::size_t j=i+1;j<career::gridSize;++j)
                if (!same[i] || !same[j]) restored["pairs"].at(pairNumber(i,j))=newPair();
            return restored;
        }
    }
    auto restored=Json::object({{"trust",Json::array(Json::Array(career::gridSize,initialTrust))},{"pairs",Json::array(Json::Array(15,newPair()))}});
    auto& trust=restored["trust"];
    auto& pairs=restored["pairs"];
    std::array<bool,career::gridSize> found{};
    std::array<bool,15> known{};
    const auto* archived=data.find("history");
    if (!archived) return restored;
    const auto& history=archived->as_array();
    int gap=0;
    for (auto old=history.rbegin();old!=history.rend();++old) {
        ++gap;
        const auto& baseline=optional((*old)["season"],"relationships");
        if (baseline.is_null()) continue;
        const auto seats=archivedSeats(*old,session);
        for (std::size_t i=0;i<career::gridSize;++i) {
            if (seats[i]<0) continue;
            if (!found[i]) {
                found[i]=true;
                if (session.grid[i].team==seats[i]/2) trust.at(i)=initialTrust+(item(baseline["trust"],seats[i]).as_number()-initialTrust)*std::pow(.78,gap);
            }
            for (std::size_t j=i+1;j<career::gridSize;++j) {
                const auto index=pairNumber(i,j);
                if (seats[j]<0 || known[index]) continue;
                known[index]=true;
                auto past=baseline["pairs"].at(pairNumber(static_cast<std::size_t>(seats[i]),static_cast<std::size_t>(seats[j])));
                past["respect"]=.5+(past["respect"].as_number()-.5)*std::pow(.86,gap);
                past["rivalry"]=past["rivalry"].as_number()*std::pow(.80,gap);
                pairs.at(index)=std::move(past);
            }
        }
        if (std::ranges::all_of(known,[](bool value) { return value; })) break;
    }
    return restored;
}

Json formAt(const Json& data,const Json& s,const career::SessionSpec& session) {
    const auto& form=optional(s,"driver_form");
    if (form.is_array()) return form;
    const Json::Array empty;
    const auto& history=data.contains("history") ? data["history"].as_array() : empty;
    const auto& old=history.empty() ? Json() : optional(history.back()["season"],"driver_form");
    auto result=Json::array();
    for (const auto& car:session.grid) {
        auto pair=Json::array({.6,.6});
        if (old.is_array()) {
            const auto& names=array(history.back(),"names");
            const auto match=std::ranges::find(names,Json(car.name));
            if (match!=names.end()) {
                const auto& previous=item(old,static_cast<int>(match-names.begin()));
                pair=Json::array({.6+(previous.at(0).as_number()-.6)*.45,.6+(previous.at(1).as_number()-.6)*.45});
            }
        }
        result.push_back(std::move(pair));
    }
    return result;
}

} // namespace

void interviewDriver(career::Career& book,int uid,int question) {
    book.mutate([&](Json& data) {
        gp1(data);
        unlocked(data);
        require(flag(profiles(data),"opened"),"Driver files open after the first recorded race.");
        require(in(uid,0,count(market(data)["drivers"])-1) && !flag(driver(data,uid),"retired") && medicallyFit(data,uid),"That driver is unavailable.");
        require(in(question,0,2),"Choose an interview topic.");
        const auto y=date(data);
        auto& profile=retain(data,uid);
        auto& archive=profile["interviews"];
        require(archive.empty() || integer(archive.as_array().back(),"date")<y,"This driver has already been interviewed for this round.");
        const auto name=str(driver(data,uid),"name");
        const auto trait=profileTraits(data,name);
        const auto team=item(data["teams"],0).as_string();
        const auto trust=profile["trust"].value(team,initialTrust);
        const auto ambition=static_cast<std::size_t>(trait.ambition);
        std::string answer;
        double gain=0;
        if (!question) {
            answer=goals.at(ambition);
            gain=(trait.ambition==0 || trait.ambition==2) ? .034 : .018;
        } else if (question==1) {
            answer=concerns.at(static_cast<std::size_t>(trait.fear));
            gain=profile["confidence"].as_number()<.53 ? .046 : .025;
            profile["confidence"]=unit(profile["confidence"].as_number()+.035);
        } else {
            answer=trust<.45 ? "We need to rebuild trust before I'd agree to hand over a place." : std::string(partners.at(ambition));
            gain=(trait.ambition==1 || trait.ambition==3) ? .053 : .032;
        }
        archive.push_back(Json::object({{"date",y},{"team",team},{"question",question},{"answer",std::move(answer)}}));
        profile["trust"][team]=unit(trust+gain);
        note(data,name+"'s interview was filed.");
    });
}

namespace detail {

int temperament(const Json& data,std::string_view name) { return profileTraits(data,name).ambition; }

void changeTrust(Json& data,int uid,double amount) {
    auto& profile=retain(data,uid);
    const auto team=item(data["teams"],0).as_string();
    auto& trust=profile["trust"];
    trust[team]=unit(trust.value(team,initialTrust)+amount);
    profile["morale"]=unit(profile["morale"].as_number()+.6*amount);
}

void validateProfiles(const Json& data) {
    const auto& registry=profiles(data);
    const auto& people=registry["people"].as_object();
    const auto& bonds=registry["bonds"].as_object();
    const auto opened=flag(registry,"opened");
    require(isFounded(data) || !opened,"Driver files belong to a founded team.");
    require(opened || (people.empty() && bonds.empty()),"Inactive driver files contain personal data.");
    const auto today=date(data);
    for (const auto& [who,p]:people) {
        const auto slash=who.find('/');
        require(slash!=std::string::npos && slash>=1 && slash<=9 && std::ranges::all_of(who.substr(0,slash),[](char c) { return c>='0' && c<='9'; }),
            "Invalid driver file identity.");
        const auto uid=std::stoi(who.substr(0,slash));
        require(in(uid,0,count(market(data)["drivers"])-1) && who==profileKey(driver(data,uid)) && fractional(p["confidence"]) && fractional(p["morale"]),
            "Invalid driver file ratings.");
        for (const auto& [team,value]:p["trust"].as_object()) require(label(team,20) && fractional(value),"Invalid team trust.");
        int previous=0;
        for (const auto& row:array(p,"debriefs")) {
            const auto stamp=integer(row,"date");
            const auto& lap=row["lap"];
            require(in(stamp,previous+1,today) && (lap.is_null() || (lap.as_number()>0 && lap.as_number()<1e9)) &&
                label(str(row,"engineer"),48) && label(str(row,"note"),240) && label(str(row,"memory"),160),"Invalid driver debrief.");
            previous=stamp;
        }
        previous=-1;
        for (const auto& row:array(p,"interviews")) {
            const auto stamp=integer(row,"date");
            require(in(stamp,previous+1,today) && in(integer(row,"question"),0,2) && row["team"]==item(data["teams"],0) &&
                label(str(row,"answer"),240),"Invalid driver interview.");
            previous=stamp;
        }
    }
    for (const auto& [from,links]:bonds) {
        require(people.contains(from),"Unknown driver relationship.");
        for (const auto& [to,pair]:links.as_object()) {
            require(from<to && people.contains(to) && in(integer(pair,"date"),1,today) && fractional(pair["respect"]) && fractional(pair["rivalry"]),
                "Invalid driver relationship.");
            for (auto key:{"battles","clashes","assists"}) require(in(integer(pair,key),0,10000000),"Invalid driver relationship count.");
        }
    }
}

void validateSessionForm(const Json& data) {
    const auto& s=season(data);
    if (const auto& form=optional(s,"driver_form"); !form.is_null()) {
        require(form.is_array() && form.size()==career::gridSize,"Invalid saved driver form.");
        for (const auto& pair:form.as_array()) require(pair.is_array() && pair.size()==2 && fractional(pair.at(0)) && fractional(pair.at(1)),
            "Invalid saved driver form rating.");
    }
    if (const auto& links=optional(s,"relationships"); !links.is_null()) {
        require(links["trust"].is_array() && links["trust"].size()==career::gridSize && links["pairs"].is_array() && links["pairs"].size()==15,
            "Invalid saved race relationships.");
        for (const auto& trust:array(links,"trust")) require(fractional(trust),"Invalid saved team trust.");
        for (const auto& pair:array(links,"pairs")) {
            require(fractional(pair["respect"]) && fractional(pair["rivalry"]),"Invalid saved driver relationship rating.");
            for (auto key:{"battles","clashes","assists"}) require(in(integer(pair,key),0,10000000),"Invalid driver relationship count.");
        }
    }
    if (const auto& politics=optional(s,"politics"); !politics.is_null()) {
        const auto satisfaction=toFixed<double,2>(politics["satisfaction"]);
        const auto target=toFixed<int,2>(politics["target"]), due=toFixed<int,2>(politics["due"]);
        const auto reply=toFixed<std::string,2>(politics["reply"]);
        for (std::size_t i=0;i<2;++i) require(satisfaction[i]>=0. && satisfaction[i]<=1. && in(target[i],0,5) && in(due[i],0,12) &&
            (target[i]>0)==(due[i]>0) && reply[i].size()<=24,"Invalid team politics history.");
    }
}

void winterProfiles(Json& data) {
    auto& registry=profiles(data);
    registry["opened"]=true;
    for (auto& [key,person]:registry["people"].as_object()) {
        for (auto form:{"confidence","morale"}) person[form]=.6+(person[form].as_number()-.6)*.75;
        for (auto& [team,trust]:person["trust"].as_object()) trust=initialTrust+(trust.as_number()-initialTrust)*.86;
    }
    for (auto& [key,row]:registry["bonds"].as_object()) for (auto& [other,pair]:row.as_object()) {
        pair["respect"]=.5+(pair["respect"].as_number()-.5)*.92;
        pair["rivalry"]=pair["rivalry"].as_number()*.90;
    }
}

void prepareProfiles(const Json& data,career::SessionSpec& session) {
    const auto& s=season(data);
    auto& office=session.setup["office"];
    const auto constructor=data.contains("market");
    office["leader"]=constructor ? market(data)["leader"] : Json(-1);
    office["pay"]=constructor ? Json::array({deal(data,0)["salary"],deal(data,1)["salary"]}) : Json::array({0,0});
    auto form=formAt(data,s,session);
    auto rows=Json::array(), trusts=Json::array(), bonds=Json::array(), uids=Json::array(), owners=Json::array(), stakes=Json::array();
    const auto tables=standings(s,false,rounds(data),{},{});
    const auto left=seasonRounds-rounds(data);
    const auto reg=optional(s,"register");
    const auto scale=reg.is_null() ? career::standardPoints[0] : item(reg["scale"],0).get<int>();
    int contenders=0;
    if (in(left,1,3) && !tables.empty()) for (const auto& row:tables) contenders+=tables.front().points-row.points<=left*scale;
    const auto currentProfiles=isFounded(data) && flag(profiles(data),"opened");
    const auto pressMorale=isFounded(data) ? integer(press(data),"morale") : 0;
    const auto relationships=relationshipAt(data,session);
    for (std::size_t i=0;i<career::gridSize;++i) {
        const auto& car=session.grid[i];
        const auto trait=profileTraits(data,car.name);
        const auto index=reg.is_null() ? static_cast<int>(i) : item(session.entry["people"],static_cast<int>(i)).get<int>();
        const auto row=std::ranges::find(tables,index,&career::Standing::index);
        const auto points=row==tables.end() ? 0 : row->points;
        stakes.push_back(contenders>1 && row!=tables.end() && tables.front().points-points<=left*scale ? 1./left : 0.);
        rows.push_back(Json::object({{"ambition",trait.ambition},{"fear",trait.fear},{"points",points}}));
        uids.push_back(car.uid);
        owners.push_back(car.team);
        if (currentProfiles) {
            const auto p=viewProfile(data,car);
            const auto& trust=optional(p["trust"],car.teamName);
            trusts.push_back(trust.is_null() ? relationships["trust"].at(i) : trust);
            auto carry=Json::array({p["confidence"],p["morale"]});
            if (!p["debriefs"].empty()) {
                const auto gap=std::max(0,date(data)-integer(p["debriefs"].as_array().back(),"date"));
                for (auto& value:carry.as_array()) value=.6+(value.as_number()-.6)*std::pow(.95,gap);
            }
            form.at(i)=std::move(carry);
        } else trusts.push_back(relationships["trust"].at(i));
        if (car.team==0 && pressMorale) form.at(i).at(1)=unit(form.at(i).at(1).as_number()+pressMorale/200.);
    }
    for (std::size_t i=0;i<career::gridSize;++i) for (std::size_t j=i+1;j<career::gridSize;++j) {
        const auto& initial=relationships["pairs"].at(pairNumber(i,j));
        auto history=currentProfiles ? savedPair(data,session.grid[i],session.grid[j]) : newPair();
        bonds.push_back(history==newPair() ? initial : std::move(history));
    }
    office["profiles"]=Json::object({{"people",std::move(rows)},{"trust",std::move(trusts)},{"pairs",std::move(bonds)},
        {"form",std::move(form)},{"stakes",std::move(stakes)},{"drivers",std::move(uids)},{"owners",std::move(owners)}});
    auto politics=optional(s,"politics");
    if (politics.is_null()) politics=Json::object({{"satisfaction",Json::array({.65,.65})},{"target",Json::array({0,0})},
        {"due",Json::array({0,0})},{"reply",Json::array({"",""})}});
    const Json::Array empty;
    const auto& history=data.contains("history") ? data["history"].as_array() : empty;
    if (rounds(data)==0 && !history.empty()) {
        const auto& previous=history.back();
        const auto& old=optional(previous["season"],"politics");
        if (old.is_object()) for (std::size_t i=0;i<2;++i) for (std::size_t j=0;j<2;++j)
            if (previous["contracts"].at(j)["driver"]==Json(session.grid[i].uid))
                politics["satisfaction"].at(i)=.65+(old["satisfaction"].at(j).as_number()-.65)*.55;
    }
    office["politics"]=std::move(politics);
}

void classifyProfiles(Json& data,const career::SessionSpec& session,const career::Classification& result) {
    const auto& liveForm=optional(result.archive,"driver_form");
    const auto& liveLinks=optional(result.archive,"relationships");
    const auto& livePolitics=optional(result.archive,"politics");
    if (liveForm.is_array()) {
        require(liveForm.size()==career::gridSize,"Invalid driver form at race sign-off.");
        for (const auto& row:liveForm.as_array()) require(row.size()==2 && fractional(row.at(0)) && fractional(row.at(1)),"Invalid driver form value.");
        season(data)["driver_form"]=liveForm;
    }
    if (livePolitics.is_object()) {
        auto politics=Json::object();
        for (auto key:{"satisfaction","target","due","reply"}) politics[key]=livePolitics[key];
        for (const auto& value:array(politics,"satisfaction")) require(fractional(value),"Invalid team politics rating.");
        require(politics["satisfaction"].size()==2,"Both cars need a team politics report.");
        season(data)["politics"]=std::move(politics);
    }
    if (liveLinks.is_object()) season(data)["relationships"]=Json::object({{"trust",liveLinks["trust"]},{"pairs",liveLinks["pairs"]}});
    if (!isFounded(data)) return;
    constexpr std::array outcome{.16,.09,.04,0.,-.04,-.08};
    for (std::size_t i=0;i<career::gridSize;++i) {
        const auto& entry=session.grid[i];
        auto& p=retain(data,entry.uid);
        p["debriefs"].push_back(debrief(data,session,result,static_cast<int>(i)));
        if (liveForm.is_array()) {
            p["confidence"]=liveForm.at(i).at(0);
            p["morale"]=liveForm.at(i).at(1);
        } else {
            const auto change=result.finish[i] ? outcome.at(static_cast<std::size_t>(rank(result,static_cast<int>(i)))) : -.17;
            p["confidence"]=unit(.6+.67*(p["confidence"].as_number()-.6)+change);
            p["morale"]=unit(.6+.80*(p["morale"].as_number()-.6)+change);
        }
        if (liveLinks.is_object()) p["trust"][entry.teamName]=liveLinks["trust"].at(i);
    }
    std::size_t slot=0;
    for (std::size_t i=0;i<career::gridSize;++i) for (std::size_t j=i+1;j<career::gridSize;++j) {
        auto pair=liveLinks.is_object() ? liveLinks["pairs"].at(slot) : savedPair(data,session.grid[i],session.grid[j]);
        if (!liveLinks.is_object() && result.finish[i] && result.finish[j] && std::abs(rank(result,static_cast<int>(i))-rank(result,static_cast<int>(j)))==1)
            clean(pair,session.grid[i].team==session.grid[j].team);
        const auto respect=pair["respect"].as_number(), rivalry=pair["rivalry"].as_number();
        if (respect>=.74 && rivalry<.58) pair["rivalry"]=rivalry*.82;
        if (integer(pair,"clashes") && respect<.35) pair["rivalry"]=std::max(rivalry,.62);
        auto first=profileKey(session.grid[i]), second=profileKey(session.grid[j]);
        if (first>second) std::swap(first,second);
        pair["date"]=date(data);
        profiles(data)["bonds"][first][second]=std::move(pair);
        ++slot;
    }
}

} // namespace detail
} // namespace df::office
