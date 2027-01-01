#include "office_internal.hpp"
#include <cctype>
#include <tuple>

namespace df::office {
namespace {
using namespace detail;

constexpr std::array<std::string_view,4> sources{"Club stewards","Mechanics' benches","Sponsor hospitality","Pit lane marshals"};
constexpr std::array reliability{86,66,56,75};
constexpr std::array<std::string_view,11> firstNames{"Inez","Colin","Mara","Hugo","Elin","Dario","Ruth","Sana","Celia","Teo","Mina"};
constexpr std::array<std::string_view,11> lastNames{"Crane","Voss","Oakes","Bisset","Lund","Ferro","Dalca","Ives","March","Alves","Holt"};
constexpr std::array<std::string_view,6> kinds{"Bulletin","Race report","Rumour","Interview","Confirmation","Correction"};
constexpr std::array<std::array<std::string_view,2>,3> booth{{{"Bert Vale","Jo Finch"},{"Nell Reed","Len Pike"},{"Max Rowe","Eva Kent"}}};
constexpr std::array<std::array<std::string_view,2>,3> verdict{{{"Hats off to ","! Victory!"},{"Ring the bell! "," wins!"},{"Put that in the book! "," wins!"}}};

int boothEra(int y) { return (y>=1978)+(y>=1989); }

std::vector<int> activeReporters(const Json& data) {
    std::vector<int> active;
    const auto y=year(data);
    const auto& reporters=press(data)["reporters"];
    for (int i=0;i<count(reporters);++i) {
        const auto& p=item(reporters,i);
        if (integer(p,"since")<=y && y<integer(p,"until")) active.push_back(i);
    }
    return active;
}

std::string join(const std::vector<std::string>& words,std::string_view separator) {
    std::string result;
    for (const auto& word:words) {
        if (!result.empty()) result+=separator;
        result+=word;
    }
    return result;
}

std::string lower(std::string value) {
    for (auto& c:value) c=static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return value;
}

std::string outlet(const Json& data,const Json& reporter) {
    constexpr std::array<std::string_view,3> mastheads{"Motor Gazette","Motoring Wire","Grand Prix Desk"};
    const auto era=static_cast<std::size_t>((year(data)>=1978)+(year(data)>=1990));
    const auto& country=item(world(data)["config"]["countries"],integer(reporter,"country"));
    return str(country,"capital")+" "+std::string(mastheads.at(era));
}

Json edition(const Json& data,std::string_view kind,std::string outlet,std::string author,std::string venue,std::string headline,
             std::vector<std::string> body,std::string impact={}) {
    return Json::object({{"year",year(data)},{"round",rounds(data)},{"kind",kind},{"outlet",std::move(outlet)},{"author",std::move(author)},
        {"venue",std::move(venue)},{"headline",std::move(headline)},{"body",toArray(body)},{"impact",std::move(impact)}});
}

void file(Json& data,std::string_view kind,const Json& reporter,std::string venue,std::string headline,std::vector<std::string> body,
          std::string impact={}) {
    press(data)["archive"].push_back(edition(data,kind,outlet(data,reporter),str(reporter,"name"),std::move(venue),std::move(headline),
        std::move(body),std::move(impact)));
}

std::string signedNumber(int n) { return (n>=0 ? "+" : "")+std::to_string(n); }

std::string apply(Json& data,Json& reporter,std::string_view sponsor,int morale,int standing,int patron,int access=0) {
    auto& state=press(data);
    const auto before=integer(state,"morale"), relation=integer(reporter,"relationship"), balance=integer(treasury(data),"goodwill");
    const auto current=std::clamp(before+morale,-24,24);
    state["morale"]=current;
    reporter["relationship"]=std::clamp(relation+access,-40,40);
    goodwill(data,standing);
    std::vector<std::string> changes{"Morale "+signedNumber(current-before),"Goodwill "+signedNumber(integer(treasury(data),"goodwill")-balance)};
    if (!sponsor.empty()) {
        const auto prior=sponsors(data)["reputation"].value(sponsor,0);
        reputation(data,sponsor,patron);
        changes.push_back(std::string(sponsor)+" "+signedNumber(integer(sponsors(data)["reputation"],sponsor)-prior));
    }
    if (access) changes.push_back("Press access "+signedNumber(integer(reporter,"relationship")-relation));
    return join(changes,"   /   ");
}

std::string pressSponsor(const Json& data,const Json& reporter) {
    const auto& active=array(sponsors(data),"active");
    if (active.empty()) return {};
    const auto& catalogue=world(data)["config"]["sponsors"];
    const auto priority=[&](const Json& deal) {
        return std::pair{item(catalogue,integer(deal,"sponsor"))["nation"]==reporter["country"],integer(deal,"retainer")};
    };
    return str(item(catalogue,integer(*std::ranges::max_element(active,{},priority),"sponsor")),"name");
}

std::string verify(Json& data,const Json& interview,bool release) {
    auto& state=press(data);
    auto& reporter=item(state["reporters"],integer(interview,"reporter"));
    const auto& original=item(state["archive"],integer(interview,"edition"));
    const auto accurate=flag(interview,"accurate");
    const auto kind=accurate ? "Confirmation" : "Correction";
    const auto headline=accurate ? "Garage log confirms the retirement" : "We withdraw our engine failure report";
    add(reporter,accurate ? "verified" : "errors",1);
    rating(reporter,"reputation",accurate ? 3 : -8);
    const auto changes=accurate ? (release ? std::array{0,2,3,5} : std::array{-1,-1,-2,0}) :
        (release ? std::array{3,4,6,3} : std::array{1,2,3,0});
    const auto impact=apply(data,reporter,str(interview,"sponsor"),changes[0],changes[1],changes[2],changes[3]);
    const auto timing=release ? "The team has opened the garage log." : "The garage log has now cleared publication.";
    file(data,kind,reporter,str(original,"venue"),headline,
        {"This follows our report after round "+std::to_string(integer(original,"round"))+". "+timing,str(interview,"evidence")},impact);
    if (!release) note(data,"Press   "+str(reporter,"name")+"   "+headline);
    state["interview"]=nullptr;
    return impact;
}

bool engineFault(std::string_view reason) {
    const auto text=lower(std::string(reason));
    for (std::string_view term:{"engine","oil pump","oil pressure","coolant","piston","crank","bearing","valve","head gasket"})
        if (text.find(term)!=std::string::npos) return true;
    return false;
}

void openInterview(Json& data,int who,const career::SessionSpec& session,const career::Classification& result,
                   const std::vector<int>& ours,std::string_view venue,RandomStream& rng) {
    auto& state=press(data);
    auto& reporter=item(state["reporters"],who);
    const auto source=static_cast<std::size_t>(integer(reporter,"source"));
    const auto standards=std::clamp((reliability.at(source)+integer(reporter,"reputation"))/2+divFloor(integer(reporter,"relationship"),4),30,95);
    const auto failed=std::ranges::find_if(ours,[&](int car) {
        const auto i=static_cast<std::size_t>(car);
        return !result.finish[i] && engineFault(result.reasons[i]);
    });
    const auto accurate=failed!=ours.end();
    const auto sponsor=pressSponsor(data,reporter);
    const auto team=item(data["teams"],0).as_string();
    std::string question, evidence;
    if (accurate || static_cast<int>(rng.below(100))>=standards) {
        if (accurate) {
            const auto car=static_cast<std::size_t>(*failed);
            evidence="The crew recorded "+lower(result.reasons[car])+" as the cause of "+session.grid[car].name+"'s retirement.";
        } else evidence="The garage log records no engine-related retirement for "+team+" at "+std::string(venue)+".";
        const auto impact=apply(data,reporter,sponsor,-3,-3+(integer(reporter,"country")==integer(world(data),"base")),-5);
        file(data,"Rumour",reporter,std::string(venue),"Engine trouble alleged at "+team,
            {"A tip from "+lower(std::string(sources.at(source)))+" points to an engine-related retirement.",
                "The outlet has requested comment and is awaiting the team's garage log."},impact);
        note(data,"Press   "+str(reporter,"name")+" asks about alleged engine trouble   /   F4 Media");
        question="Can you account for the reported engine failure?";
    } else {
        const auto finishers=std::ranges::count_if(ours,[&](int i) { return result.finish[static_cast<std::size_t>(i)].has_value(); });
        evidence="The race log shows "+std::to_string(finishers)+" of the team's "+std::to_string(ours.size())+" entries reached the flag.";
        question="What would you tell the people who built your cars this weekend?";
    }
    state["interview"]=Json::object({{"edition",count(state["archive"])-1},{"reporter",who},{"question",question},{"evidence",evidence},
        {"accurate",accurate},{"sponsor",sponsor},{"reply",""}});
}

} // namespace

void answerPress(career::Career& book,InterviewReply reply) {
    book.mutate([&](Json& data) {
        gp1(data);
        unlocked(data);
        auto& state=press(data);
        auto interview=state["interview"];
        require(!interview.is_null() && str(interview,"reply").empty(),"The interview has closed.");
        const auto& source=item(state["archive"],integer(interview,"edition"));
        auto& reporter=item(state["reporters"],integer(interview,"reporter"));
        const bool rumour=source["kind"]==Json("Rumour");
        const auto sponsor=str(interview,"sponsor");
        std::string statement, impact;
        switch (reply) {
        case InterviewReply::records:
            interview["reply"]="records";
            statement="Here is our garage log. You can print the figures.";
            impact=rumour ? "Garage log released for verification." : apply(data,reporter,sponsor,0,2,3,5);
            break;
        case InterviewReply::crew: {
            interview["reply"]="crew";
            statement="I back the people in our garage. Their work got us here and I stand by them.";
            const auto origin=integer(reporter,"source");
            impact=apply(data,reporter,sponsor,6,1,!rumour,origin==1 || origin==3 ? 4 : rumour ? -2 : 1);
            break;
        }
        case InterviewReply::decline:
            interview["reply"]="decline";
            statement="The principal declined to be interviewed.";
            impact=apply(data,reporter,sponsor,0,0,0,-4);
            break;
        default:
            throw std::runtime_error("Choose a press response.");
        }
        file(data,"Interview",reporter,str(source,"venue"),"The principal's response",{str(interview,"question"),statement},impact);
        if (reply==InterviewReply::records && rumour) impact=verify(data,interview,true);
        else state["interview"]=rumour ? interview : Json();
        note(data,"Press   "+str(reporter,"name")+"   "+impact);
    });
}

namespace detail {

void openPress(Json& data) {
    auto& state=press(data);
    const auto y=year(data);
    if (!state["archive"].empty() && integer(state["archive"].as_array().back(),"year")==y) return;
    state["interview"]=nullptr;
    state["morale"]=0;
    const auto seed=data["seed"].as_unsigned();
    RandomStream rng(seed^0x44cu);
    const auto countries=static_cast<unsigned>(world(data)["config"]["countries"].size());
    std::vector<std::string> added;
    auto& reporters=state["reporters"];
    for (int since=1957;since<=y;since+=5) {
        const auto i=static_cast<std::size_t>((since-1957)/5);
        const auto country=rng.below(countries);
        const auto source=(i+seed)%sources.size();
        const auto until=since+12+static_cast<int>(rng.below(6));
        if (i<reporters.size()) continue;
        const auto name=std::string(firstNames.at(i%firstNames.size()))+" "+std::string(lastNames.at((i+i/firstNames.size())%lastNames.size()));
        reporters.push_back(Json::object({{"name",name},{"country",country},{"source",source},{"since",since},{"until",until},
            {"reputation",reliability.at(source)-8},{"relationship",0},{"verified",0},{"errors",0}}));
        added.push_back(name);
    }
    std::vector<std::string> active;
    for (const auto index:activeReporters(data)) active.push_back(str(item(reporters,index),"name"));
    const auto& names=booth.at(static_cast<std::size_t>(boothEra(y)));
    std::vector words{std::string(names[0])+" and "+std::string(names[1])+" take the commentary microphones.","On the press roll: "+join(active,", ")+"."};
    if (!added.empty()) words.push_back("New credentials issued to "+join(added,", ")+".");
    auto bulletin=edition(data,"Bulletin","GP1 Press Office","Accreditation desk","Winter register","The season's press credentials",std::move(words));
    bulletin["round"]=0;
    state["archive"].push_back(std::move(bulletin));
}

void validatePress(const Json& data) {
    const auto& state=press(data);
    require(in(integer(state,"morale"),-24,24),"Invalid press morale.");
    if (!isFounded(data)) {
        require(state["reporters"].empty() && state["archive"].empty() && state["interview"].is_null() && !integer(state,"morale"),
            "Press records belong to a founded team.");
        return;
    }
    const auto& countries=world(data)["config"]["countries"];
    int previous=1950;
    for (const auto& row:array(state,"reporters")) {
        const auto since=integer(row,"since");
        require(label(str(row,"name"),40) && in(integer(row,"country"),0,count(countries)-1) && in(integer(row,"source"),0,3) &&
            in(since,previous+1,year(data)) && integer(row,"until")>since && in(integer(row,"reputation"),0,100) &&
            in(integer(row,"relationship"),-40,40) && integer(row,"errors")>=0 && integer(row,"verified")>=0,"Invalid press accreditation.");
        previous=since;
    }
    std::pair<int,int> last{career::firstYear,0};
    for (const auto& row:array(state,"archive")) {
        const std::pair date{integer(row,"year"),integer(row,"round")};
        require(date>=last && date.first<=year(data) && in(date.second,0,date.first==year(data) ? rounds(data) : seasonRounds) &&
            std::ranges::find(kinds,str(row,"kind"))!=kinds.end() && in(count(row["body"]),1,4),"Invalid press archive edition.");
        for (auto key:{"outlet","author","venue","headline"}) require(label(str(row,key),140),"Invalid press archive title.");
        for (const auto& line:array(row,"body")) require(label(line.as_string(),512),"Invalid press archive copy.");
        last=date;
    }
    const auto& q=state["interview"];
    if (!q.is_null()) {
        const auto reporters=activeReporters(data);
        const auto reporter=integer(q,"reporter");
        require(std::ranges::find(reporters,reporter)!=reporters.end() && rounds(data)>0 &&
            in(integer(q,"edition"),0,count(state["archive"])-1),"Invalid press interview.");
        const auto& source=item(state["archive"],integer(q,"edition"));
        const auto kind=str(source,"kind"), reply=str(q,"reply");
        require(label(str(q,"question"),120) && label(str(q,"evidence"),256) &&
            (reply.empty() || reply=="records" || reply=="crew" || reply=="decline") &&
            (kind=="Rumour" || (kind=="Race report" && reply.empty())) && source["author"]==item(state["reporters"],reporter)["name"] &&
            integer(source,"year")==year(data) && integer(source,"round")==rounds(data),"Invalid press interview source.");
        const auto sponsor=str(q,"sponsor");
        require(sponsor.empty() || std::ranges::any_of(array(world(data)["config"],"sponsors"),[&](const Json& s) { return s["name"]==Json(sponsor); }),
            "Unknown interview sponsor.");
        flag(q,"accurate");
    }
}

void roundPress(Json& data,const career::SessionSpec& session,const career::Classification& result) {
    openPress(data);
    auto& state=press(data);
    const auto n=rounds(data), y=year(data);
    const auto& final=state["archive"].as_array().back();
    if (integer(final,"year")==y && integer(final,"round")==n) return;
    state["morale"]=static_cast<int>(integer(state,"morale")*.65);
    const auto q=state["interview"];
    if (!q.is_null()) {
        if (item(state["archive"],integer(q,"edition"))["kind"]==Json("Rumour")) verify(data,q,false);
        else state["interview"]=nullptr;
    }
    const auto venue=display(session.track);
    const auto host=integer(world(data)["config"]["venues"],session.track);
    RandomStream rng(data["seed"].dump()+"/press/"+std::to_string(y)+"/"+std::to_string(n));
    int who=-1, best=-100;
    for (const auto index:activeReporters(data)) {
        const auto& reporter=item(state["reporters"],index);
        const auto score=static_cast<int>(rng.below(8))+2*(integer(reporter,"country")==host)+divFloor(integer(reporter,"relationship"),12);
        if (score>best) {
            who=index;
            best=score;
        }
    }
    require(who>=0,"No active GP1 reporters.");
    const auto& reporter=item(state["reporters"],who);
    std::vector<int> ours;
    for (auto i:result.order) if (session.grid.at(static_cast<std::size_t>(i)).team==0) ours.push_back(i);
    const auto team=item(data["teams"],0).as_string();
    const auto podium=std::span(result.order).first<3>();
    const auto winner=std::ranges::find_if(podium,[&](int car) { return result.finish.at(static_cast<std::size_t>(car)).has_value(); });
    std::string headline;
    std::vector<std::string> body;
    if (winner!=podium.end()) {
        const auto& car=session.grid.at(static_cast<std::size_t>(*winner));
        const auto era=static_cast<std::size_t>(boothEra(y));
        const auto& words=verdict.at(era);
        const auto last=car.name.substr(car.name.find_last_of(' ')+1);
        headline=car.name+" wins at "+venue;
        body={car.teamName+" takes the flag. "+std::string(booth.at(era)[0])+"'s verdict from the booth:",
            "“"+std::string(words[0])+last+std::string(words[1])+"”"};
    } else {
        headline="No finisher at "+venue;
        body={"The classification recorded no driver at the flag."};
    }
    const auto first=std::ranges::find_if(ours,[&](int i) { return result.finish.at(static_cast<std::size_t>(i)).has_value(); });
    if (first==ours.end()) body.push_back(team+" had "+std::to_string(std::ranges::count_if(ours,[&](int i) {
        return started(result,static_cast<std::size_t>(i));
    }))+" starters and no finisher.");
    else body.push_back(team+"'s first finisher was "+session.grid.at(static_cast<std::size_t>(*first)).name+" in P"+std::to_string(1+rank(result,*first))+".");
    const auto country=integer(reporter,"country");
    const auto local=std::ranges::find_if(result.order,[&](int car) {
        const auto i=static_cast<std::size_t>(car);
        return session.grid[i].nation==country && result.finish[i].has_value();
    });
    if (local!=result.order.end()) body.push_back("The "+str(item(world(data)["config"]["countries"],country),"name")+" desk followed "+
        session.grid.at(static_cast<std::size_t>(*local)).name+" home in P"+std::to_string(1+rank(result,*local))+".");
    file(data,"Race report",reporter,venue,headline,std::move(body));
    if (n%3==1) openInterview(data,who,session,result,ours,venue,rng);
}

} // namespace detail
} // namespace df::office
